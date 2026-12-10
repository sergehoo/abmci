"""Cycle de vie des invitations : validation et lancement d'une campagne, réponses, planification des relances et
rappels, modification ou annulation de l'événement, remerciement, intégration aux inscriptions et à la présence.

Idempotence : chaque notification planifiée a une clé unique par invitation ; une clé déjà envoyée n'est jamais
renvoyée (changement de réponse, double clic, tâche relancée). Une date d'événement modifiée produit de nouvelles
clés de rappel (les anciennes sont annulées).
"""
import logging
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from . import ciblage
from .models import CampagneInvitation, CibleInvitation, EnvoiInvitation, Invitation

logger = logging.getLogger(__name__)
Statut = Invitation.Statut
Type = EnvoiInvitation.Type
REPONSES = {Statut.ACCEPTEE, Statut.PEUT_ETRE, Statut.DECLINEE}
# Notifications de relance ou de rappel (soumises aux préférences et à la fréquence maximale)
RAPPELS = {Type.RELANCE, Type.PEUT_ETRE, Type.RAPPEL, Type.RELANCE_MANUELLE}
MARGE_RELANCE = timedelta(hours=2)  # aucune relance moins de 2 h avant le début


class ErreurInvitation(Exception):
    pass


def _stamp(dt):
    return timezone.localtime(dt).strftime("%Y%m%d%H%M")


# ------------------------------------------------------------------------------------------------ planification
def planifier(invitation, type_, cle, quand, user=None, details=None):
    """Crée (ou réarme) une notification ; ne réarme jamais une clé déjà envoyée."""
    canal = EnvoiInvitation.Canal.EMAIL if invitation.fidele_id is None else EnvoiInvitation.Canal.PUSH
    try:
        with transaction.atomic():
            e, cree = EnvoiInvitation.objects.get_or_create(
                invitation=invitation, cle=cle,
                defaults={"type": type_, "canal": canal, "prevu_le": quand, "cree_par": user,
                          "details": details or {}})
    except IntegrityError:
        e, cree = EnvoiInvitation.objects.get(invitation=invitation, cle=cle), False
    if not cree and e.statut not in (EnvoiInvitation.Statut.ENVOYE,):
        e.statut, e.prevu_le, e.motif, e.tentatives = EnvoiInvitation.Statut.PREVU, quand, "", 0
        e.save(update_fields=["statut", "prevu_le", "motif", "tentatives"])
    return e


def annuler_prevus(invitation, types, motif):
    return (EnvoiInvitation.objects.filter(invitation=invitation, statut=EnvoiInvitation.Statut.PREVU, type__in=types)
            .update(statut=EnvoiInvitation.Statut.IGNORE, motif=motif))


def planifier_relances(invitation, maintenant=None):
    """Après l'envoi : relances tant qu'il n'y a pas de réponse (jours après l'envoi)."""
    maintenant = maintenant or timezone.now()
    ev = invitation.evenement
    for jours in invitation.campagne.reglage("relances_sans_reponse") or []:
        quand = (invitation.envoyee_le or maintenant) + timedelta(days=float(jours))
        if maintenant < quand < ev.date_debut - MARGE_RELANCE:
            planifier(invitation, Type.RELANCE, f"relance:{jours}", quand)


def planifier_relances_lot(invitations, maintenant):
    """Relances des invitations envoyées dans un même lot (création groupée ; clés déjà présentes ignorées)."""
    reglages, a_creer = {}, []
    for inv in invitations:
        if inv.campagne_id not in reglages:
            reglages[inv.campagne_id] = inv.campagne.reglage("relances_sans_reponse") or []
        canal = EnvoiInvitation.Canal.EMAIL if inv.fidele_id is None else EnvoiInvitation.Canal.PUSH
        for jours in reglages[inv.campagne_id]:
            quand = (inv.envoyee_le or maintenant) + timedelta(days=float(jours))
            if maintenant < quand < inv.evenement.date_debut - MARGE_RELANCE:
                a_creer.append(EnvoiInvitation(invitation=inv, type=Type.RELANCE, canal=canal, cle=f"relance:{jours}",
                                               prevu_le=quand))
    EnvoiInvitation.objects.bulk_create(a_creer, ignore_conflicts=True, batch_size=1000)


def planifier_rappels(invitation, maintenant=None):
    """Acceptée : rappels avant le début (minutes) ; clé liée à la date de l'événement."""
    maintenant = maintenant or timezone.now()
    ev = invitation.evenement
    for minutes in sorted({int(m) for m in invitation.campagne.reglage("rappels_acceptes") or []}, reverse=True):
        quand = ev.date_debut - timedelta(minutes=minutes)
        if quand > maintenant:
            planifier(invitation, Type.RAPPEL, f"rappel:{minutes}:{_stamp(ev.date_debut)}", quand,
                      details={"minutes": minutes})


def planifier_peut_etre(invitation, maintenant=None):
    """Peut-être : demande de confirmation (jours après la réponse), au plus tard la veille."""
    maintenant = maintenant or timezone.now()
    ev = invitation.evenement
    for jours in invitation.campagne.reglage("relances_peut_etre") or []:
        quand = min(invitation.repondu_le + timedelta(days=float(jours)), ev.date_debut - timedelta(days=1))
        if quand <= maintenant:
            quand = maintenant + timedelta(hours=1) if ev.date_debut - maintenant > timedelta(hours=6) else None
        if quand and quand < ev.date_debut - MARGE_RELANCE:
            planifier(invitation, Type.PEUT_ETRE, f"peut_etre:{jours}:{_stamp(invitation.repondu_le)}", quand)


# ------------------------------------------------------------------------------------------------ campagne
def enregistrer_cibles(campagne, cibles):
    """Remplace les cibles de la campagne (déjà normalisées)."""
    campagne.cibles.all().delete()
    CibleInvitation.objects.bulk_create([CibleInvitation(campagne=campagne, type=t, objet_id=i, libelle=l)
                                         for t, i, l in cibles])


def cibles_de(campagne):
    return [(c.type, c.objet_id, c.libelle) for c in campagne.cibles.all()]


def date_envoi(campagne, maintenant=None):
    """Date d'envoi effective, ou None (attente de la publication de l'événement)."""
    maintenant = maintenant or timezone.now()
    ev = campagne.evenement
    if campagne.envoi == CampagneInvitation.Envoi.PROGRAMME:
        return max(campagne.envoi_le or maintenant, maintenant)
    if campagne.envoi == CampagneInvitation.Envoi.PUBLICATION:
        return maintenant if (ev.public or (ev.parent_id and ev.parent.public)) else None
    return maintenant


def valider(campagne, user, grants, maintenant=None):
    """Validation par l'organisateur : invitations créées pour les nouveaux destinataires (dédupliqués), envoi
    planifié selon le mode. Retourne le nombre de nouvelles invitations."""
    maintenant = maintenant or timezone.now()
    ev = campagne.evenement
    if campagne.statut == CampagneInvitation.Statut.ANNULEE:
        raise ErreurInvitation("Campagne annulée.")
    if ev.date_fin <= maintenant:
        raise ErreurInvitation("L'événement est terminé.")
    if campagne.envoi == CampagneInvitation.Envoi.PROGRAMME and (
            not campagne.envoi_le or campagne.envoi_le >= ev.date_debut):
        raise ErreurInvitation("Date d'envoi programmé requise, avant le début de l'événement.")
    if not campagne.cibles.exists():
        raise ErreurInvitation("Choisissez au moins un destinataire.")
    destinataires, externes, _ = ciblage.resoudre(cibles_de(campagne), grants, avec_externes=True)
    if not destinataires and not externes:
        raise ErreurInvitation("Aucun destinataire dans votre périmètre.")
    with transaction.atomic():
        existants = dict(campagne.invitations.filter(fidele__isnull=False).values_list("fidele_id", "pk"))
        existants_x = dict(campagne.invitations.filter(externe__isnull=False).values_list("externe_id", "pk"))
        nouvelles = [Invitation(campagne=campagne, evenement=ev, fidele_id=f, origines=o)
                     for f, o in destinataires.items() if f not in existants]
        nouvelles += [Invitation(campagne=campagne, evenement=ev, externe_id=x, origines=o)
                      for x, o in externes.items() if x not in existants_x]
        Invitation.objects.bulk_create(nouvelles, ignore_conflicts=True, batch_size=500)
        for f, o in destinataires.items():
            if f in existants:
                Invitation.objects.filter(pk=existants[f]).update(origines=o)
        for x, o in externes.items():
            if x in existants_x:
                Invitation.objects.filter(pk=existants_x[x]).update(origines=o)
        if campagne.statut == CampagneInvitation.Statut.BROUILLON:
            campagne.statut = CampagneInvitation.Statut.VALIDEE
        campagne.valide_par, campagne.valide_le = user, maintenant
        campagne.save(update_fields=["statut", "valide_par", "valide_le", "updated_at"])
        quand = date_envoi(campagne, maintenant)
        if quand is not None:
            planifier_invitations(campagne, quand)
    return len(nouvelles)


def planifier_invitations(campagne, quand):
    """Notification d'invitation pour chaque invité non encore notifié."""
    # Couples (identifiant, fiche) : aucune instance partielle (une requête par invité sinon, 10 000 invités)
    attente = list(campagne.invitations.filter(statut=Statut.EN_ATTENTE).values_list("pk", "fidele_id"))
    deja = _avec_envoi([pk for pk, _f in attente], cle="invitation")
    a_creer = [EnvoiInvitation(invitation_id=pk, type=Type.INVITATION, cle="invitation", prevu_le=quand,
                               canal=EnvoiInvitation.Canal.EMAIL if f is None else EnvoiInvitation.Canal.PUSH)
               for pk, f in attente if pk not in deja]
    EnvoiInvitation.objects.bulk_create(a_creer, ignore_conflicts=True, batch_size=500)
    if quand <= timezone.now():
        transaction.on_commit(declencher)
    return len(a_creer)


def _avec_envoi(ids, **filtres):
    """Invitations (parmi `ids`) ayant déjà un envoi correspondant : par paquets sur l'index invitation_id."""
    trouves = set()
    for i in range(0, len(ids), 1000):
        trouves.update(EnvoiInvitation.objects.filter(invitation_id__in=ids[i:i + 1000], **filtres)
                       .values_list("invitation_id", flat=True))
    return trouves


def sur_publication(evenement):
    """L'événement vient d'être publié : campagnes « à la publication » validées envoyées."""
    for c in CampagneInvitation.objects.filter(evenement=evenement, envoi=CampagneInvitation.Envoi.PUBLICATION,
                                               statut=CampagneInvitation.Statut.VALIDEE):
        planifier_invitations(c, timezone.now())


def annuler_campagne(campagne, user=None, motif="Campagne annulée"):
    """Invitations annulées, relances et rappels arrêtés ; les invités déjà notifiés (hors déclinés) sont prévenus."""
    maintenant = timezone.now()
    with transaction.atomic():
        prevenir = list(campagne.invitations.filter(envoyee_le__isnull=False)
                        .exclude(statut__in=[Statut.DECLINEE, Statut.ANNULEE]))
        # Par paquets sur l'index invitation_id : temps linéaire même sans statistiques à jour (10 000 invités)
        ids = list(campagne.invitations.values_list("pk", flat=True))
        for i in range(0, len(ids), 1000):
            EnvoiInvitation.objects.filter(invitation_id__in=ids[i:i + 1000], statut=EnvoiInvitation.Statut.PREVU).update(
                statut=EnvoiInvitation.Statut.IGNORE, motif=motif)
            Invitation.objects.filter(pk__in=ids[i:i + 1000]).exclude(statut=Statut.ANNULEE).update(
                statut=Statut.ANNULEE, updated_at=maintenant)
        campagne.statut, campagne.annulee_le = CampagneInvitation.Statut.ANNULEE, maintenant
        campagne.save(update_fields=["statut", "annulee_le", "updated_at"])
        canal = {True: EnvoiInvitation.Canal.EMAIL, False: EnvoiInvitation.Canal.PUSH}
        EnvoiInvitation.objects.bulk_create(
            [EnvoiInvitation(invitation=inv, type=Type.ANNULATION, cle="annulation", prevu_le=maintenant, cree_par=user,
                             canal=canal[inv.fidele_id is None]) for inv in prevenir],
            ignore_conflicts=True, batch_size=1000)
        transaction.on_commit(declencher)
    return len(prevenir)


# ------------------------------------------------------------------------------------------------ réponses
def _inscrire(invitation, inscrit):
    """Membre : acceptée = inscrite (sans présence) ; sinon l'inscription non pointée est retirée. Les externes
    n'ont pas d'inscription : leur acceptation et leur présence (PresenceExterne) sont suivies à part."""
    from event.models import ParticipationEvenement
    if invitation.fidele_id is None:
        return
    if inscrit:
        try:
            with transaction.atomic():
                ParticipationEvenement.objects.get_or_create(fidele_id=invitation.fidele_id,
                                                             evenement_id=invitation.evenement_id)
        except IntegrityError:
            pass
    else:
        ParticipationEvenement.objects.filter(fidele_id=invitation.fidele_id, evenement_id=invitation.evenement_id,
                                              qr_code_scanned=False).delete()


def repondre(invitation_id, user, statut, maintenant=None):
    """Réponse du membre (application, notification, portail) ; modification possible jusqu'au début."""
    return _repondre(Invitation.objects.filter(pk=invitation_id, fidele__user=user), statut, maintenant)


def repondre_externe(invitation, statut, maintenant=None):
    """Réponse d'un invité par son lien personnel (confirmation explicite POST, jamais à l'ouverture du lien)."""
    return _repondre(Invitation.objects.filter(pk=invitation.pk, jeton_version=invitation.jeton_version,
                                               lien_actif=True), statut, maintenant)


def _repondre(qs, statut, maintenant=None):
    maintenant = maintenant or timezone.now()
    if statut not in REPONSES:
        raise ErreurInvitation("Réponse invalide.")
    with transaction.atomic():
        inv = qs.select_for_update(of=("self",)).select_related("evenement", "campagne", "fidele", "externe").first()
        if inv is None:
            raise Invitation.DoesNotExist
        if inv.statut == Statut.ANNULEE or inv.campagne.statut == CampagneInvitation.Statut.ANNULEE:
            raise ErreurInvitation("Cette invitation a été annulée.")
        if inv.envoyee_le is None:
            raise ErreurInvitation("Invitation pas encore envoyée.")
        if inv.evenement.date_fin <= maintenant:
            raise ErreurInvitation("L'événement est terminé.")
        if inv.statut == statut:
            return inv, False  # double clic, action répétée depuis un autre appareil
        inv.statut, inv.repondu_le, inv.reponses = statut, maintenant, inv.reponses + 1
        inv.save(update_fields=["statut", "repondu_le", "reponses", "updated_at"])
        annuler_prevus(inv, [Type.RELANCE, Type.PEUT_ETRE, Type.RAPPEL, Type.RELANCE_MANUELLE], "réponse reçue")
        if statut == Statut.ACCEPTEE:
            planifier_rappels(inv, maintenant)
        elif statut == Statut.PEUT_ETRE:
            planifier_peut_etre(inv, maintenant)
        _inscrire(inv, statut == Statut.ACCEPTEE)
    return inv, True


def marquer_vue(invitation):
    if invitation.vue_le is None:
        Invitation.objects.filter(pk=invitation.pk, vue_le__isnull=True).update(vue_le=timezone.now())


def sur_presence_confirmee(fidele, evenement, externe=None):
    """Présence confirmée (scan, pass, page web) : plus aucun rappel ni relance d'invitation pour cet événement."""
    qs = Invitation.objects.filter(evenement=evenement)
    qs = qs.filter(externe=externe) if externe is not None else qs.filter(fidele=fidele)
    for inv in qs:
        annuler_prevus(inv, list(RAPPELS), "présence confirmée")


# ------------------------------------------------------------------------------------------------ événement modifié
def sur_modification(evenement, changements):
    """Date, heure ou lieu modifiés : les invités concernés sont prévenus et leurs rappels reprogrammés."""
    maintenant = timezone.now()
    actives = (Invitation.objects.filter(evenement=evenement, envoyee_le__isnull=False)
               .exclude(statut__in=[Statut.DECLINEE, Statut.ANNULEE]).select_related("campagne", "evenement"))
    n = 0
    with transaction.atomic():
        for inv in actives:
            annuler_prevus(inv, [Type.RAPPEL, Type.RELANCE, Type.PEUT_ETRE], "événement modifié")
            planifier(inv, Type.MODIFICATION, f"modification:{_stamp(maintenant)}", maintenant,
                      details={"changements": sorted(changements)})
            if inv.statut == Statut.ACCEPTEE:
                planifier_rappels(inv, maintenant)
            elif inv.statut == Statut.EN_ATTENTE:
                planifier_relances(inv, maintenant)
            elif inv.statut == Statut.PEUT_ETRE and inv.repondu_le:
                planifier_peut_etre(inv, maintenant)
            n += 1
        transaction.on_commit(declencher)
    return n


def planifier_remerciements(maintenant=None):
    """Après l'événement : remerciement (et médias) aux invités ayant accepté ou dont la présence est confirmée."""
    from event.models import ParticipationEvenement

    from .models import ParametresMobilisation
    maintenant = maintenant or timezone.now()
    delai = timedelta(hours=ParametresMobilisation.courant().delai_remerciement_h)
    n = 0
    for c in (CampagneInvitation.objects.filter(statut=CampagneInvitation.Statut.ENVOYEE, remerciement_planifie=False,
                                                evenement__date_fin__lte=maintenant - delai)
              .select_related("evenement")):
        if c.evenement.date_fin + delai > maintenant:
            continue
        with transaction.atomic():
            c.remerciement_planifie = True
            c.save(update_fields=["remerciement_planifie", "updated_at"])
            if not c.reglage("remerciement") or maintenant - c.evenement.date_fin > timedelta(days=3):
                continue
            from .models import PresenceExterne
            presents = set(ParticipationEvenement.objects.filter(evenement=c.evenement, qr_code_scanned=True)
                           .values_list("fidele_id", flat=True))
            presents_x = set(PresenceExterne.objects.filter(evenement=c.evenement).values_list("externe_id", flat=True))
            for inv in c.invitations.exclude(statut__in=[Statut.DECLINEE, Statut.ANNULEE]).filter(
                    envoyee_le__isnull=False):
                present = (inv.fidele_id in presents) if inv.fidele_id else (inv.externe_id in presents_x)
                if inv.statut == Statut.ACCEPTEE or present:
                    planifier(inv, Type.REMERCIEMENT, "remerciement", maintenant, details={"present": present})
                    n += 1
    return n


def relancer(campagne, user, statuts, ids=None, maintenant=None):
    """Relance ciblée depuis la console (au plus une par invitation toutes les 12 h)."""
    maintenant = maintenant or timezone.now()
    statuts = [s for s in statuts if s in (Statut.EN_ATTENTE, Statut.PEUT_ETRE)]
    qs = campagne.invitations.filter(statut__in=statuts, envoyee_le__isnull=False)
    if ids:
        qs = qs.filter(pk__in=ids)
    cibles = list(qs)
    recentes = _avec_envoi([i.pk for i in cibles], type=Type.RELANCE_MANUELLE,
                           created_at__gte=maintenant - timedelta(hours=12))
    n = 0
    with transaction.atomic():
        for inv in (i for i in cibles if i.pk not in recentes):
            planifier(inv, Type.RELANCE_MANUELLE, f"manuelle:{_stamp(maintenant)}", maintenant, user=user)
            n += 1
        transaction.on_commit(declencher)
    return n


def declencher():
    """Traitement immédiat des envois échus (Celery si disponible, sinon dans le processus)."""
    try:
        from .tasks import traiter_envois
        traiter_envois.delay()
    except Exception:  # broker indisponible : traitement direct, jamais bloquant pour l'utilisateur
        logger.warning("File Celery indisponible : envois d'invitations traités directement")
        from .envoi import traiter
        try:
            traiter()
        except Exception:
            logger.exception("Traitement direct des envois d'invitations en échec")


# ------------------------------------------------------------------------------------------------ rattachement
def rattacher(user):
    """Après inscription et vérification de l'e-mail : invitations et présences de l'invité externe portant cette
    adresse reprises par le compte (sans doublon si le membre était déjà invité). Retourne le nombre repris."""
    from event.models import ParticipationEvenement
    from fidele.models import Fidele

    from .models import InviteExterne, PresenceExterne
    email = (user.email or "").strip().lower()
    fidele = Fidele.objects.filter(user=user).first()
    x = InviteExterne.objects.filter(email=email).first() if email else None
    if x is None or (x.user_id and x.user_id != user.pk):
        return 0
    n = 0
    with transaction.atomic():
        if x.user_id is None:
            x.user, x.rattache_le = user, timezone.now()
            x.save(update_fields=["user", "rattache_le", "updated_at"])
        if fidele is None:
            return 0
        for inv in Invitation.objects.filter(externe=x, fidele__isnull=True):
            if Invitation.objects.filter(campagne_id=inv.campagne_id, fidele=fidele).exists():
                continue  # déjà invité comme membre : l'invitation de membre fait foi
            inv.fidele = fidele
            inv.save(update_fields=["fidele", "updated_at"])
            EnvoiInvitation.objects.filter(invitation=inv, statut=EnvoiInvitation.Statut.PREVU).update(
                canal=EnvoiInvitation.Canal.PUSH)
            if inv.statut == Statut.ACCEPTEE:
                _inscrire(inv, True)
            n += 1
        for pe in PresenceExterne.objects.filter(externe=x):
            p, _ = ParticipationEvenement.objects.get_or_create(fidele=fidele, evenement_id=pe.evenement_id,
                                                                defaults={"qr_code_scanned": True})
            if not p.qr_code_scanned:
                ParticipationEvenement.objects.filter(pk=p.pk).update(qr_code_scanned=True)
    return n


def rattacher_si_verifie(user):
    """Rattachement paresseux (connexion sociale, e-mail vérifié avant la création de l'invitation)."""
    from allauth.account.models import EmailAddress

    from .models import InviteExterne
    email = (user.email or "").strip().lower()
    if not email or not InviteExterne.objects.filter(email=email, invitations__fidele__isnull=True).exists():
        return 0
    if not EmailAddress.objects.filter(user=user, email__iexact=email, verified=True).exists():
        return 0
    return rattacher(user)

"""Envoi des notifications d'invitation (tâche périodique et déclenchement immédiat).

1. Sélection des envois échus (verrou `skip_locked` : deux exécutions concurrentes ne prennent jamais le même).
2. Décision : statut de l'invitation, événement passé, présence confirmée, préférences, plage silencieuse (report),
   fréquence maximale par jour (report au lendemain), regroupement des rappels en retard.
3. Envois marqués « envoyés » avant l'appel réseau (jamais deux fois) ; notification in-app ; push FCM par lots
   de 500 ; panne temporaire → nouvelle tentative (3 au plus), jeton expiré → appareil retiré.

Appareils 1.14.0+ (`Device.app_version`) : message de données affiché par l'application avec visuel et actions
Accepter / Peut-être / Décliner (Android) ou catégorie de notification (iOS). Versions antérieures : notification
classique qui ouvre l'application. Sans appareil enregistré : sujet `user_<id>` (comportement historique).
"""
import logging
from collections import defaultdict
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Count, F
from django.utils import timezone

from fidele.models import Fidele

from . import spirituel
from .models import CampagneInvitation, EnvoiInvitation, Invitation, ParametresMobilisation, PreferencesInvitations
from .services import RAPPELS, planifier_relances_lot

logger = logging.getLogger(__name__)
Type = EnvoiInvitation.Type
S = EnvoiInvitation.Statut
VERSION_ACTIONS = (1, 14, 0)
TAILLE_LOT = 500
TENTATIVES_MAX = 3
AVEC_INAPP = {Type.INVITATION, Type.MODIFICATION, Type.ANNULATION, Type.REMERCIEMENT, Type.RELANCE_MANUELLE}
AVEC_ACTIONS = {Type.INVITATION, Type.RELANCE, Type.PEUT_ETRE, Type.RELANCE_MANUELLE}
URGENCE = timedelta(hours=12)  # modification ou annulation proche du début : plage silencieuse ignorée
ERREURS_TEMPORAIRES = {"unavailable", "internal", "quota-exceeded", "quota_exceeded", "deadline-exceeded"}
JETON_INVALIDE = {"registration-token-not-registered", "unregistered", "not-found", "invalid-argument"}


# ------------------------------------------------------------------------------------------------ outils
def url_absolue(chemin):
    if not chemin:
        return ""
    if chemin.startswith("http"):
        return chemin
    base = getattr(settings, "URL_PUBLIQUE", "") or settings.SITE_URL.rsplit("/api", 1)[0]
    return base.rstrip("/") + chemin


def version(v):
    try:
        return tuple(int(x) for x in str(v).split("+")[0].split(".")[:3])
    except ValueError:
        return ()


def en_silence(t, debut, fin):
    if debut == fin:
        return False
    return debut <= t < fin if debut < fin else (t >= debut or t < fin)


def apres_silence(dt, debut, fin):
    """Premier instant hors plage silencieuse (heure locale) à partir de `dt`."""
    local = timezone.localtime(dt)
    if not en_silence(local.time(), debut, fin):
        return dt
    sortie = local.replace(hour=fin.hour, minute=fin.minute, second=0, microsecond=0)
    if sortie <= local:
        sortie += timedelta(days=1)
    return sortie


def _quand(minutes):
    if minutes >= 2 * 1440:
        return f"dans {minutes // 1440} jours"
    if minutes >= 1440:
        return "demain"
    if minutes >= 120:
        return f"dans {minutes // 60} heures"
    if minutes >= 60:
        return "dans une heure"
    return f"dans {minutes} minutes"


def contenu(envoi):
    """Titre, corps et données de la notification (données limitées pour rester sous 4 Ko)."""
    inv = envoi.invitation
    c, ev = inv.campagne, inv.evenement
    v = spirituel.valeurs(c, inv.fidele)
    lieu_date = f"{v['date']} à {v['heure']} · {v['lieu']}"
    t = envoi.type
    if t == Type.INVITATION:
        titre, corps = spirituel.titre_notification(c, inv.fidele), f"{v['organisateur']} vous invite · {lieu_date}"
    elif t in (Type.RELANCE, Type.RELANCE_MANUELLE):
        titre, corps = f"Votre réponse est attendue · {ev.titre}", f"Serez-vous des nôtres ? {lieu_date}"
    elif t == Type.PEUT_ETRE:
        titre, corps = f"Confirmez-vous votre venue ? · {ev.titre}", f"Vous avez répondu « peut-être ». {lieu_date}"
    elif t == Type.RAPPEL:
        minutes = int(envoi.details.get("minutes") or 0)
        titre = f"Rappel · {ev.titre}"
        corps = f"C'est {_quand(minutes)} : {lieu_date}."
        if minutes <= 180 and hasattr(ev, "zone_presence"):
            corps += " Pensez à scanner le QR code à votre arrivée."
    elif t == Type.MODIFICATION:
        titre, corps = f"Changement · {ev.titre}", f"Informations mises à jour : {lieu_date}."
    elif t == Type.ANNULATION:
        titre = f"Annulé · {ev.titre}"
        corps = f"{v['organisateur']} vous informe que l'événement du {v['date']} est annulé."
    else:  # remerciement
        titre = f"Merci · {ev.titre}"
        corps = spirituel.rendre(c.message_remerciement, v) or "Merci pour votre présence et votre engagement."
        if c.lien_medias:
            corps += " Les médias de l'événement sont disponibles."
    verset = (c.versets or [None])[0]
    donnees = {
        "type": "invitation", "id": inv.pk, "evenement": ev.pk, "envoi": t, "statut": inv.statut,
        "titre": titre, "corps": corps, "evenement_titre": ev.titre, "organisateur": v["organisateur"],
        "assemblee": v["assemblee"], "date": v["date"], "heure": v["heure"], "lieu": v["lieu"],
        "image": url_absolue(ev.banner.url) if ev.banner else "",
        "exhortation": spirituel.message(c, inv.fidele)[:280] if t == Type.INVITATION else "",
        "verset": f"{verset['texte'][:200]} — {verset['reference']}" if verset and t == Type.INVITATION else "",
        "actions": "1" if t in AVEC_ACTIONS and inv.statut != Invitation.Statut.ANNULEE else "",
        "lien": f"allianceconnect://invitation/{inv.pk}",
        "medias": c.lien_medias if t == Type.REMERCIEMENT else "",
    }
    return {"titre": titre[:160], "corps": corps[:300], "data": donnees}


# ------------------------------------------------------------------------------------------------ décision
def _cle(inv):
    """Destinataire : membre (compte) ou invité externe (e-mail)."""
    return ("u", inv.fidele.user_id) if inv.fidele_id else ("x", inv.externe_id)


def _rappels_du_jour(rappels, debut_jour):
    """Rappels déjà envoyés aujourd'hui par destinataire (toutes campagnes) : recherches indexées successives,
    sans jointure (temps linéaire même sur une table sans statistiques à jour)."""
    if not rappels:
        return {}
    fideles = {e.invitation.fidele_id for e in rappels if e.invitation.fidele_id}
    externes = {e.invitation.externe_id for e in rappels if not e.invitation.fidele_id}
    users = dict(Fidele.objects.filter(pk__in=fideles).values_list("pk", "user_id")) if fideles else {}
    cle_de = {}
    if fideles:
        for pk, f in Invitation.objects.filter(fidele_id__in=fideles).values_list("pk", "fidele_id"):
            cle_de[pk] = ("u", users.get(f))
    if externes:
        for pk, x in Invitation.objects.filter(externe_id__in=externes, fidele__isnull=True).values_list("pk", "externe_id"):
            cle_de[pk] = ("x", x)
    ids, compte = list(cle_de), {}
    for i in range(0, len(ids), 1000):
        for inv, n in (EnvoiInvitation.objects.filter(invitation_id__in=ids[i:i + 1000], statut=S.ENVOYE,
                                                      type__in=list(RAPPELS), envoye_le__gte=debut_jour)
                       .values_list("invitation_id").annotate(n=Count("id"))):
            compte[cle_de[inv]] = compte.get(cle_de[inv], 0) + n
    return compte


def _decider(lot, maintenant, params):
    """Répartit le lot : à envoyer, reportés, ignorés (enregistrés), selon les règles."""
    from event.models import ParticipationEvenement

    from .models import PresenceExterne
    users = {e.invitation.fidele.user_id for e in lot if e.invitation.fidele_id}
    prefs = {p.user_id: p for p in PreferencesInvitations.objects.filter(user_id__in=users)}
    debut_jour = timezone.localtime(maintenant).replace(hour=0, minute=0, second=0, microsecond=0)
    du_jour = _rappels_du_jour([e for e in lot if e.type in RAPPELS], debut_jour)
    externes = {e.invitation.externe_id for e in lot if e.invitation.externe_id}
    presents = set(ParticipationEvenement.objects.filter(
        qr_code_scanned=True, fidele_id__in={e.invitation.fidele_id for e in lot if e.invitation.fidele_id},
        evenement_id__in={e.invitation.evenement_id for e in lot}).values_list("fidele_id", "evenement_id"))
    presents_x = set(PresenceExterne.objects.filter(externe_id__in=externes).values_list("externe_id", "evenement_id"))
    # Rappels en retard d'une même invitation (serveur arrêté) : seul le plus proche du début part
    derniers = {}
    for e in lot:
        if e.type in RAPPELS:
            derniers[e.invitation_id] = max(derniers.get(e.invitation_id, e.prevu_le), e.prevu_le)

    a_envoyer, modifies = [], []

    def ignorer(e, motif):
        e.statut, e.motif = S.IGNORE, motif
        modifies.append(e)

    def reporter(e, quand, motif):
        e.prevu_le, e.motif = quand, motif
        modifies.append(e)

    for e in lot:
        inv, ev = e.invitation, e.invitation.evenement
        cle = _cle(inv)
        p = prefs.get(cle[1]) if cle[0] == "u" else None
        p = p or PreferencesInvitations(user_id=cle[1] if cle[0] == "u" else None)
        if inv.statut == Invitation.Statut.ANNULEE and e.type != Type.ANNULATION:
            ignorer(e, "invitation annulée")
            continue
        if inv.fidele_id is None and inv.externe.desinscrit_le:
            ignorer(e, "désinscrit des e-mails")
            continue
        if e.type != Type.REMERCIEMENT and e.type != Type.ANNULATION and ev.date_fin <= maintenant:
            ignorer(e, "événement terminé")
            continue
        if e.type in RAPPELS:
            attendu = {Type.RELANCE: [Invitation.Statut.EN_ATTENTE], Type.PEUT_ETRE: [Invitation.Statut.PEUT_ETRE],
                       Type.RAPPEL: [Invitation.Statut.ACCEPTEE],
                       Type.RELANCE_MANUELLE: [Invitation.Statut.EN_ATTENTE, Invitation.Statut.PEUT_ETRE]}[e.type]
            if inv.statut not in attendu:
                ignorer(e, "réponse déjà donnée")
                continue
            if (inv.fidele_id, inv.evenement_id) in presents or (inv.externe_id, inv.evenement_id) in presents_x:
                ignorer(e, "présence confirmée")
                continue
            if e.type != Type.RELANCE_MANUELLE and ev.date_debut <= maintenant:
                ignorer(e, "événement commencé")
                continue
            if e.prevu_le < derniers.get(inv.pk, e.prevu_le):
                ignorer(e, "regroupé avec un rappel plus récent")
                continue
            if not p.rappels or not inv.rappels_actifs:
                ignorer(e, "rappels refusés par le destinataire")
                continue
        debut, fin = p.silence_debut or params.silence_debut, p.silence_fin or params.silence_fin
        urgent = e.type in (Type.MODIFICATION, Type.ANNULATION) and ev.date_debut - maintenant < URGENCE
        if not urgent and en_silence(timezone.localtime(maintenant).time(), debut, fin):
            quand = apres_silence(maintenant, debut, fin)
            if e.type in RAPPELS and quand >= ev.date_debut:
                ignorer(e, "plage silencieuse jusqu'au début")
            else:
                reporter(e, quand, "plage silencieuse")
            continue
        if e.type in RAPPELS:
            maximum = p.max_par_jour or params.max_par_jour
            if du_jour.get(cle, 0) >= maximum:
                demain = apres_silence(debut_jour + timedelta(days=1), debut, fin)
                if demain >= ev.date_debut:
                    ignorer(e, "fréquence maximale atteinte")
                else:
                    reporter(e, demain, "fréquence maximale atteinte")
                continue
            du_jour[cle] = du_jour.get(cle, 0) + 1
        a_envoyer.append((e, p))
    return a_envoyer, modifies


# ------------------------------------------------------------------------------------------------ envoi
def traiter(maintenant=None, limite=1000):
    """Traite les envois échus. Retourne {envoyes, ignores, reportes, echecs}."""
    from . import courriel
    maintenant = maintenant or timezone.now()
    params = ParametresMobilisation.courant()
    bilan = {"envoyes": 0, "ignores": 0, "reportes": 0, "echecs": 0}
    with transaction.atomic():
        # 1) Verrou des envois échus, sans jointure (index statut/prevu_le) ; 2) chargement par clé primaire
        ids = list(EnvoiInvitation.objects.select_for_update(skip_locked=True)
                   .filter(statut=S.PREVU, prevu_le__lte=maintenant).order_by("prevu_le")
                   .values_list("pk", flat=True)[:limite])
        lot = list(EnvoiInvitation.objects.filter(pk__in=ids)
                   .select_related("invitation__campagne__evenement__eglise", "invitation__evenement__eglise",
                                   "invitation__evenement__type", "invitation__fidele__user", "invitation__externe")
                   .order_by("prevu_le"))
        if not lot:
            return bilan
        a_envoyer, modifies = _decider(lot, maintenant, params)
        for e in modifies:
            bilan["ignores" if e.statut == S.IGNORE else "reportes"] += 1
            e.save(update_fields=["statut", "motif", "prevu_le"])
        sortants, envoyes, nouvelles, campagnes, inapp = [], [], [], set(), []
        for e, p in a_envoyer:
            e.statut, e.envoye_le, e.tentatives = S.ENVOYE, maintenant, e.tentatives + 1
            envoyes.append(e.pk)
            inv = e.invitation
            if e.type == Type.INVITATION and inv.envoyee_le is None:
                inv.envoyee_le = maintenant
                nouvelles.append(inv)
                campagnes.add(inv.campagne_id)
            c = contenu(e)
            if inv.fidele_id and e.type in AVEC_INAPP:
                inapp.append((inv.fidele.user_id, c))
            sortants.append((e, c, p.notifications if inv.fidele_id else True))
        # Écritures groupées (marqués « envoyés » avant l'appel réseau : jamais envoyés deux fois)
        EnvoiInvitation.objects.filter(pk__in=envoyes).update(statut=S.ENVOYE, envoye_le=maintenant,
                                                              tentatives=F("tentatives") + 1)
        if nouvelles:
            Invitation.objects.filter(pk__in=[i.pk for i in nouvelles], envoyee_le__isnull=True).update(
                envoyee_le=maintenant, updated_at=maintenant)
            planifier_relances_lot(nouvelles, maintenant)
            CampagneInvitation.objects.filter(pk__in=campagnes).exclude(
                statut__in=[CampagneInvitation.Statut.ENVOYEE, CampagneInvitation.Statut.ANNULEE]).update(
                statut=CampagneInvitation.Statut.ENVOYEE, envoyee_le=maintenant)
        _inapp_lot(inapp)
    membres = [(e, c, autorise) for e, c, autorise in sortants if e.invitation.fidele_id]
    externes = [(e, c) for e, c, _a in sortants if not e.invitation.fidele_id]
    resultats_push = pousser([(e.invitation.fidele.user_id, c) for e, c, autorise in membres if autorise])
    resultats = {}
    for e, c, autorise in membres:
        resultats[e.pk] = (resultats_push.get(e.invitation.fidele.user_id, {}) if autorise
                           else {"push": "désactivé par le membre"})
    resultats.update(courriel.envoyer(externes))
    a_maj = []
    for e, _c, _a in sortants:
        r = resultats.get(e.pk, {})
        e.details = {**e.details, **r}
        if r.get("temporaire") and e.tentatives < TENTATIVES_MAX:
            e.statut, e.prevu_le, e.motif = S.PREVU, maintenant + timedelta(minutes=5 * e.tentatives), "nouvelle tentative"
            bilan["reportes"] += 1
        else:
            echec = bool(r.get("temporaire")) or (e.canal == EnvoiInvitation.Canal.EMAIL and "erreur" in r)
            e.statut = S.ECHEC if echec else S.ENVOYE
            e.motif = (r.get("erreur") or "service indisponible")[:120] if echec else ""
            bilan["echecs" if echec else "envoyes"] += 1
        a_maj.append(e)
    EnvoiInvitation.objects.bulk_update(a_maj, ["details", "statut", "motif", "prevu_le"], batch_size=500)
    return bilan


def _inapp(user_id, c):
    _inapp_lot([(user_id, c)])


def _inapp_lot(entrees):
    """Notifications in-app (centre de notifications de l'application), écrites par lots."""
    if not entrees:
        return
    from fidele.models import Notification, NotificationUser
    notifs = Notification.objects.bulk_create(
        [Notification(type="invitation", title=c["titre"], body=c["corps"], data=c["data"]) for _u, c in entrees],
        batch_size=500)
    NotificationUser.objects.bulk_create([NotificationUser(user_id=u, notification=n)
                                          for (u, _c), n in zip(entrees, notifs)], batch_size=500)


def _messages(user_id, appareils, c):
    """Messages FCM d'un destinataire : un par appareil connu, sinon le sujet personnel."""
    from firebase_admin import messaging

    from abmci.notifications.fcm import _normalize_topic, _str_dict
    d = c["data"]
    donnees = _str_dict(d)
    tag = f"invitation-{d['id']}"
    image = d.get("image") or None
    categorie = "INVITATION" if d.get("actions") else None

    def apns(alerte=True):
        aps = messaging.Aps(alert=messaging.ApsAlert(title=c["titre"], body=c["corps"]) if alerte else None,
                            sound="default", category=categorie, mutable_content=bool(image), thread_id=tag)
        return messaging.APNSConfig(headers={"apns-priority": "10"}, payload=messaging.APNSPayload(aps=aps))

    def classique(**cible):
        return messaging.Message(
            data=donnees, notification=messaging.Notification(title=c["titre"], body=c["corps"], image=image),
            android=messaging.AndroidConfig(priority="high", ttl=timedelta(days=2), collapse_key=tag,
                                            notification=messaging.AndroidNotification(tag=tag, image=image)),
            apns=apns(), **cible)

    if not appareils:
        return [classique(topic=_normalize_topic(f"user_{user_id}"))]
    sortie = []
    for a in appareils:
        if version(a.app_version) >= VERSION_ACTIONS:
            if a.platform == "ios":
                sortie.append(messaging.Message(data={**donnees, "afficher": ""}, token=a.token, apns=apns()))
            else:  # données seules : l'application affiche visuel et actions
                sortie.append(messaging.Message(data={**donnees, "afficher": "1"}, token=a.token,
                                                android=messaging.AndroidConfig(priority="high",
                                                                                ttl=timedelta(days=2))))
        else:
            sortie.append(classique(token=a.token))
    return sortie


def pousser(destinataires):
    """Push FCM par lots ; {user_id: {appareils, ok, echecs, temporaire}}."""
    from abmci.notifications.fcm import is_configured
    if not destinataires:
        return {}
    if not is_configured():
        return {u: {"push": "non configuré"} for u, _ in destinataires}
    from firebase_admin import messaging

    from abmci.notifications.fcm import _ensure_initialized
    from fidele.models import Device
    _ensure_initialized()
    appareils = defaultdict(list)
    for a in Device.objects.filter(user_id__in={u for u, _ in destinataires}):
        appareils[a.user_id].append(a)
    file = []  # (user_id, jeton ou None, message)
    for u, c in destinataires:
        for m in _messages(u, appareils.get(u, []), c):
            file.append((u, getattr(m, "token", None), m))
    resultats = defaultdict(lambda: {"appareils": 0, "ok": 0, "echecs": []})
    invalides = []
    for i in range(0, len(file), TAILLE_LOT):
        tranche = file[i:i + TAILLE_LOT]
        try:
            reponse = messaging.send_each([m for _, _, m in tranche])
            reponses = reponse.responses
        except Exception as exc:  # réseau ou authentification : tout le lot sera retenté
            logger.warning("FCM indisponible pour un lot d'invitations : %s", exc)
            reponses = [None] * len(tranche)
        for (u, jeton, _), r in zip(tranche, reponses):
            res = resultats[u]
            res["appareils"] += 1
            if r is not None and r.success:
                res["ok"] += 1
                continue
            code = str(getattr(getattr(r, "exception", None), "code", "") or ("indisponible" if r is None else "")).lower()
            res["echecs"].append(code or "erreur")
            if jeton and code in JETON_INVALIDE:
                invalides.append(jeton)
    if invalides:
        Device.objects.filter(token__in=invalides).delete()
    for res in resultats.values():
        res["temporaire"] = res["ok"] == 0 and bool(res["echecs"]) and all(
            e in ERREURS_TEMPORAIRES or e == "indisponible" for e in res["echecs"])
    return dict(resultats)


def envoyer_annulation_directe(destinataires):
    """Événement supprimé (invitations effacées avec lui) : annulation in-app + push sans journal."""
    sortants = []
    for user_id, titre, corps, evenement_id in destinataires:
        c = {"titre": titre, "corps": corps,
             "data": {"type": "invitation", "id": 0, "evenement": evenement_id, "envoi": Type.ANNULATION,
                      "titre": titre, "corps": corps, "actions": "", "statut": "annulee"}}
        try:
            _inapp(user_id, c)
        except Exception:
            logger.exception("Annulation in-app non enregistrée")
        sortants.append((user_id, c))
    try:
        return pousser(sortants)
    except Exception:
        logger.exception("Annulation d'événement non envoyée")
        return {}

"""Présence effective sans application.

- Pass personnel scanné par un agent d'accueil authentifié (console).
- QR de l'événement lu par l'appareil photo → page web : identification par le lien personnel (enregistré sur le
  téléphone à l'ouverture de l'invitation) ou par un code à usage unique envoyé par e-mail.
Mêmes règles que le scan dans l'application : fenêtre de pointage, QR dynamique si exigé, pointage unique.
Accepter une invitation ≠ présence : seule une de ces voies enregistre la présence.
"""
import hashlib
import hmac
import secrets

from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.utils import timezone

from . import liens
from .models import CampagneInvitation, InviteExterne, Invitation, PresenceExterne

OTP_DUREE_S = 10 * 60
OTP_ESSAIS = 5
OTP_DEMANDES_EMAIL = 3  # par quart d'heure
OTP_DEMANDES_IP = 10  # par heure


class PointageRefuse(Exception):
    def __init__(self, message, code="refuse"):
        super().__init__(message)
        self.message, self.code = message, code


def _h(valeur):
    return hmac.new(settings.SECRET_KEY.encode(), str(valeur).encode(), hashlib.sha256).hexdigest()


def verifier_fenetre(evenement, maintenant=None):
    from event import presence
    ouverture, fermeture = presence.fenetre_scan(evenement)
    maintenant = maintenant or timezone.now()
    if maintenant < ouverture:
        raise PointageRefuse("Le pointage n'est pas encore ouvert.", "pas_ouvert")
    if maintenant > fermeture:
        raise PointageRefuse("Le pointage est fermé.", "ferme")


def verifier_qr_sur_place(evenement, contenu_qr):
    """QR dynamique exigé : le paramètre signé du QR affiché sur place doit être récent."""
    from event import presence
    zone = presence.zone_de(evenement)
    if zone is not None and zone.actif and zone.qr_dynamique:
        if presence.verifier_qr(contenu_qr or "") != evenement.code:
            raise PointageRefuse("Scannez le QR code affiché sur place (il change toutes les 30 secondes).",
                                 "qr_dynamique")


def marquer_present(evenement, *, fidele=None, externe=None, invitation=None, methode, agent=None):
    """Présence enregistrée une seule fois ; renvoie (nouvelle, horodatage)."""
    from event import presence
    from event.models import ParticipationEvenement

    from .services import sur_presence_confirmee
    maintenant = timezone.now()
    if fidele is not None:
        with transaction.atomic():
            try:
                p, cree = ParticipationEvenement.objects.get_or_create(fidele=fidele, evenement=evenement,
                                                                       defaults={"qr_code_scanned": True})
            except IntegrityError:
                p, cree = ParticipationEvenement.objects.get(fidele=fidele, evenement=evenement), False
            nouvelle = cree or not p.qr_code_scanned
            if nouvelle:
                ParticipationEvenement.objects.filter(pk=p.pk).update(qr_code_scanned=True)
                presence.confirmer(fidele, evenement)  # rappels de présence arrêtés sur tous les appareils
        sur_presence_confirmee(fidele, evenement)
        return nouvelle, maintenant
    with transaction.atomic():
        try:
            pe, cree = PresenceExterne.objects.get_or_create(
                evenement=evenement, externe=externe,
                defaults={"invitation": invitation, "methode": methode, "pointe_par": agent})
        except IntegrityError:
            pe, cree = PresenceExterne.objects.get(evenement=evenement, externe=externe), False
    sur_presence_confirmee(None, evenement, externe=externe)
    return cree, pe.pointe_le


def _destinataire(invitation):
    if invitation.fidele_id:
        u = invitation.fidele.user
        return {"type": "membre", "nom": u.get_full_name() or u.username, "organisation": ""}
    x = invitation.externe
    return {"type": "externe", "nom": x.nom_complet, "organisation": x.organisation}


def pointer_pass(evenement, contenu, agent):
    """Agent d'accueil : pass personnel scanné (ou saisi)."""
    try:
        inv = liens.depuis_pass(contenu)
    except liens.LienInvalide as e:
        raise PointageRefuse(e.message, "pass_invalide")
    if inv.evenement_id != evenement.pk:
        raise PointageRefuse(f"Ce pass est celui de « {inv.evenement.titre} ».", "autre_evenement")
    if inv.statut == Invitation.Statut.ANNULEE:
        raise PointageRefuse("Invitation annulée.", "annulee")
    verifier_fenetre(evenement)
    nouvelle, quand = marquer_present(evenement, fidele=inv.fidele, externe=inv.externe, invitation=inv,
                                      methode=PresenceExterne.Methode.PASS, agent=agent)
    return {**_destinataire(inv), "statut_invitation": inv.statut, "deja": not nouvelle,
            "pointe_le": quand, "invitation": inv.pk}


# ------------------------------------------------------------------------------------------------ code e-mail
def _cle_otp(evenement, email):
    return f"invitations:otp:{evenement.pk}:{_h(email)[:32]}"


def _compter(cle, limite, duree):
    n = cache.get(cle, 0)
    if n >= limite:
        return False
    cache.set(cle, n + 1, duree)
    return True


def ouvert_sans_invitation(evenement):
    """Pointage par code e-mail sans invitation : événements ouverts seulement (pas « sur invitation »)."""
    c = CampagneInvitation.objects.filter(evenement=evenement).first()
    return c is None or c.acces == CampagneInvitation.Acces.PUBLIC


def _invitation_par_email(evenement, email):
    return (Invitation.objects.filter(evenement=evenement).exclude(statut=Invitation.Statut.ANNULEE)
            .filter(externe__email=email).select_related("externe").first()
            or Invitation.objects.filter(evenement=evenement).exclude(statut=Invitation.Statut.ANNULEE)
            .filter(fidele__user__email__iexact=email).select_related("fidele__user").first())


def demander_code(evenement, email, ip):
    """Envoie un code à usage unique si l'adresse peut pointer ; réponse identique dans tous les cas
    (aucune information sur les adresses invitées). Retourne True si un code est parti."""
    email = (email or "").strip().lower()
    if not email or "@" not in email:
        raise PointageRefuse("Adresse e-mail invalide.", "email")
    if not _compter(f"invitations:otp:ip:{_h(ip)[:24]}", OTP_DEMANDES_IP, 3600) or \
            not _compter(f"invitations:otp:email:{_h(email)[:24]}", OTP_DEMANDES_EMAIL, 900):
        raise PointageRefuse("Trop de demandes : réessayez dans quelques minutes.", "limite")
    if _invitation_par_email(evenement, email) is None and not ouvert_sans_invitation(evenement):
        return False
    from .courriel import envoyer_code
    code = f"{secrets.randbelow(1_000_000):06d}"
    cache.set(_cle_otp(evenement, email), {"h": _h(f"{email}:{code}"), "essais": 0}, OTP_DUREE_S)
    envoyer_code(evenement, email, code)
    return True


def verifier_code(evenement, email, code):
    email = (email or "").strip().lower()
    cle = _cle_otp(evenement, email)
    etat = cache.get(cle)
    if not etat:
        raise PointageRefuse("Code expiré : demandez un nouveau code.", "code_expire")
    if etat["essais"] >= OTP_ESSAIS:
        cache.delete(cle)
        raise PointageRefuse("Trop d'essais : demandez un nouveau code.", "code_bloque")
    if not hmac.compare_digest(etat["h"], _h(f"{email}:{str(code).strip()}")):
        etat["essais"] += 1
        cache.set(cle, etat, OTP_DUREE_S)
        raise PointageRefuse("Code incorrect.", "code_faux")
    cache.delete(cle)  # usage unique
    return email


def confirmer_web(evenement, *, jeton=None, email=None, code=None, prenom="", nom="", contenu_qr=None):
    """Page web du QR de l'événement : présence par lien personnel ou par code e-mail."""
    verifier_qr_sur_place(evenement, contenu_qr)
    verifier_fenetre(evenement)
    if jeton:
        try:
            inv = liens.depuis_jeton(jeton)
        except liens.LienInvalide as e:
            raise PointageRefuse(e.message, "lien_invalide")
        if inv.evenement_id != evenement.pk:
            raise PointageRefuse("Ce lien concerne un autre événement.", "autre_evenement")
        if inv.statut == Invitation.Statut.ANNULEE:
            raise PointageRefuse("Invitation annulée.", "annulee")
        nouvelle, quand = marquer_present(evenement, fidele=inv.fidele, externe=inv.externe, invitation=inv,
                                          methode=PresenceExterne.Methode.WEB_INVITATION)
        return {**_destinataire(inv), "deja": not nouvelle, "pointe_le": quand}
    email = verifier_code(evenement, email, code)
    inv = _invitation_par_email(evenement, email)
    if inv is not None:
        nouvelle, quand = marquer_present(evenement, fidele=inv.fidele, externe=inv.externe, invitation=inv,
                                          methode=PresenceExterne.Methode.WEB_OTP)
        return {**_destinataire(inv), "deja": not nouvelle, "pointe_le": quand}
    from fidele.models import Fidele
    membre = Fidele.objects.filter(user__email__iexact=email, user__is_active=True).select_related("user").first()
    if membre is not None:
        nouvelle, quand = marquer_present(evenement, fidele=membre, methode=PresenceExterne.Methode.WEB_OTP)
        return {"type": "membre", "nom": membre.user.get_full_name() or membre.user.username, "organisation": "",
                "deja": not nouvelle, "pointe_le": quand}
    if not ouvert_sans_invitation(evenement):
        raise PointageRefuse("Cet événement est sur invitation.", "sur_invitation")
    x, _ = InviteExterne.objects.get_or_create(email=email, defaults={"prenom": prenom[:80], "nom": nom[:80]})
    if not (x.prenom or x.nom) and (prenom or nom):
        InviteExterne.objects.filter(pk=x.pk).update(prenom=prenom[:80], nom=nom[:80])
        x.prenom, x.nom = prenom[:80], nom[:80]
    nouvelle, quand = marquer_present(evenement, externe=x, methode=PresenceExterne.Methode.WEB_OTP)
    return {"type": "externe", "nom": x.nom_complet, "organisation": x.organisation, "deja": not nouvelle,
            "pointe_le": quand}

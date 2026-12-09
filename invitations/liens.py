"""Liens personnels des invités et pass d'entrée.

Jetons signés (django.core.signing, sel dédié) : aucun secret n'est stocké. Révocation par incrément de
`Invitation.jeton_version` ou désactivation (`lien_actif`) ; expiration 7 jours après la fin de l'événement
(téléchargement du pass, remerciement). Un jeton d'invitation ne permet jamais de pointer une présence seul : il
faut aussi le QR affiché sur place (page web) ou le scan du pass par un agent d'accueil authentifié.
"""
from datetime import timedelta, timezone as dt_timezone

from django.conf import settings
from django.core import signing
from django.utils import timezone

from .models import Invitation

SEL_LIEN = "invitations.lien.v1"
SEL_PASS = "invitations.pass.v1"
VALIDITE_APRES_FIN = timedelta(days=7)


class LienInvalide(Exception):
    def __init__(self, message="Ce lien n'est plus valide."):
        super().__init__(message)
        self.message = message


def base():
    return (getattr(settings, "URL_PUBLIQUE", "") or settings.SITE_URL.rsplit("/api", 1)[0]).rstrip("/")


def jeton(invitation):
    return signing.dumps([invitation.pk, invitation.jeton_version], salt=SEL_LIEN)


def jeton_pass(invitation):
    return signing.dumps(["P", invitation.pk, invitation.jeton_version], salt=SEL_PASS)


def url_invitation(invitation, choix=None):
    return f"{base()}/portail/invitation/{jeton(invitation)}" + (f"?choix={choix}" if choix else "")


def url_pass(invitation):
    """Contenu du QR du pass : la page affichée ne pointe rien (seul un agent d'accueil authentifié le peut)."""
    return f"{base()}/pass/{jeton_pass(invitation)}"


def expire_le(invitation):
    return invitation.evenement.date_fin + VALIDITE_APRES_FIN


def _verifier(invitation, version, maintenant=None):
    if invitation is None or invitation.jeton_version != version or not invitation.lien_actif:
        raise LienInvalide("Ce lien a été révoqué. Demandez un nouveau lien à l'organisateur.")
    if (maintenant or timezone.now()) > expire_le(invitation):
        raise LienInvalide("Ce lien a expiré : l'événement est terminé.")
    return invitation


def _charger(pk):
    return (Invitation.objects.select_related("evenement__eglise", "evenement__type", "campagne", "externe",
                                              "fidele__user")
            .filter(pk=pk).first())


def depuis_jeton(valeur, maintenant=None):
    try:
        pk, version = signing.loads(str(valeur), salt=SEL_LIEN)
    except (signing.BadSignature, ValueError, TypeError):
        raise LienInvalide("Lien invalide.")
    return _verifier(_charger(pk), version, maintenant)


def depuis_pass(contenu, maintenant=None):
    """Invitation d'un pass (contenu du QR : adresse …/pass/<jeton> ou jeton seul)."""
    valeur = str(contenu or "").strip().rstrip("/").rsplit("/pass/", 1)[-1]
    try:
        prefixe, pk, version = signing.loads(valeur, salt=SEL_PASS)
    except (signing.BadSignature, ValueError, TypeError):
        raise LienInvalide("Pass illisible ou falsifié.")
    if prefixe != "P":
        raise LienInvalide("Pass illisible ou falsifié.")
    return _verifier(_charger(pk), version, maintenant)


def revoquer(invitation):
    """Nouveau lien (l'ancien et l'ancien pass cessent de fonctionner)."""
    Invitation.objects.filter(pk=invitation.pk).update(jeton_version=invitation.jeton_version + 1,
                                                       lien_actif=True, updated_at=timezone.now())
    invitation.jeton_version += 1
    return invitation


def itineraire(evenement):
    from urllib.parse import quote
    from event import presence
    zone = presence.zone_de(evenement)
    if zone is not None and zone.position:
        cible = f"{zone.position.y},{zone.position.x}"
    else:
        cible = ", ".join(p for p in (evenement.lieu, evenement.eglise.name if evenement.eglise_id else "") if p)
    return f"https://www.google.com/maps/search/?api=1&query={quote(cible)}"


def calendrier_google(invitation):
    from urllib.parse import urlencode
    ev = invitation.evenement
    fmt = "%Y%m%dT%H%M%SZ"
    debut, fin = ev.date_debut.astimezone(dt_timezone.utc), ev.date_fin.astimezone(dt_timezone.utc)
    return "https://calendar.google.com/calendar/render?" + urlencode({
        "action": "TEMPLATE", "text": ev.titre, "dates": f"{debut.strftime(fmt)}/{fin.strftime(fmt)}",
        "location": ev.lieu, "details": "Invitation Alliance Connect"})


def ics(invitation):
    """Fichier iCalendar (RFC 5545) de l'événement."""
    ev = invitation.evenement
    fmt = "%Y%m%dT%H%M%SZ"

    def echapper(t):
        return str(t or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

    lignes = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ABMCI//Alliance Connect//FR", "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH", "BEGIN:VEVENT", f"UID:evenement-{ev.pk}@alliance-connect",
        f"DTSTAMP:{timezone.now().astimezone(dt_timezone.utc).strftime(fmt)}",
        f"DTSTART:{ev.date_debut.astimezone(dt_timezone.utc).strftime(fmt)}",
        f"DTEND:{ev.date_fin.astimezone(dt_timezone.utc).strftime(fmt)}",
        f"SUMMARY:{echapper(ev.titre)}", f"LOCATION:{echapper(ev.lieu)}",
        f"DESCRIPTION:{echapper((ev.description or '')[:500])}",
        "BEGIN:VALARM", "TRIGGER:-PT3H", "ACTION:DISPLAY", f"DESCRIPTION:{echapper(ev.titre)}", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(lignes) + "\r\n"

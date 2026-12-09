"""Accès public sans compte (invités externes) : lien personnel signé et pointage web par le QR de l'événement.

Règles :
- un GET ne modifie jamais rien (les scanners de liens des messageries ouvrent les adresses des e-mails) : la
  réponse, l'ouverture, la désinscription et la présence sont des POST explicites ;
- limitation de débit par adresse IP (et par adresse e-mail pour les codes) ;
- aucune information sur l'existence d'une invitation n'est révélée par la demande de code.
"""
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.utils import timezone
from dj_rest_auth.jwt_auth import JWTCookieAuthentication
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import liens, pointage, services
from .api import presenter, reponse_ics, reponse_pass
from .models import Invitation


class Publique(APIView):
    authentication_classes = []  # aucun cookie de session : pas de CSRF, le jeton fait foi
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "invitations_publiques"

    def invitation(self, jeton):
        return liens.depuis_jeton(jeton)

    def handle_exception(self, exc):
        if isinstance(exc, liens.LienInvalide):
            return Response({"detail": exc.message, "code": "lien_invalide"}, status=status.HTTP_410_GONE)
        if isinstance(exc, pointage.PointageRefuse):
            return Response({"detail": exc.message, "code": exc.code}, status=status.HTTP_409_CONFLICT)
        return super().handle_exception(exc)


class InvitationPubliqueView(Publique):
    def get(self, request, jeton):
        inv = self.invitation(jeton)
        if inv.fidele_id:  # membre (ou externe rattaché) : même contenu, sans données de contact
            return Response(presenter(inv, publique=True) | {"membre": True})
        return Response(presenter(inv, publique=True))


class VuePubliqueView(Publique):
    """Ouverture réelle de la page (script de la page, jamais un simple GET du lien)."""

    def post(self, request, jeton):
        services.marquer_vue(self.invitation(jeton))
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReponsePubliqueView(Publique):
    def post(self, request, jeton):
        inv = self.invitation(jeton)
        try:
            inv, _ = services.repondre_externe(inv, str(request.data.get("statut") or ""))
        except Invitation.DoesNotExist:
            raise liens.LienInvalide()
        except services.ErreurInvitation as e:
            return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT)
        return Response(presenter(inv, publique=True))


class IcsPubliqueView(Publique):
    def get(self, request, jeton):
        return reponse_ics(self.invitation(jeton))


class PassPubliqueView(Publique):
    def get(self, request, jeton):
        return reponse_pass(self.invitation(jeton))


class DesinscriptionView(Publique):
    """Désinscription en un clic (RFC 8058, POST du client de messagerie) ou depuis la page :
    portee=evenement → plus de rappels pour cette invitation ; sinon plus aucun e-mail."""

    def post(self, request, jeton):
        inv = self.invitation(jeton)
        portee = str((request.data or {}).get("portee") or "tout")
        if portee == "evenement":
            Invitation.objects.filter(pk=inv.pk).update(rappels_actifs=False, updated_at=timezone.now())
        elif inv.externe_id:
            type(inv.externe).objects.filter(pk=inv.externe_id).update(desinscrit_le=timezone.now())
        else:
            Invitation.objects.filter(pk=inv.pk).update(rappels_actifs=False, updated_at=timezone.now())
        return Response({"desinscrit": True, "portee": portee})


# ------------------------------------------------------------------------------------------------ pointage web
def _evenement(code):
    from event.models import Evenement
    return get_object_or_404(Evenement.objects.select_related("eglise", "parent"), code=code)


class PresenceWebView(Publique):
    def get(self, request, code):
        from event import presence

        from .spirituel import date_fr, heure_fr
        ev = _evenement(code)
        ouverture, fermeture = presence.fenetre_scan(ev)
        maintenant = timezone.now()
        zone = presence.zone_de(ev)
        return Response({
            "evenement": {"code": ev.code, "titre": ev.titre, "lieu": ev.lieu, "date": date_fr(ev.date_debut),
                          "heure": heure_fr(ev.date_debut),
                          "assemblee": ev.eglise.name if ev.eglise_id else None,
                          "image": (liens.base() + ev.banner.url) if ev.banner else None},
            "pointage": "a_venir" if maintenant < ouverture else ("ferme" if maintenant > fermeture else "ouvert"),
            "ouverture": ouverture, "fermeture": fermeture,
            "qr_dynamique": bool(zone is not None and zone.actif and zone.qr_dynamique),
            "sans_invitation": pointage.ouvert_sans_invitation(ev),
            "application": _application(),
        })


def _application():
    try:
        from event.affiche import liens_application
        l = liens_application()
        return l.get("android") or l.get("ios") or ""
    except Exception:
        return ""


def _ip(request):
    return (request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get("REMOTE_ADDR") or "").split(",")[0].strip()


class CodePresenceView(Publique):
    throttle_scope = "invitations_codes"

    def post(self, request, code):
        ev = _evenement(code)
        pointage.verifier_fenetre(ev)
        pointage.demander_code(ev, str(request.data.get("email") or ""), _ip(request))
        return Response({"detail": "Si cette adresse peut pointer pour cet événement, un code vient d'être envoyé."})


class ConfirmerMembreView(APIView):
    """Membre connecté au portail (sans l'application) : même contrôle du QR sur place et de la fenêtre."""
    # JWT en premier : un jeton expiré renvoie 401 (l'application renouvelle alors sa session) ; avec la session en
    # premier, DRF répondait 403. Le portail (sans en-tête Authorization) reste authentifié par sa session.
    authentication_classes = [JWTCookieAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "invitations_publiques"

    def post(self, request, code):
        from fidele.models import Fidele

        from .models import PresenceExterne
        ev = _evenement(code)
        fidele = Fidele.objects.filter(user=request.user).first()
        if fidele is None:
            return Response({"detail": "Compte sans fiche de membre.", "code": "sans_fiche"}, status=status.HTTP_409_CONFLICT)
        try:
            pointage.verifier_qr_sur_place(ev, request.data.get("qr"))
            pointage.verifier_fenetre(ev)
        except pointage.PointageRefuse as e:
            return Response({"detail": e.message, "code": e.code}, status=status.HTTP_409_CONFLICT)
        nouvelle, quand = pointage.marquer_present(ev, fidele=fidele, methode=PresenceExterne.Methode.WEB_INVITATION)
        return Response({"type": "membre", "nom": request.user.get_full_name() or request.user.username,
                         "deja": not nouvelle, "pointe_le": quand, "evenement": ev.titre})


class ConfirmerPresenceView(Publique):
    def post(self, request, code):
        ev = _evenement(code)
        d = request.data
        resultat = pointage.confirmer_web(
            ev, jeton=d.get("jeton") or None, email=d.get("email"), code=d.get("code"),
            prenom=str(d.get("prenom") or "")[:80], nom=str(d.get("nom") or "")[:80], contenu_qr=d.get("qr"))
        return Response({**resultat, "evenement": ev.titre})


# ------------------------------------------------------------------------------------------------ adresses courtes
def qr_evenement(request, code):
    """QR de l'événement lu par l'appareil photo (sans l'application) : page de pointage du portail."""
    cible = f"/portail/presence/{code}"
    if request.META.get("QUERY_STRING"):
        cible += "?" + request.META["QUERY_STRING"]
    return HttpResponseRedirect(cible)


def page_pass(request, jeton):
    """Pass ouvert par l'appareil photo : simple présentation, aucun pointage (réservé à l'accueil)."""
    try:
        inv = liens.depuis_pass(jeton)
        from .passe import nom_titulaire
        from .spirituel import date_fr, heure_fr
        contexte = {"valide": True, "titre": inv.evenement.titre, "titulaire": nom_titulaire(inv),
                    "quand": f"{date_fr(inv.evenement.date_debut)} à {heure_fr(inv.evenement.date_debut)}",
                    "lieu": inv.evenement.lieu, "statut": inv.get_statut_display()}
    except liens.LienInvalide as e:
        contexte = {"valide": False, "message": e.message}
    return HttpResponse(render_to_string("invitations/pass.html", contexte), status=200 if contexte["valide"] else 410)

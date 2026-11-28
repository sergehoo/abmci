"""Socle de l'espace membre du portail : session Django + CSRF, portail ouvert (ou aperçu), réponses jamais
mises en cache ni indexées.

Les fonctions sociales (fil, groupes, messagerie) réutilisent telles quelles les vues de l'API mobile : seules
l'authentification (session au lieu du JWT) et les en-têtes changent, sur des routes propres au portail.
Les routes mobiles restent strictement inchangées."""
from django.core import signing
from django.utils.cache import add_never_cache_headers
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rbac.services import flags_for

from .public import apercu_autorise, portail_ouvert

SEL_TICKET_WS = "portail.messagerie.ws"
DUREE_TICKET_WS = 60  # secondes


class EspaceMixin:
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not portail_ouvert() and not apercu_autorise(request.user):
            raise NotFound("Portail non ouvert.")

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        add_never_cache_headers(response)
        response["X-Robots-Tag"] = "noindex, nofollow"
        return response


class EspaceView(EspaceMixin, APIView):
    pass


def pour_le_web(vue):
    """Variante « session » d'une vue de l'API mobile (même logique, mêmes contrôles de flags et de droits)."""
    return type(f"Portail{vue.__name__}", (EspaceMixin, vue), {"__module__": __name__, "__doc__": vue.__doc__})


def espaces(user):
    """Espaces de l'espace membre ouverts à cet utilisateur (mêmes flags que l'application)."""
    flags = flags_for(user)
    fidele = getattr(user, "fidele", None)
    return {
        "fil": bool(flags.get("reseau_social")),
        "prieres": bool(flags.get("prieres")),
        "messagerie": bool(flags.get("messagerie")),
        "dons": True,  # déjà en production dans l'application
        "entraide": bool(fidele and fidele.eglise_id),  # signalement rattaché à l'assemblée
        "rendez_vous": bool(flags.get("rendez_vous") and fidele and fidele.eglise_id),
        "parcours": bool(flags.get("parcours")),
        "journal": bool(flags.get("journal")),
        "salons_priere": bool(flags.get("salons_priere")),
        "solidarite": bool(flags.get("solidarite") and fidele and fidele.eglise_id),
        "benevolat": bool(flags.get("benevolat")),
        "emploi": bool(flags.get("emploi")),
        "business": bool(flags.get("business")),
        "billets": bool(flags.get("billetterie")),
        "academy": bool(flags.get("academy")),
        "quiz": bool(flags.get("quiz")),
        "kids": bool(flags.get("kids")),
        "mentorat": bool(flags.get("mentorat")),
        "assistant": bool(flags.get("ia")),
    }


class TicketMessagerieView(EspaceView):
    """Ticket signé, valable 60 s, pour authentifier le WebSocket de messagerie depuis le navigateur
    (le cookie de session n'est pas utilisé par le WebSocket : pas de détournement inter-sites possible)."""

    def get(self, request):
        if not flags_for(request.user).get("messagerie"):
            raise NotFound("Messagerie non ouverte.")
        return Response({"ticket": signing.dumps({"u": request.user.pk}, salt=SEL_TICKET_WS),
                         "validite": DUREE_TICKET_WS})


class TicketSalonsView(EspaceView):
    """Même ticket (60 s) pour la Live Bible des salons de prière (WebSocket authentifié sans cookie)."""

    def get(self, request):
        if not flags_for(request.user).get("salons_priere"):
            raise NotFound("Salons de prière non ouverts.")
        return Response({"ticket": signing.dumps({"u": request.user.pk}, salt=SEL_TICKET_WS),
                         "validite": DUREE_TICKET_WS})


def utilisateur_du_ticket(ticket):
    try:
        return int(signing.loads(ticket, salt=SEL_TICKET_WS, max_age=DUREE_TICKET_WS)["u"])
    except (signing.BadSignature, KeyError, TypeError, ValueError):
        return None

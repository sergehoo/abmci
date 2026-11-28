"""
ASGI config for abmci project.

It exposes the ASGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.0/howto/deployment/asgi/
"""

import os

import django
from channels.auth import AuthMiddlewareStack
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.security.websocket import OriginValidator
from django.conf import settings
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "abmci.settings")
django.setup()

django_asgi = get_asgi_application()

from messagerie.routing import websocket_urlpatterns as messagerie_ws  # noqa: E402 (après django.setup)
from spiritualite.routing import websocket_urlpatterns as salons_ws  # noqa: E402

# URLconf chargée dès le démarrage du processus : sans cela, les premières requêtes simultanées (vues synchrones
# dans plusieurs threads) importaient les vues en parallèle et tombaient sur des modules partiellement initialisés
# (ImportError « circular import » observé avec plusieurs workers).
from django.urls import get_resolver  # noqa: E402

get_resolver().url_patterns
import spiritualite.salons  # noqa: E402,F401  (utilisé par la Live Bible hors du thread principal)


class OrigineNavigateurValidator(OriginValidator):
    """Refuse les connexions ouvertes par une page d'un autre site (détournement de WebSocket inter-sites).
    Les clients sans en-tête Origin (application mobile) restent acceptés : ils s'authentifient par jeton
    dans le premier message, aucun cookie de navigateur n'est en jeu."""

    def valid_origin(self, parsed_origin):
        return parsed_origin is None or super().valid_origin(parsed_origin)


def _hotes_autorises():
    hotes = list(settings.ALLOWED_HOSTS)
    if settings.DEBUG and not hotes:
        hotes = ["localhost", "127.0.0.1", "[::1]"]
    return hotes


# Seules la messagerie et la Live Bible des salons (authentifiées par jeton / ticket / lien de projection) sont exposées. La route générique de django-notifications
# (« /<room_name> ») n'est plus montée : elle acceptait toute connexion anonyme et laissait rejoindre et alimenter
# n'importe quel groupe de canaux (dont messagerie_<id>), sans qu'aucun client ne l'utilise.
application = ProtocolTypeRouter({
    "http": django_asgi,
    "websocket": OrigineNavigateurValidator(
        AuthMiddlewareStack(URLRouter(messagerie_ws + salons_ws)),
        _hotes_autorises(),
    ),
})

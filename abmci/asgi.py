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
from django.core.asgi import get_asgi_application
from notifications.routing import websocket_urlpatterns

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "abmci.settings")
django.setup()

django_asgi = get_asgi_application()

from messagerie.routing import websocket_urlpatterns as messagerie_ws  # noqa: E402 (après django.setup)

application = ProtocolTypeRouter({
    "http": django_asgi,
    # Messagerie en premier : la route générique de django-notifications capte un segment quelconque
    "websocket": AuthMiddlewareStack(
        URLRouter(messagerie_ws + websocket_urlpatterns)
    ),
})

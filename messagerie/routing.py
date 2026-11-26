from django.urls import re_path

from .consumers import MessagerieConsumer

websocket_urlpatterns = [re_path(r"^ws/messagerie/$", MessagerieConsumer.as_asgi())]

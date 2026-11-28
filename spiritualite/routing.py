from django.urls import re_path

from .live_bible import LiveBibleConsumer

websocket_urlpatterns = [re_path(r"^ws/salons/(?P<pk>\d+)/bible/$", LiveBibleConsumer.as_asgi())]

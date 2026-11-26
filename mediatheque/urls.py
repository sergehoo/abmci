"""API publique de la médiathèque, montée sous /api/v2/ (application et portail)."""
from django.urls import path

from . import api

app_name = "mediatheque"

urlpatterns = [
    path("mediatheque/", api.ListeView.as_view(), name="liste"),
    path("mediatheque/series/", api.SeriesView.as_view(), name="series"),
    path("mediatheque/<slug:slug>/", api.DetailView.as_view(), name="detail"),
]

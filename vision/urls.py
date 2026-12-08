"""API membre de la Vision spirituelle, montée sous /api/v2/ (application, JWT)."""
from django.urls import path

from . import api

app_name = "vision"

urlpatterns = [
    path("vision/accueil/", api.AccueilView.as_view(), name="accueil"),
    path("vision/themes/", api.ThemesView.as_view(), name="themes"),
    path("vision/themes/<int:pk>/", api.ThemeView.as_view(), name="theme"),
    path("vision/parole/", api.ParoleView.as_view(), name="parole"),
    path("vision/parole/historique/", api.HistoriqueView.as_view(), name="historique"),
    path("vision/preferences/", api.PreferencesView.as_view(), name="preferences"),
]

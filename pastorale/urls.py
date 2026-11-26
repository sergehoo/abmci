"""API membre du rendez-vous pastoral, montée sous /api/v2/ (application, JWT)."""
from django.urls import path

from . import api

app_name = "pastorale"

urlpatterns = [
    path("rendez-vous/creneaux/", api.CreneauxView.as_view(), name="creneaux"),
    path("rendez-vous/", api.MesRendezVousView.as_view(), name="mes-rendez-vous"),
    path("rendez-vous/<int:pk>/annuler/", api.AnnulerView.as_view(), name="annuler"),
]

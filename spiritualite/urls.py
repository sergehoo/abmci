"""API membre de la vie spirituelle, montée sous /api/v2/ (application, JWT)."""
from django.urls import path

from . import api

app_name = "spiritualite"

urlpatterns = [
    path("parcours/", api.MonParcoursView.as_view(), name="mon-parcours"),
    path("parcours/plans/", api.PlansView.as_view(), name="plans"),
    path("parcours/plans/<slug:slug>/", api.PlanView.as_view(), name="plan"),
    path("parcours/plans/<slug:slug>/inscription/", api.InscriptionPlanView.as_view(), name="inscription"),
    path("parcours/plans/<slug:slug>/jours/<int:numero>/lu/", api.JourLuView.as_view(), name="jour-lu"),
    path("journal/", api.JournalView.as_view(), name="journal"),
    path("journal/export/", api.ExportJournalView.as_view(), name="journal-export"),
    path("journal/<int:pk>/", api.NoteView.as_view(), name="note"),
    path("salons-priere/", api.SalonsView.as_view(), name="salons"),
    path("salons-priere/<int:pk>/inscription/", api.InscriptionSalonView.as_view(), name="salon-inscription"),
]

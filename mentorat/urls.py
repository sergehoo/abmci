from django.urls import path

from . import api

app_name = "mentorat"
urlpatterns = [
    path("mentorat/", api.MonMentoratView.as_view(), name="moi"),
    path("mentorat/mentors/", api.MentorsView.as_view(), name="mentors"),
    path("mentorat/demandes/", api.DemandesView.as_view(), name="demandes"),
    path("mentorat/demandes/<int:pk>/", api.DemandeView.as_view(), name="demande"),
    path("mentorat/candidature/", api.CandidatureView.as_view(), name="candidature"),
    path("mentorat/accompagnements/<int:pk>/", api.AccompagnementView.as_view(), name="accompagnement"),
    path("mentorat/accompagnements/<int:pk>/objectifs/", api.ObjectifsView.as_view(), name="objectifs"),
    path("mentorat/accompagnements/<int:pk>/objectifs/<int:objectif>/", api.ObjectifView.as_view(), name="objectif"),
    path("mentorat/accompagnements/<int:pk>/notes/", api.NotesView.as_view(), name="notes"),
    path("mentorat/accompagnements/<int:pk>/rencontres/", api.RencontresView.as_view(), name="rencontres"),
]

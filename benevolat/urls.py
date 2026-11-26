from django.urls import path

from . import api

app_name = "benevolat"
urlpatterns = [
    path("benevolat/missions/", api.MissionsView.as_view(), name="missions"),
    path("benevolat/missions/<int:pk>/engagement/", api.EngagementView.as_view(), name="engagement"),
    path("benevolat/engagements/", api.MesEngagementsView.as_view(), name="engagements"),
    path("benevolat/profil/", api.ProfilView.as_view(), name="profil"),
]

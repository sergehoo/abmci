from django.urls import path

from . import api

app_name = "solidarite"
urlpatterns = [path("solidarite/demandes/", api.MesDemandesView.as_view(), name="demandes")]

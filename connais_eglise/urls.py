from django.urls import path

from . import api

app_name = "connais_eglise"

urlpatterns = [
    path("eglise/", api.ContenuView.as_view(), name="contenu"),
    path("eglise/rubriques/<slug:code>/", api.RubriqueView.as_view(), name="rubrique"),
    path("eglise/recherche/", api.RechercheView.as_view(), name="recherche"),
]

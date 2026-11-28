from django.urls import path

from . import api

app_name = "bible"

urlpatterns = [
    path("bible/versions/", api.VersionsView.as_view(), name="versions"),
    path("bible/comparer/", api.ComparerView.as_view(), name="comparer"),
    path("bible/recherche/", api.RechercheView.as_view(), name="recherche"),
    path("bible/references/", api.ReferencesView.as_view(), name="references"),
    path("bible/moi/", api.MoiView.as_view(), name="moi"),
    path("bible/moi/synchroniser/", api.SynchroniserView.as_view(), name="synchroniser"),
    path("bible/<str:edition>/livres/", api.LivresView.as_view(), name="livres"),
    path("bible/<str:edition>/telecharger/", api.TelechargerView.as_view(), name="telecharger"),
    path("bible/<str:edition>/<str:livre>/<int:chapitre>/", api.ChapitreView.as_view(), name="chapitre"),
]

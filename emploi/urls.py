from django.urls import path

from . import api

app_name = "emploi"
urlpatterns = [
    path("emploi/offres/", api.OffresView.as_view(), name="offres"),
    path("emploi/offres/<int:pk>/", api.OffreView.as_view(), name="offre"),
    path("emploi/offres/<int:pk>/favori/", api.FavoriOffreView.as_view(), name="favori"),
    path("emploi/offres/<int:pk>/candidature/", api.PostulerView.as_view(), name="postuler"),
    path("emploi/favoris/", api.FavorisView.as_view(), name="favoris"),
    path("emploi/profil/", api.ProfilCandidatView.as_view(), name="profil"),
    path("emploi/profil/cv/", api.CvView.as_view(), name="cv"),
    path("emploi/candidatures/", api.MesCandidaturesView.as_view(), name="candidatures"),
    path("emploi/candidatures/<int:pk>/", api.CandidatureView.as_view(), name="candidature"),
    path("emploi/candidatures/<int:pk>/cv/", api.CvCandidatureView.as_view(), name="candidature-cv"),
    path("emploi/recruteur/", api.ProfilRecruteurView.as_view(), name="recruteur"),
    path("emploi/mes-offres/", api.MesOffresView.as_view(), name="mes-offres"),
    path("emploi/mes-offres/<int:pk>/", api.MonOffreView.as_view(), name="mon-offre"),
    path("emploi/mes-offres/<int:pk>/candidatures/", api.CandidaturesRecuesView.as_view(), name="candidatures-recues"),
    path("emploi/alertes/", api.AlertesView.as_view(), name="alertes"),
    path("emploi/alertes/<int:pk>/", api.AlerteView.as_view(), name="alerte"),
]

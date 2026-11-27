from django.urls import path

from . import api

app_name = "business"
urlpatterns = [
    path("business/categories/", api.CategoriesView.as_view(), name="categories"),
    path("business/entreprises/", api.EntreprisesView.as_view(), name="entreprises"),
    path("business/entreprises/<slug:slug>/", api.EntrepriseView.as_view(), name="entreprise"),
    path("business/entreprises/<slug:slug>/favori/", api.FavoriView.as_view(), name="favori"),
    path("business/entreprises/<slug:slug>/contact/", api.MiseEnRelationView.as_view(), name="contact"),
    path("business/favoris/", api.FavorisView.as_view(), name="favoris"),
    path("business/demandes/", api.MesDemandesView.as_view(), name="demandes"),
    path("business/mes-fiches/", api.MesFichesView.as_view(), name="mes-fiches"),
    path("business/mes-fiches/<int:pk>/", api.MaFicheView.as_view(), name="ma-fiche"),
    path("business/mes-fiches/<int:pk>/photos/", api.PhotosView.as_view(), name="photos"),
    path("business/mes-fiches/<int:pk>/photos/<int:photo>/", api.PhotoView.as_view(), name="photo"),
    path("business/mes-fiches/<int:pk>/prestations/", api.PrestationsView.as_view(), name="prestations"),
    path("business/mes-fiches/<int:pk>/prestations/<int:prestation>/", api.PrestationView.as_view(), name="prestation"),
    path("business/mes-fiches/<int:pk>/demandes/", api.DemandesRecuesView.as_view(), name="demandes-recues"),
]

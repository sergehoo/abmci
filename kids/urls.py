from django.urls import path

from . import api

app_name = "kids"
urlpatterns = [
    path("kids/", api.ParentView.as_view(), name="parent"),
    path("kids/code/", api.CodeParentView.as_view(), name="code"),
    path("kids/enfants/", api.EnfantsView.as_view(), name="enfants"),
    path("kids/enfants/<int:pk>/", api.EnfantView.as_view(), name="enfant"),
    path("kids/enfants/<int:pk>/contenus/", api.ContenusEnfantView.as_view(), name="contenus"),
    path("kids/enfants/<int:pk>/contenus/<int:contenu>/", api.ContenuEnfantView.as_view(), name="contenu"),
    path("kids/enfants/<int:pk>/activites/", api.ActiviteView.as_view(), name="activite"),
    path("kids/enfants/<int:pk>/journal/", api.JournalView.as_view(), name="journal"),
]

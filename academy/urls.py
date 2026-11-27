from django.urls import path

from . import api, gestion

app_name = "academy"
urlpatterns = [
    path("academy/cours/", api.CoursListeView.as_view(), name="cours-liste"),
    path("academy/cours/<slug:slug>/", api.CoursView.as_view(), name="cours"),
    path("academy/cours/<slug:slug>/inscription/", api.InscriptionView.as_view(), name="inscription"),
    path("academy/ressources/<int:pk>/", api.RessourceView.as_view(), name="ressource"),
    path("academy/evaluations/<int:pk>/", api.EvaluationView.as_view(), name="evaluation"),
    path("academy/mes-cours/", api.MesCoursView.as_view(), name="mes-cours"),
    path("academy/certificats/<str:code>/pdf/", api.CertificatPdfView.as_view(), name="certificat-pdf"),
    # Espace formateur (et console)
    path("academy/gestion/", gestion.MesCoursFormateurView.as_view(), name="gestion"),
    path("academy/gestion/cours/<int:pk>/", gestion.CoursGestionView.as_view(), name="gestion-cours"),
    path("academy/gestion/cours/<int:pk>/chapitres/", gestion.ChapitresView.as_view(), name="gestion-chapitres"),
    path("academy/gestion/cours/<int:pk>/evaluations/", gestion.EvaluationsView.as_view(), name="gestion-evaluations"),
    path("academy/gestion/cours/<int:pk>/apprenants/", gestion.ApprenantsView.as_view(), name="gestion-apprenants"),
    path("academy/gestion/chapitres/<int:pk>/", gestion.ChapitreView.as_view(), name="gestion-chapitre"),
    path("academy/gestion/chapitres/<int:pk>/ressources/", gestion.RessourcesView.as_view(), name="gestion-ressources"),
    path("academy/gestion/ressources/<int:pk>/", gestion.RessourceGestionView.as_view(), name="gestion-ressource"),
    path("academy/gestion/evaluations/<int:pk>/", gestion.EvaluationGestionView.as_view(), name="gestion-evaluation"),
    path("academy/gestion/questions/<int:pk>/", gestion.QuestionGestionView.as_view(), name="gestion-question"),
]

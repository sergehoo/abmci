"""API v2 (versionnée, cahier PROD-07) : administration React et paramétrage distant."""
from django.urls import path

from . import evenements, fideles, formations, mobile, organisation, parametres, pastorale, rapports, views

app_name = "console"

urlpatterns = [
    path("console/auth/csrf/", views.CsrfView.as_view(), name="csrf"),
    path("console/auth/login/", views.LoginView.as_view(), name="login"),
    path("console/auth/logout/", views.LogoutView.as_view(), name="logout"),
    path("console/session/", views.SessionView.as_view(), name="session"),
    path("console/dashboard/", views.DashboardView.as_view(), name="dashboard"),
    path("console/referentiels/", fideles.ReferentielsView.as_view(), name="referentiels"),
    # Fidèles
    path("console/fideles/", fideles.FideleListeView.as_view(), name="fideles"),
    path("console/fideles/export/", fideles.FideleExportView.as_view(), name="fideles-export"),
    path("console/fideles/<int:pk>/", fideles.FideleDetailView.as_view(), name="fidele"),
    path("console/fideles/<int:pk>/restaurer/", fideles.FideleRestaurerView.as_view(), name="fidele-restaurer"),
    path("console/fideles/<int:pk>/transfert/", fideles.FideleTransfertView.as_view(), name="fidele-transfert"),
    path("console/fideles/<int:pk>/historique/", fideles.FideleHistoriqueView.as_view(), name="fidele-historique"),
    # Organisation
    path("console/assemblees/", organisation.AssembleeListeView.as_view(), name="assemblees"),
    path("console/assemblees/<int:pk>/", organisation.AssembleeDetailView.as_view(), name="assemblee"),
    # Paramètres
    path("console/parametres/catalogue/", parametres.CatalogueView.as_view(), name="catalogue"),
    path("console/parametres/roles/", parametres.RoleListeView.as_view(), name="roles"),
    path("console/parametres/roles/<int:pk>/", parametres.RoleDetailView.as_view(), name="role"),
    path("console/parametres/attributions/", parametres.AttributionListeView.as_view(), name="attributions"),
    path("console/parametres/attributions/<int:pk>/", parametres.AttributionDetailView.as_view(), name="attribution"),
    path("console/parametres/utilisateurs/", parametres.UtilisateurRechercheView.as_view(), name="utilisateurs"),
    path("console/parametres/flags/", parametres.FlagListeView.as_view(), name="flags-admin"),
    path("console/parametres/flags/<int:pk>/", parametres.FlagDetailView.as_view(), name="flag"),
    path("console/parametres/journal/", parametres.JournalView.as_view(), name="journal"),
    # Événements
    path("console/evenements/", evenements.EvenementListeView.as_view(), name="evenements"),
    path("console/evenements/types/", evenements.TypesEvenementView.as_view(), name="evenement-types"),
    path("console/evenements/<int:pk>/", evenements.EvenementDetailView.as_view(), name="evenement"),
    path("console/evenements/<int:pk>/participants/", evenements.ParticipantsView.as_view(), name="participants"),
    path("console/evenements/<int:pk>/participants/<int:participation>/", evenements.ParticipantDetailView.as_view(),
         name="participant"),
    # Formation
    path("console/formations/", formations.FormationListeView.as_view(), name="formations"),
    path("console/formations/<int:pk>/", formations.FormationDetailView.as_view(), name="formation"),
    path("console/formations/<int:pk>/sessions/", formations.SessionCreationView.as_view(), name="sessions"),
    path("console/sessions/<int:pk>/", formations.SessionDetailView.as_view(), name="session"),
    path("console/sessions/<int:pk>/inscriptions/", formations.InscriptionCreationView.as_view(),
         name="session-inscriptions"),
    path("console/sessions/<int:pk>/modules/<int:module>/presences/", formations.PresencesView.as_view(),
         name="presences"),
    path("console/inscriptions/<int:pk>/", formations.InscriptionDetailView.as_view(), name="inscription"),
    # Pastorale
    path("console/prieres/", pastorale.PrieresListeView.as_view(), name="prieres"),
    path("console/prieres/<int:pk>/", pastorale.PriereDetailView.as_view(), name="priere"),
    path("console/prieres/<int:pk>/commentaires/<int:commentaire>/", pastorale.CommentaireModerationView.as_view(),
         name="commentaire"),
    path("console/eden/fiancailles/", pastorale.FiancaillesListeView.as_view(), name="fiancailles"),
    path("console/eden/fiancailles/<int:pk>/", pastorale.FiancaillesDetailView.as_view(), name="fiancailles-detail"),
    path("console/eden/mariages/", pastorale.MariagesListeView.as_view(), name="mariages"),
    # Rapports
    path("console/rapports/assemblees/", rapports.RapportAssembleesView.as_view(), name="rapport-assemblees"),
    path("console/parametres/mobile/", mobile.ParametresMobileView.as_view(), name="parametres-mobile"),
    # Application mobile
    path("flags/", views.FlagsView.as_view(), name="flags"),
    path("app/config/", mobile.AppConfigView.as_view(), name="app-config"),
]

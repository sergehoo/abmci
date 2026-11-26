"""API v2 (versionnée, cahier PROD-07) : administration React et paramétrage distant."""
from django.urls import path

from . import fideles, organisation, parametres, views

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
    path("flags/", views.FlagsView.as_view(), name="flags"),
]

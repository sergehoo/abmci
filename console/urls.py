"""API v2 (versionnée, cahier PROD-07) : administration React et paramétrage distant."""
from django.urls import path

from . import views

app_name = "console"

urlpatterns = [
    path("console/auth/csrf/", views.CsrfView.as_view(), name="csrf"),
    path("console/auth/login/", views.LoginView.as_view(), name="login"),
    path("console/auth/logout/", views.LogoutView.as_view(), name="logout"),
    path("console/session/", views.SessionView.as_view(), name="session"),
    path("console/dashboard/", views.DashboardView.as_view(), name="dashboard"),
    path("flags/", views.FlagsView.as_view(), name="flags"),
]

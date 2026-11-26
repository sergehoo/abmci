"""Routes v2 des événements (membre), montées sous /api/v2/."""
from django.urls import path

from . import api_v2

app_name = "evenements"

urlpatterns = [
    path("evenements/<str:code>/programme/", api_v2.ProgrammeView.as_view(), name="programme"),
    path("evenements/<str:code>/attestation/", api_v2.AttestationView.as_view(), name="attestation"),
    path("attestations/", api_v2.MesAttestationsView.as_view(), name="attestations"),
]

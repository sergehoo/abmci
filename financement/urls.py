from django.urls import path

from . import api

app_name = "financement"
urlpatterns = [
    path("campagnes/", api.CampagnesView.as_view(), name="campagnes"),
    path("campagnes/<slug:slug>/", api.CampagneView.as_view(), name="campagne"),
    path("campagnes/<slug:slug>/don/", api.DonCampagneView.as_view(), name="don"),
]

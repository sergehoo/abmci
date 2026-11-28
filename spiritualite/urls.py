"""API membre de la vie spirituelle, montée sous /api/v2/ (application, JWT)."""
from django.urls import path

from . import api, salons

app_name = "spiritualite"

urlpatterns = [
    path("parcours/", api.MonParcoursView.as_view(), name="mon-parcours"),
    path("parcours/plans/", api.PlansView.as_view(), name="plans"),
    path("parcours/plans/<slug:slug>/", api.PlanView.as_view(), name="plan"),
    path("parcours/plans/<slug:slug>/inscription/", api.InscriptionPlanView.as_view(), name="inscription"),
    path("parcours/plans/<slug:slug>/jours/<int:numero>/lu/", api.JourLuView.as_view(), name="jour-lu"),
    path("parcours/plans/<slug:slug>/jours/<int:numero>/note/", api.NoteJourView.as_view(), name="jour-note"),
    path("parcours/plans/<slug:slug>/rattraper/", api.RattraperView.as_view(), name="rattraper"),
    path("parcours/aujourdhui/", api.AujourdhuiView.as_view(), name="aujourdhui"),
    path("parcours/groupes/", api.GroupesView.as_view(), name="groupes"),
    path("parcours/groupes/rejoindre/", api.RejoindreView.as_view(), name="groupe-rejoindre"),
    path("parcours/groupes/<int:pk>/", api.GroupeView.as_view(), name="groupe"),
    path("parcours/groupes/<int:pk>/inviter/", api.InviterView.as_view(), name="groupe-inviter"),
    path("parcours/groupes/<int:pk>/reponse/", api.ReponseInvitationView.as_view(), name="groupe-reponse"),
    path("parcours/groupes/<int:pk>/messages/", api.MessagesGroupeView.as_view(), name="groupe-messages"),
    path("parcours/groupes/<int:pk>/messages/<int:message>/", api.MessageGroupeView.as_view(), name="groupe-message"),
    path("journal/", api.JournalView.as_view(), name="journal"),
    path("journal/export/", api.ExportJournalView.as_view(), name="journal-export"),
    path("journal/<int:pk>/", api.NoteView.as_view(), name="note"),
    path("salons-priere/", api.SalonsView.as_view(), name="salons"),
    path("salons-priere/<int:pk>/inscription/", api.InscriptionSalonView.as_view(), name="salon-inscription"),
    path("salons-priere/<int:pk>/", salons.SalonView.as_view(), name="salon"),
    path("salons-priere/<int:pk>/inviter/", salons.InviterSalonView.as_view(), name="salon-inviter"),
    path("salons-priere/<int:pk>/reponse/", salons.ReponseSalonView.as_view(), name="salon-reponse"),
    path("salons-priere/<int:pk>/jeton/", salons.JetonView.as_view(), name="salon-jeton"),
    path("salons-priere/<int:pk>/moderation/", salons.ModerationView.as_view(), name="salon-moderation"),
    path("salons-priere/<int:pk>/projection/", salons.ProjectionView.as_view(), name="salon-projection"),
    path("livekit/webhook/", salons.WebhookLiveKitView.as_view(), name="livekit-webhook"),
]

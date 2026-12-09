from django.urls import path

from . import api, console, publique

urlpatterns = [
    # Membres (application, portail)
    path("invitations/", api.MesInvitationsView.as_view(), name="invitations"),
    path("invitations/compteur/", api.CompteurView.as_view(), name="invitations-compteur"),
    path("invitations/preferences/", api.PreferencesView.as_view(), name="invitations-preferences"),
    path("invitations/<int:pk>/", api.InvitationView.as_view(), name="invitation"),
    path("invitations/<int:pk>/reponse/", api.ReponseView.as_view(), name="invitation-reponse"),
    path("invitations/<int:pk>/calendrier.ics", api.IcsView.as_view(), name="invitation-ics"),
    path("invitations/<int:pk>/pass.pdf", api.PassView.as_view(), name="invitation-pass"),
    # Invités externes (lien personnel, sans compte)
    path("invitations/publique/<str:jeton>/", publique.InvitationPubliqueView.as_view(), name="invitation-publique"),
    path("invitations/publique/<str:jeton>/vue/", publique.VuePubliqueView.as_view(), name="invitation-publique-vue"),
    path("invitations/publique/<str:jeton>/reponse/", publique.ReponsePubliqueView.as_view(),
         name="invitation-publique-reponse"),
    path("invitations/publique/<str:jeton>/calendrier.ics", publique.IcsPubliqueView.as_view(),
         name="invitation-publique-ics"),
    path("invitations/publique/<str:jeton>/pass.pdf", publique.PassPubliqueView.as_view(),
         name="invitation-publique-pass"),
    path("invitations/publique/<str:jeton>/desinscription/", publique.DesinscriptionView.as_view(),
         name="invitation-publique-desinscription"),
    # Pointage web (QR de l'événement lu par l'appareil photo)
    path("presence-web/<str:code>/", publique.PresenceWebView.as_view(), name="presence-web"),
    path("presence-web/<str:code>/code/", publique.CodePresenceView.as_view(), name="presence-web-code"),
    path("presence-web/<str:code>/confirmer/", publique.ConfirmerPresenceView.as_view(), name="presence-web-confirmer"),
    path("presence-web/<str:code>/membre/", publique.ConfirmerMembreView.as_view(), name="presence-web-membre"),
    # Console
    path("console/invitations/parametres/", console.ParametresView.as_view(), name="invitations-parametres"),
    path("console/invitations/modeles/", console.ModelesView.as_view(), name="invitations-modeles"),
    path("console/invitations/modeles/<int:pk>/", console.ModeleView.as_view(), name="invitations-modele"),
    path("console/invitations/destinataires/", console.DestinatairesView.as_view(), name="invitations-destinataires"),
    path("console/evenements/<int:pk>/invitations/", console.CampagneView.as_view(), name="evenement-invitations"),
    path("console/evenements/<int:pk>/invitations/apercu/", console.ApercuView.as_view(), name="invitations-apercu"),
    path("console/evenements/<int:pk>/invitations/valider/", console.ValiderView.as_view(), name="invitations-valider"),
    path("console/evenements/<int:pk>/invitations/annuler/", console.AnnulerView.as_view(), name="invitations-annuler"),
    path("console/evenements/<int:pk>/invitations/liste/", console.ListeView.as_view(), name="invitations-liste"),
    path("console/evenements/<int:pk>/invitations/statistiques/", console.StatistiquesView.as_view(),
         name="invitations-statistiques"),
    path("console/evenements/<int:pk>/invitations/relancer/", console.RelancerView.as_view(), name="invitations-relancer"),
    path("console/evenements/<int:pk>/invitations/historique/", console.HistoriqueView.as_view(),
         name="invitations-historique"),
    path("console/evenements/<int:pk>/invitations/versets/", console.VersetsView.as_view(), name="invitations-versets"),
    path("console/evenements/<int:pk>/invitations/exhortation/", console.ExhortationView.as_view(),
         name="invitations-exhortation"),
    path("console/evenements/<int:pk>/invitations/externes/", console.ExterneView.as_view(), name="invitations-externe"),
    path("console/evenements/<int:pk>/invitations/import/", console.ImportView.as_view(), name="invitations-import"),
    path("console/evenements/<int:pk>/invitations/<int:invitation>/", console.InvitationActionView.as_view(),
         name="invitations-action"),
    path("console/evenements/<int:pk>/pointage/", console.PointageView.as_view(), name="evenement-pointage"),
]

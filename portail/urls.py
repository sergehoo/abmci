"""API du portail communautaire, montée sous /api/v2/ (publique : public/… ; espace membre : portail/…)."""
from django.urls import path

from communaute import api as social
from communaute import partage_api
from console.views import CsrfView
from messagerie import api as messagerie
from pastorale import api as rendez_vous
from spiritualite import api as spirituel
from spiritualite import salons
from event import api_v2 as evenements_v2
from vision.api import ThemePublicView
from solidarite import api as solidarite_api
from benevolat import api as benevolat_api

from api.views import RecuDonView

from . import dons, espace, prieres, public, solidarite
from .membre import TicketMessagerieView, TicketSalonsView, pour_le_web as web

app_name = "portail"

urlpatterns = [
    path("public/accueil/", public.AccueilView.as_view(), name="accueil"),
    path("public/assemblees/", public.AssembleesView.as_view(), name="assemblees"),
    path("public/assemblees/<int:pk>/", public.AssembleeView.as_view(), name="assemblee"),
    path("public/evenements/", public.EvenementsView.as_view(), name="evenements"),
    path("public/evenements/<str:code>/", public.EvenementView.as_view(), name="evenement"),
    path("public/evenements/<str:code>/agenda.ics", public.EvenementIcsView.as_view(), name="evenement-ics"),
    path("public/formations/", public.FormationsView.as_view(), name="formations"),
    path("public/formations/<slug:slug>/", public.FormationView.as_view(), name="formation"),
    path("public/pages/", public.PagesView.as_view(), name="pages"),
    path("public/pages/<slug:slug>/", public.PageView.as_view(), name="page"),
    path("public/verset-du-jour/", public.VersetDuJourView.as_view(), name="verset"),
    path("public/bible/versions/", public.BibleVersionsView.as_view(), name="bible-versions"),
    path("public/bible/<str:version>/livres/", public.BibleLivresView.as_view(), name="bible-livres"),
    path("public/bible/<str:version>/<str:livre>/<int:chapitre>/", public.BibleChapitreView.as_view(),
         name="bible-chapitre"),
    path("public/invitations/<str:jeton>/", public.InvitationPubliqueView.as_view(), name="invitation-publique"),
    path("public/predications/", public.PredicationsView.as_view(), name="predications"),
    # Espace membre
    path("portail/auth/csrf/", CsrfView.as_view(), name="csrf"),
    path("portail/auth/connexion/", espace.ConnexionView.as_view(), name="connexion"),
    path("portail/auth/inscription/", espace.InscriptionView.as_view(), name="inscription"),
    path("portail/auth/mot-de-passe-oublie/", espace.MotDePasseOublieView.as_view(), name="mot-de-passe-oublie"),
    path("portail/auth/deconnexion/", espace.DeconnexionView.as_view(), name="deconnexion"),
    path("portail/session/", espace.SessionMembreView.as_view(), name="session"),
    path("portail/carte/", espace.CarteView.as_view(), name="carte"),
    path("portail/invitations/", espace.InvitationsView.as_view(), name="invitations"),
    path("portail/invitations/<str:jeton>/", espace.InvitationDetailView.as_view(), name="invitation"),
    # Espace membre — vague 2 : mur de prières, dons, entraide
    path("portail/prieres/", prieres.ListePrieresView.as_view(), name="prieres"),
    path("portail/prieres/<int:pk>/", prieres.PriereView.as_view(), name="priere"),
    path("portail/prieres/<int:pk>/amen/", prieres.AmenView.as_view(), name="priere-amen"),
    path("portail/prieres/<int:pk>/commentaires/", prieres.CommentairesPriereView.as_view(), name="priere-commentaires"),
    path("portail/prieres/<int:pk>/exaucee/", prieres.ExauceeView.as_view(), name="priere-exaucee"),
    path("portail/dons/", dons.DonsView.as_view(), name="dons"),
    path("portail/dons/<str:reference>/verifier/", dons.VerifierDonView.as_view(), name="don-verifier"),
    path("portail/dons/<str:reference>/recu/", web(RecuDonView).as_view(), name="don-recu"),
    path("portail/entraide/", solidarite.EntraideView.as_view(), name="entraide"),
    # Réseau social et messagerie : vues de l'API mobile en version « session » (mêmes règles, mêmes flags)
    path("portail/communaute/fil/", web(social.FilView).as_view(), name="fil"),
    path("portail/partage/", web(partage_api.PartagerView).as_view(), name="partage-universel"),
    path("portail/partage/carte/", web(partage_api.CarteView).as_view(), name="partage-carte"),
    path("portail/partage/destinations/", web(partage_api.DestinationsView).as_view(), name="partage-destinations"),
    path("portail/communaute/fil/nouveautes/", web(social.FilNouveautesView).as_view(), name="fil-nouveautes"),
    path("portail/communaute/apercu/", web(social.ApercuView).as_view(), name="apercu-lien"),
    path("portail/communaute/publications/<int:pk>/", web(social.PublicationView).as_view(), name="publication"),
    path("portail/communaute/publications/<int:pk>/reaction/", web(social.ReactionView).as_view(), name="reaction"),
    path("portail/communaute/publications/<int:pk>/republier/", web(social.RepublierView).as_view(), name="republier"),
    path("portail/communaute/publications/<int:pk>/partage/", web(social.PartageView).as_view(), name="partage"),
    path("portail/communaute/vues/", web(social.VuesView).as_view(), name="vues"),
    path("portail/communaute/preferences/", web(social.PreferencesView).as_view(), name="preferences-communaute"),
    path("portail/publications/<int:pk>/", social.PublicationPubliqueView.as_view(), name="publication-publique"),
    path("portail/vision/<int:pk>/", ThemePublicView.as_view(), name="vision-theme-public"),
    path("portail/communaute/publications/<int:pk>/commentaires/", web(social.CommentairesView).as_view(),
         name="commentaires"),
    path("portail/communaute/commentaires/<int:pk>/", web(social.CommentaireView).as_view(), name="commentaire"),
    path("portail/communaute/commentaires/<int:pk>/reaction/", web(social.ReactionCommentaireView).as_view(), name="reaction-commentaire"),
    path("portail/communaute/signalements/", web(social.SignalementView).as_view(), name="signaler"),
    path("portail/communaute/blocages/", web(social.BlocagesView).as_view(), name="blocages"),
    path("portail/communaute/blocages/<int:user_id>/", web(social.BlocageView).as_view(), name="blocage"),
    path("portail/communaute/groupes/", web(social.GroupesView).as_view(), name="groupes"),
    path("portail/communaute/groupes/<int:pk>/<str:action>/", web(social.AdhesionView).as_view(), name="adhesion"),
    path("portail/messagerie/ticket/", TicketMessagerieView.as_view(), name="messagerie-ticket"),
    path("portail/salons-priere/ticket/", TicketSalonsView.as_view(), name="salons-ticket"),
    path("portail/messagerie/conversations/", web(messagerie.ConversationsView).as_view(), name="conversations"),
    path("portail/messagerie/conversations/<int:pk>/messages/", web(messagerie.MessagesView).as_view(),
         name="messages"),
    path("portail/messagerie/conversations/<int:pk>/lu/", web(messagerie.LuView).as_view(), name="lu"),
    path("portail/messagerie/conversations/<int:pk>/participants/", web(messagerie.ParticipantsView).as_view(),
         name="participants"),
    path("portail/messagerie/messages/<int:pk>/", web(messagerie.MessageView).as_view(), name="message"),
    path("portail/messagerie/contacts/", web(messagerie.ContactsView).as_view(), name="contacts"),
    # Lot 06 : rendez-vous pastoral (vues de l'application en version session)
    path("portail/rendez-vous/creneaux/", web(rendez_vous.CreneauxView).as_view(), name="rdv-creneaux"),
    path("portail/rendez-vous/", web(rendez_vous.MesRendezVousView).as_view(), name="rdv"),
    path("portail/rendez-vous/<int:pk>/annuler/", web(rendez_vous.AnnulerView).as_view(), name="rdv-annuler"),
    # Lot 06, vague 2 : vie spirituelle et attestations (vues de l'application en version session)
    path("portail/parcours/", web(spirituel.MonParcoursView).as_view(), name="parcours"),
    path("portail/parcours/plans/", web(spirituel.PlansView).as_view(), name="parcours-plans"),
    path("portail/parcours/plans/<slug:slug>/", web(spirituel.PlanView).as_view(), name="parcours-plan"),
    path("portail/parcours/plans/<slug:slug>/inscription/", web(spirituel.InscriptionPlanView).as_view(),
         name="parcours-inscription"),
    path("portail/parcours/plans/<slug:slug>/jours/<int:numero>/lu/", web(spirituel.JourLuView).as_view(),
         name="parcours-jour-lu"),
    path("portail/parcours/plans/<slug:slug>/jours/<int:numero>/note/", web(spirituel.NoteJourView).as_view(),
         name="parcours-jour-note"),
    path("portail/parcours/plans/<slug:slug>/rattraper/", web(spirituel.RattraperView).as_view(),
         name="parcours-rattraper"),
    path("portail/parcours/aujourdhui/", web(spirituel.AujourdhuiView).as_view(), name="parcours-aujourdhui"),
    path("portail/parcours/groupes/", web(spirituel.GroupesView).as_view(), name="parcours-groupes"),
    path("portail/parcours/groupes/rejoindre/", web(spirituel.RejoindreView).as_view(), name="parcours-groupe-rejoindre"),
    path("portail/parcours/groupes/<int:pk>/", web(spirituel.GroupeView).as_view(), name="parcours-groupe"),
    path("portail/parcours/groupes/<int:pk>/inviter/", web(spirituel.InviterView).as_view(),
         name="parcours-groupe-inviter"),
    path("portail/parcours/groupes/<int:pk>/reponse/", web(spirituel.ReponseInvitationView).as_view(),
         name="parcours-groupe-reponse"),
    path("portail/parcours/groupes/<int:pk>/messages/", web(spirituel.MessagesGroupeView).as_view(),
         name="parcours-groupe-messages"),
    path("portail/parcours/groupes/<int:pk>/messages/<int:message>/", web(spirituel.MessageGroupeView).as_view(),
         name="parcours-groupe-message"),
    path("portail/journal/", web(spirituel.JournalView).as_view(), name="journal"),
    path("portail/journal/export/", web(spirituel.ExportJournalView).as_view(), name="journal-export"),
    path("portail/journal/<int:pk>/", web(spirituel.NoteView).as_view(), name="journal-note"),
    path("portail/salons-priere/", web(spirituel.SalonsView).as_view(), name="salons"),
    path("portail/salons-priere/<int:pk>/inscription/", web(spirituel.InscriptionSalonView).as_view(),
         name="salon-inscription"),
    path("portail/salons-priere/<int:pk>/", web(salons.SalonView).as_view(), name="salon"),
    path("portail/salons-priere/<int:pk>/inviter/", web(salons.InviterSalonView).as_view(), name="salon-inviter"),
    path("portail/salons-priere/<int:pk>/reponse/", web(salons.ReponseSalonView).as_view(), name="salon-reponse"),
    path("portail/salons-priere/<int:pk>/jeton/", web(salons.JetonView).as_view(), name="salon-jeton"),
    path("portail/salons-priere/<int:pk>/moderation/", web(salons.ModerationView).as_view(), name="salon-moderation"),
    path("portail/salons-priere/<int:pk>/projection/", web(salons.ProjectionView).as_view(), name="salon-projection"),
    path("portail/attestations/", web(evenements_v2.MesAttestationsView).as_view(), name="attestations"),
    path("portail/evenements/<str:code>/attestation/", web(evenements_v2.AttestationView).as_view(),
         name="attestation"),
    # Lot 07 : solidarité et bénévolat (vues de l'application en version session)
    path("portail/solidarite/demandes/", web(solidarite_api.MesDemandesView).as_view(), name="solidarite"),
    path("portail/benevolat/missions/", web(benevolat_api.MissionsView).as_view(), name="missions"),
    path("portail/benevolat/missions/<int:pk>/engagement/", web(benevolat_api.EngagementView).as_view(),
         name="mission-engagement"),
    path("portail/benevolat/engagements/", web(benevolat_api.MesEngagementsView).as_view(), name="engagements"),
    path("portail/benevolat/profil/", web(benevolat_api.ProfilView).as_view(), name="profil-benevole"),
]

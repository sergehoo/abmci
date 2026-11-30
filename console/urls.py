"""API v2 (versionnée, cahier PROD-07) : administration React et paramétrage distant."""
from django.urls import path

from alliance_id import api as alliance
from communaute import api as social
from communaute import stories
from communaute import partage_api
from messagerie import api as messagerie

from . import communaute as moderation
from . import (evenements, fideles, formations, mediatheque, mobile, organisation, parametres, pastorale, portail,
               rapports, rendez_vous, spiritualite, views)
from . import benevolat as benevolat_console
from . import financement as financement_console
from . import solidarite as solidarite_console
from . import billetterie as billetterie_console
from . import emploi_business
from . import academy as academy_console
from . import quiz as quiz_console
from . import kids as kids_console
from . import mentorat as mentorat_console
from . import dons as dons_console
from . import ia as ia_console
from . import predications as predications_console
from . import connais_eglise
from . import bible as bible_console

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
    path("console/besoins/", pastorale.BesoinsListeView.as_view(), name="besoins"),
    path("console/besoins/<int:pk>/", pastorale.BesoinDetailView.as_view(), name="besoin"),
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
    # Alliance ID (mobile)
    path("alliance-id/", alliance.MaCarteView.as_view(), name="ma-carte"),
    path("alliance-id/rattachements/", alliance.MesRattachementsView.as_view(), name="mes-rattachements"),
    path("alliance-id/rattachements/<int:pk>/annuler/", alliance.AnnulerRattachementView.as_view(),
         name="annuler-rattachement"),
    # Alliance ID (console)
    path("console/alliance-id/verifier/", alliance.VerifierCarteView.as_view(), name="verifier-carte"),
    path("console/rattachements/", alliance.RattachementsConsoleView.as_view(), name="rattachements"),
    path("console/rattachements/<int:pk>/accepter/", alliance.DecisionRattachementView.as_view(),
         {"decision": "accepter"}, name="rattachement-accepter"),
    path("console/rattachements/<int:pk>/refuser/", alliance.DecisionRattachementView.as_view(),
         {"decision": "refuser"}, name="rattachement-refuser"),
    path("console/fideles/<int:pk>/alliance-id/", alliance.CarteFideleView.as_view(), name="carte-fidele"),
    path("console/alliance-id/doublons/", alliance.DoublonsView.as_view(), name="doublons"),
    path("console/alliance-id/doublons/decision/", alliance.DecisionDoublonView.as_view(), name="doublon-decision"),
    path("console/alliance-id/doublons/decisions/", alliance.DecisionsDoublonsView.as_view(), name="doublon-decisions"),
    path("console/alliance-id/doublons/decisions/<int:pk>/", alliance.DecisionsDoublonsView.as_view(),
         name="doublon-annuler"),
    # Messagerie (mobile, flag « messagerie ») — réception instantanée : ws/messagerie/
    path("messagerie/conversations/", messagerie.ConversationsView.as_view(), name="conversations"),
    path("messagerie/conversations/<int:pk>/messages/", messagerie.MessagesView.as_view(), name="messages"),
    path("messagerie/conversations/<int:pk>/lu/", messagerie.LuView.as_view(), name="lu"),
    path("messagerie/conversations/<int:pk>/participants/", messagerie.ParticipantsView.as_view(),
         name="participants-conversation"),
    path("messagerie/messages/<int:pk>/", messagerie.MessageView.as_view(), name="message"),
    path("messagerie/contacts/", messagerie.ContactsView.as_view(), name="contacts"),
    # Stories (mobile, flag « stories »)
    path("communaute/stories/", stories.StoriesView.as_view(), name="stories"),
    path("communaute/stories/<int:pk>/", stories.StoryDetailView.as_view(), name="story"),
    path("communaute/stories/<int:pk>/vue/", stories.StoryVueView.as_view(), name="story-vue"),
    # Réseau social (mobile, flag « reseau_social »)
    path("communaute/fil/", social.FilView.as_view(), name="fil"),
    # Partage universel (références structurées : publications, prédications, versets…)
    path("partage/", partage_api.PartagerView.as_view(), name="partage-universel"),
    path("partage/carte/", partage_api.CarteView.as_view(), name="partage-carte"),
    path("partage/destinations/", partage_api.DestinationsView.as_view(), name="partage-destinations"),
    path("communaute/fil/nouveautes/", social.FilNouveautesView.as_view(), name="fil-nouveautes"),
    path("communaute/apercu/", social.ApercuView.as_view(), name="apercu-lien"),
    path("communaute/publications/<int:pk>/", social.PublicationView.as_view(), name="publication"),
    path("communaute/publications/<int:pk>/reaction/", social.ReactionView.as_view(), name="reaction"),
    path("communaute/publications/<int:pk>/republier/", social.RepublierView.as_view(), name="republier"),
    path("communaute/publications/<int:pk>/partage/", social.PartageView.as_view(), name="partage"),
    path("communaute/vues/", social.VuesView.as_view(), name="vues"),
    path("communaute/preferences/", social.PreferencesView.as_view(), name="preferences-communaute"),
    path("communaute/publications/<int:pk>/commentaires/", social.CommentairesView.as_view(), name="commentaires"),
    path("communaute/commentaires/<int:pk>/", social.CommentaireView.as_view(), name="commentaire-social"),
    path("communaute/commentaires/<int:pk>/reaction/", social.ReactionCommentaireView.as_view(), name="reaction-commentaire"),
    path("communaute/signalements/", social.SignalementView.as_view(), name="signaler"),
    path("communaute/blocages/", social.BlocagesView.as_view(), name="blocages"),
    path("communaute/blocages/<int:user_id>/", social.BlocageView.as_view(), name="blocage"),
    path("communaute/groupes/", social.GroupesView.as_view(), name="groupes"),
    path("communaute/groupes/<int:pk>/<str:action>/", social.AdhesionView.as_view(), name="adhesion"),
    # Réseau social (console : modération et groupes)
    path("console/communaute/signalements/", moderation.SignalementsView.as_view(), name="mod-signalements"),
    path("console/communaute/signalements/<int:pk>/decision/", moderation.DecisionSignalementView.as_view(),
         name="mod-decision"),
    path("console/communaute/publications/", moderation.PublicationsModerationView.as_view(), name="mod-publications"),
    path("console/communaute/publications/<int:pk>/", moderation.PublicationModerationView.as_view(),
         name="mod-publication"),
    path("console/communaute/groupes/", moderation.GroupesConsoleView.as_view(), name="mod-groupes"),
    path("console/communaute/groupes/<int:pk>/", moderation.GroupeConsoleView.as_view(), name="mod-groupe"),
    path("console/communaute/groupes/<int:pk>/membres/", moderation.MembresGroupeView.as_view(), name="mod-membres"),
    path("console/communaute/adhesions/<int:pk>/", moderation.AdhesionConsoleView.as_view(), name="mod-adhesion"),
    # Communication : portail public
    path("console/portail/pages/", portail.PagesView.as_view(), name="portail-pages"),
    path("console/portail/pages/<int:pk>/", portail.PageView.as_view(), name="portail-page"),
    path("console/portail/parametres/", portail.ParametresPortailView.as_view(), name="portail-parametres"),
    # Médiathèque : Bible 2.0 (INN-32)
    path("console/bible/editions/", bible_console.EditionsView.as_view(), name="bible-editions"),
    path("console/bible/editions/<int:pk>/", bible_console.EditionView.as_view(), name="bible-edition"),
    path("console/bible/editions/<int:pk>/<str:action>/", bible_console.EditionActionView.as_view(),
         name="bible-edition-action"),
    path("console/bible/imports/", bible_console.ImportsView.as_view(), name="bible-imports"),
    path("console/bible/imports/<int:pk>/", bible_console.ImportView.as_view(), name="bible-import"),
    path("console/bible/versets-du-jour/", bible_console.VersetsDuJourView.as_view(), name="bible-vdj"),
    path("console/bible/versets-du-jour/<int:pk>/", bible_console.VersetDuJourView.as_view(), name="bible-vdj-detail"),
    path("console/bible/statistiques/", bible_console.StatistiquesView.as_view(), name="bible-stats"),
    # Communication : « Connais ton Église » (INN-31)
    path("console/eglise/", connais_eglise.AccueilView.as_view(), name="eglise"),
    path("console/eglise/apercu/", connais_eglise.ApercuView.as_view(), name="eglise-apercu"),
    path("console/eglise/public/", connais_eglise.ApercuPublicView.as_view(), name="eglise-public"),
    path("console/eglise/<str:type_>/", connais_eglise.ListeView.as_view(), name="eglise-liste"),
    path("console/eglise/<str:type_>/ordre/", connais_eglise.OrdreView.as_view(), name="eglise-ordre"),
    path("console/eglise/<str:type_>/<int:pk>/", connais_eglise.DetailView.as_view(), name="eglise-detail"),
    path("console/eglise/<str:type_>/<int:pk>/historique/", connais_eglise.HistoriqueView.as_view(),
         name="eglise-historique"),
    path("console/eglise/<str:type_>/<int:pk>/<str:action>/", connais_eglise.ActionView.as_view(),
         name="eglise-action"),
    # Lot 06 : rendez-vous pastoral et médiathèque
    path("console/pastorale/creneaux/", rendez_vous.CreneauxView.as_view(), name="creneaux"),
    path("console/pastorale/creneaux/<int:pk>/", rendez_vous.CreneauView.as_view(), name="creneau"),
    path("console/pastorale/rendez-vous/", rendez_vous.RendezVousListeView.as_view(), name="rendez-vous"),
    path("console/pastorale/rendez-vous/<int:pk>/", rendez_vous.RendezVousDetailView.as_view(), name="rendez-vous-detail"),
    path("console/mediatheque/", mediatheque.MediasView.as_view(), name="medias"),
    path("console/mediatheque/series/", mediatheque.SeriesView.as_view(), name="series"),
    path("console/mediatheque/import-youtube/", mediatheque.ImportYoutubeView.as_view(), name="import-youtube"),
    path("console/mediatheque/<int:pk>/", mediatheque.MediaView.as_view(), name="media"),
    path("console/evenements/<int:pk>/programme/", evenements.ProgrammeConsoleView.as_view(), name="programme"),
    path("console/evenements/<int:pk>/programme/<int:item>/", evenements.ProgrammeItemConsoleView.as_view(),
         name="programme-item"),
    path("console/evenements/<int:pk>/participants/<int:participation>/attestation/",
         evenements.AttestationConsoleView.as_view(), name="attestation"),
    path("console/spiritualite/plans/", spiritualite.PlansView.as_view(), name="plans"),
    path("console/spiritualite/plans/<int:pk>/", spiritualite.PlanView.as_view(), name="plan"),
    path("console/spiritualite/plans/<int:pk>/jours/<int:numero>/", spiritualite.JourView.as_view(), name="plan-jour"),
    path("console/spiritualite/plans/<int:pk>/pastoral/", spiritualite.PastoralView.as_view(), name="plan-pastoral"),
    path("console/spiritualite/plans/<int:pk>/statistiques/", spiritualite.StatistiquesPlanView.as_view(),
         name="plan-statistiques"),
    path("console/spiritualite/plans/catalogue/", spiritualite.CatalogueView.as_view(), name="plans-catalogue"),
    path("console/spiritualite/plans/validation/", spiritualite.ValidationPastoraleView.as_view(),
         name="plans-validation"),
    path("console/spiritualite/bible/", spiritualite.BibleLivresView.as_view(), name="bible-livres"),
    path("console/spiritualite/salons/", spiritualite.SalonsView.as_view(), name="salons"),
    path("console/spiritualite/salons/<int:pk>/", spiritualite.SalonView.as_view(), name="salon"),
    path("console/spiritualite/salons/<int:pk>/journal/", spiritualite.SalonJournalView.as_view(), name="salon-journal"),
    path("console/spiritualite/salons/direct/", spiritualite.SalonsDirectView.as_view(), name="salons-direct"),
    path("console/spiritualite/salons/statistiques/", spiritualite.SalonsStatistiquesView.as_view(),
         name="salons-statistiques"),
    # Lot 07 : solidarité, financement participatif, bénévolat
    path("console/solidarite/demandes/", solidarite_console.DemandesView.as_view(), name="demandes-aide"),
    path("console/solidarite/demandes/<int:pk>/", solidarite_console.DemandeView.as_view(), name="demande-aide"),
    path("console/solidarite/statistiques/", solidarite_console.StatistiquesView.as_view(), name="solidarite-stats"),
    path("console/financement/campagnes/", financement_console.CampagnesView.as_view(), name="campagnes"),
    path("console/financement/campagnes/<int:pk>/", financement_console.CampagneView.as_view(), name="campagne"),
    path("console/financement/campagnes/<int:pk>/justificatifs/", financement_console.JustificatifsView.as_view(),
         name="justificatifs"),
    path("console/finances/dons/", dons_console.DonsView.as_view(), name="dons"),
    path("console/financement/campagnes/<int:pk>/dons/", financement_console.DonsCampagneView.as_view(),
         name="dons-campagne"),
    path("console/benevolat/missions/", benevolat_console.MissionsView.as_view(), name="missions"),
    path("console/benevolat/missions/<int:pk>/", benevolat_console.MissionView.as_view(), name="mission"),
    path("console/benevolat/missions/<int:pk>/benevoles/<int:engagement>/", benevolat_console.EngagementConsoleView.as_view(),
         name="engagement"),
    path("console/benevolat/missions/<int:pk>/mobiliser/", benevolat_console.MobiliserView.as_view(), name="mobiliser"),
    # Lot 07, vague 2 : Alliance Emploi, Alliance Business, billetterie
    path("console/emploi/offres/", emploi_business.OffresView.as_view(), name="offres-emploi"),
    path("console/emploi/offres/<int:pk>/", emploi_business.OffreView.as_view(), name="offre-emploi"),
    path("console/business/fiches/", emploi_business.FichesView.as_view(), name="fiches-business"),
    path("console/business/fiches/<int:pk>/", emploi_business.FicheView.as_view(), name="fiche-business"),
    path("console/competences/", emploi_business.CompetencesView.as_view(), name="competences"),
    path("console/competences/<int:pk>/", emploi_business.CompetenceView.as_view(), name="competence"),
    path("console/billetterie/evenements/", billetterie_console.EvenementsView.as_view(), name="billetterie"),
    path("console/billetterie/evenements/<int:pk>/", billetterie_console.EvenementView.as_view(),
         name="billetterie-evenement"),
    path("console/billetterie/evenements/<int:pk>/commandes/", billetterie_console.CommandesView.as_view(),
         name="billetterie-commandes"),
    path("console/billetterie/evenements/<int:pk>/controle/", billetterie_console.ControleView.as_view(),
         name="billetterie-controle"),
    path("console/billetterie/categories/<int:pk>/", billetterie_console.CategorieView.as_view(),
         name="billetterie-categorie"),
    path("console/billetterie/commandes/<int:pk>/rembourser/", billetterie_console.RembourserView.as_view(),
         name="billetterie-rembourser"),
    path("console/billetterie/rapprochement/", billetterie_console.RapprochementView.as_view(),
         name="billetterie-rapprochement"),
    # Lot 08 : Alliance Academy, quiz bibliques
    path("console/academy/cours/", academy_console.CoursListeView.as_view(), name="academy-cours"),
    path("console/academy/cours/<int:pk>/", academy_console.CoursView.as_view(), name="academy-cours-detail"),
    path("console/quiz/questions/", quiz_console.QuestionsView.as_view(), name="quiz-questions"),
    path("console/quiz/questions/<int:pk>/", quiz_console.QuestionView.as_view(), name="quiz-question"),
    path("console/quiz/challenges/", quiz_console.ChallengesView.as_view(), name="quiz-challenges"),
    path("console/quiz/challenges/<int:pk>/", quiz_console.ChallengeView.as_view(), name="quiz-challenge"),
    path("console/quiz/statistiques/", quiz_console.StatistiquesView.as_view(), name="quiz-statistiques"),
    # Lot 08, vague 2 : Alliance Kids, mentorat
    path("console/kids/contenus/", kids_console.ContenusView.as_view(), name="kids-contenus"),
    path("console/kids/contenus/<int:pk>/", kids_console.ContenuView.as_view(), name="kids-contenu"),
    path("console/kids/statistiques/", kids_console.StatistiquesView.as_view(), name="kids-statistiques"),
    path("console/mentorat/mentors/", mentorat_console.MentorsView.as_view(), name="mentorat-mentors"),
    path("console/mentorat/mentors/<int:pk>/", mentorat_console.MentorView.as_view(), name="mentorat-mentor"),
    path("console/mentorat/demandes/", mentorat_console.DemandesView.as_view(), name="mentorat-demandes"),
    path("console/mentorat/demandes/<int:pk>/", mentorat_console.DemandeView.as_view(), name="mentorat-demande"),
    path("console/mentorat/accompagnements/", mentorat_console.AccompagnementsView.as_view(), name="mentorat-accompagnements"),
    path("console/mentorat/modeles/", mentorat_console.ModelesView.as_view(), name="mentorat-modeles"),
    path("console/mentorat/modeles/<int:pk>/", mentorat_console.ModeleView.as_view(), name="mentorat-modele"),
    # Lot 09 : intelligence artificielle
    path("console/ia/copilote/", ia_console.CopiloteView.as_view(), name="ia-copilote"),
    path("console/ia/consommation/", ia_console.ConsommationView.as_view(), name="ia-consommation"),
    path("console/ia/configuration/", ia_console.ConfigurationView.as_view(), name="ia-configuration"),
    path("console/ia/predications/", predications_console.PredicationsView.as_view(), name="ia-predications"),
    path("console/ia/predications/<int:pk>/", predications_console.PredicationView.as_view(), name="ia-predication"),
    path("console/ia/predications/<int:pk>/traductions/", predications_console.TraductionsView.as_view(), name="ia-traductions"),
    path("console/ia/traductions/<int:pk>/", predications_console.TraductionView.as_view(), name="ia-traduction"),
]

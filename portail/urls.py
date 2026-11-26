"""API du portail communautaire, montée sous /api/v2/ (publique : public/… ; espace membre : portail/…)."""
from django.urls import path

from console.views import CsrfView

from . import espace, public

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
    # Espace membre
    path("portail/auth/csrf/", CsrfView.as_view(), name="csrf"),
    path("portail/auth/connexion/", espace.ConnexionView.as_view(), name="connexion"),
    path("portail/auth/deconnexion/", espace.DeconnexionView.as_view(), name="deconnexion"),
    path("portail/session/", espace.SessionMembreView.as_view(), name="session"),
    path("portail/carte/", espace.CarteView.as_view(), name="carte"),
    path("portail/invitations/", espace.InvitationsView.as_view(), name="invitations"),
    path("portail/invitations/<str:jeton>/", espace.InvitationDetailView.as_view(), name="invitation"),
]

"""
URL configuration for abmci project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
import re

import notifications
from allauth.account.views import SignupView, LoginView, LogoutView
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import HttpResponse
from django.template.defaulttags import url
from django.urls import path, include, re_path
from django.views.static import serve
from django.views.generic import RedirectView, TemplateView

from api.views import schema_view, AccountDeletePerformWebhook
from console.views import console_spa
from portail.seo import assetlinks_json, portail_spa, robots_txt, sitemap_xml
from mediatheque.api import podcast_xml
from event.affiche import telecharger as telecharger_application
from event.attestations import verifier_attestation
from billetterie.api import RetourPaiementView
from academy.certificats import verifier_certificat
from fidele.views import HomePageView, FideleListView, mark_all_read, mark_read, all_notifications, \
    AccountDeleteRequestView, AccountDeleteDoneView

def healthz(request):
    """Sonde du healthcheck Docker (docker-compose.yml) : répond 200 sans dépendance externe."""
    return HttpResponse("ok", content_type="text/plain")


def healthz_profond(request):
    """Supervision (lot 10) : base de données, cache / Redis et stockage privé. Statuts seulement (aucun détail
    technique ni secret) ; 503 si un composant est indisponible."""
    import uuid
    from pathlib import Path

    from django.conf import settings
    from django.core.cache import cache
    from django.db import connection
    from django.http import JsonResponse

    etats = {}
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
        etats["base"] = "ok"
    except Exception:
        etats["base"] = "ko"
    try:
        cle = f"healthz:{uuid.uuid4().hex}"
        cache.set(cle, "1", 10)
        etats["cache"] = "ok" if cache.get(cle) == "1" else "ko"
        cache.delete(cle)
    except Exception:
        etats["cache"] = "ko"
    try:
        dossier = Path(settings.PRIVATE_MEDIA_ROOT)
        dossier.mkdir(parents=True, exist_ok=True)
        temoin = dossier / f".healthz-{uuid.uuid4().hex}"
        temoin.write_text("ok")
        temoin.unlink()
        etats["stockage_prive"] = "ok"
    except Exception:
        etats["stockage_prive"] = "ko"
    ok = all(v == "ok" for v in etats.values())
    return JsonResponse({"statut": "ok" if ok else "degrade", **etats}, status=200 if ok else 503)


from invitations.publique import page_pass, qr_evenement  # noqa: E402

urlpatterns = [
                  path('healthz', healthz, name='healthz'),
                  path('healthz/profond', healthz_profond, name='healthz-profond'),
                  path('telecharger/', telecharger_application, name='telecharger-application'),
                  path('q/<str:code>', qr_evenement, name='qr-evenement'),
                  path('q/<str:code>/', qr_evenement),
                  path('pass/<str:jeton>', page_pass, name='pass-invitation'),
                  path('pass/<str:jeton>/', page_pass),
                  path('admin/', admin.site.urls),
                  path('api/v2/', include('console.urls')),
                  path('api/v2/', include('portail.urls')),
                  path('api/v2/', include('connais_eglise.urls')),
                  path('api/v2/', include('bible.urls')),
                  path('api/v2/', include('pastorale.urls')),
                  path('api/v2/', include('mediatheque.urls')),
                  path('api/v2/', include('spiritualite.urls')),
                  path('api/v2/', include('vision.urls')),
                  path('api/v2/', include('invitations.urls')),
                  path('api/v2/', include('solidarite.urls')),
                  path('api/v2/', include('financement.urls')),
                  path('api/v2/', include('benevolat.urls')),
                  path('api/v2/', include('emploi.urls')),
                  path('api/v2/', include('business.urls')),
                  path('api/v2/', include('billetterie.urls')),
                  path('api/v2/', include('academy.urls')),
                  path('api/v2/', include('quiz.urls')),
                  path('api/v2/', include('kids.urls')),
                  path('api/v2/', include('mentorat.urls')),
                  path('api/v2/', include('ia.urls')),
                  path('certificats/<str:code>', verifier_certificat, name='certificat-verifier'),
                  path('billetterie/retour/', RetourPaiementView.as_view(), name='billetterie-retour'),
                  path('api/v2/', include('event.api_urls')),
                  path('attestations/<str:code>', verifier_attestation, name='attestation-verifier'),
                  path('mediatheque/podcast.xml', podcast_xml, name='podcast'),
                  path('api/', include('api.urls')),
                  path('console/', console_spa, name='console'),
                  re_path(r'^console/(?P<path>.+)$', console_spa, name='console-spa'),
                  path('robots.txt', robots_txt, name='robots'),
                  path('.well-known/assetlinks.json', assetlinks_json, name='assetlinks'),
                  path('portail/sitemap.xml', sitemap_xml, name='portail-sitemap'),
                  path('portail/', portail_spa, name='portail'),
                  re_path(r'^portail/(?P<path>.+)$', portail_spa, name='portail-spa'),
                  path('accounts/', include('allauth.urls')),
                  path('swagger/', schema_view.with_ui('swagger', cache_timeout=0), name='schema-swagger-ui'),

                  # path('notifs/', include(notifs_urls)),
                  path('notify', all_notifications, name='all'),
                  path('read/<int:pk>/', mark_read, name='mark_read'),
                  path('read/all/', mark_all_read, name='mark_all_read'),
                  path("app/reset-password",
                            TemplateView.as_view(template_name="app/reset_password.html"),
                            name="app-reset-password",
                        ),

                  path('fidele/', include('fidele.urls')),
                  path('evenements/', include('event.urls')),
                  path('eden/', include('eden.urls')),
                  path('formations/', include('formation.urls')),
                  # La console React est l'administration par défaut ; l'ancien back-office reste servi sous
                  # /back-office/ (même nom de route « home » : liens et redirections existants inchangés)
                  path('', RedirectView.as_view(url='/console/', permanent=False), name='racine'),
                  path('back-office/', HomePageView.as_view(), name='home'),
                  path('signup/', SignupView.as_view(template_name='account/signup.html'), name='account_signup'),
                  path('login/', LoginView.as_view(template_name='account/login.html'), name='account_login'),
                  path('logout/', LogoutView.as_view(template_name='account/logout.html'), name='account_logout'),
                  path("account/delete/", AccountDeleteRequestView.as_view(), name="account_delete"),
                  path("account/delete/done/", AccountDeleteDoneView.as_view(), name="account_delete_done"),
                  # API (pour app mobile) : POST auth → crée la demande de suppression
                  path("api/account/delete/", AccountDeletePerformWebhook.as_view(), name="api_account_delete"),
              ]

# Fichiers statiques et media : la stack n'a pas de serveur de fichiers (nginx) devant Django.
# Le helper static() ne fait rien quand DEBUG=False : en prod, images (bannières, photos, QR),
# CSS et JS renvoyaient 404. Django les sert donc directement (volumes /var/www/abmci/...).
urlpatterns += [
    re_path(r"^%s(?P<path>.*)$" % re.escape(settings.STATIC_URL.lstrip("/")), serve,
            {"document_root": settings.STATIC_ROOT}),
    re_path(r"^%s(?P<path>.*)$" % re.escape(settings.MEDIA_URL.lstrip("/")), serve,
            {"document_root": settings.MEDIA_ROOT}),
]


# Erreur interne hors DRF : JSON pour l'API (jamais de page HTML dans l'application mobile)
handler500 = "abmci.erreurs_api.erreur_serveur"

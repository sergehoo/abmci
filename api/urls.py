from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path, re_path
from rest_framework.routers import DefaultRouter

from api.views import VerificationEnvoyeeView, VerifyEmailView, UserDetailView, FideleDetailView, FideleListView, ProfileCompletionView, \
    FideleCreateView, ParticipationListCreateView, ScanQRCodeAPIView, VerseDuJourView, UpcomingEventsView, \
    UpcomingEventsHomeView, PrayerCategoryViewSet, PrayerRequestViewSet, PrayerCommentViewSet, DeviceViewSet, \
    BibleVersionViewSet, BibleVerseViewSet, BibleTagViewSet, BannerListView, CategoryListView, \
    CreateIntentView, PaystackWebhookView, DonationVerifyAPIView, MesDonsView, RecuDonView, EgliseListView, EgliseDetailView, \
    EgliseProcheListView, eglises_avec_verset_du_jour, paystack_return_view, PasswordResetConfirmRedirectView, \
    ProblemCategoryViewSet, ProblemReportViewSet, UserNotificationViewSet, PastEventsView, AllEventsView, \
    ChoicesView, UserSearchView, AnnuaireViewSet, FormationViewSet
from event.views import FirebaseLoginView
from api.jwt import RefreshAvecRevocationView

router = DefaultRouter()
router.register(r'prayer-categories', PrayerCategoryViewSet, basename='prayer-category')
router.register(r'prayer-requests', PrayerRequestViewSet, basename='prayerrequest')
router.register(r'prayer-comments', PrayerCommentViewSet, basename='prayer-comment')
router.register(r'devices', DeviceViewSet, basename='devices')
router.register("versions", BibleVersionViewSet, basename="bible-version")
router.register("verses", BibleVerseViewSet, basename="bible-verse")
router.register(r'bible/tags', BibleTagViewSet, basename='bible-tag')
router.register(r"user-notifications", UserNotificationViewSet, basename="user-notifications")
router.register(r"problems/categories", ProblemCategoryViewSet, basename="problem-category")
router.register(r"problems/reports", ProblemReportViewSet, basename="problem-report")
router.register(r"annuaire", AnnuaireViewSet, basename="annuaire")
router.register(r"formations", FormationViewSet, basename="formation")


urlpatterns = [
    path('', include(router.urls)),
    # Avant dj_rest_auth.urls : refresh refusé pour un jeton révoqué (changement de mot de passe)
    path('auth/token/refresh/', RefreshAvecRevocationView.as_view(), name='token_refresh'),
    path('auth/', include('dj_rest_auth.urls')),
    path('auth/firebase/', FirebaseLoginView.as_view(), name='firebase-login'),
    # dj-rest-auth expose cette page sans gabarit (erreur 500) : réponse JSON explicite, déclarée avant l'include
    path('auth/registration/account-email-verification-sent/', VerificationEnvoyeeView.as_view(),
         name='account_email_verification_sent'),
    path('auth/registration/', include('dj_rest_auth.registration.urls')),
    path('auth/verify-email/<str:key>/', VerifyEmailView.as_view(), name='verify_email'),
    path("auth/password/reset/confirm/<uidb64>/<token>/", PasswordResetConfirmRedirectView.as_view(),  name="password_reset_confirm"),

    path('eglises/', EgliseListView.as_view(), name='eglise-list'),
    path('eglises/<int:pk>/', EgliseDetailView.as_view(), name='eglise-detail'),
    path('eglises/proches/', EgliseProcheListView.as_view(), name='eglise-proches'),
    path('api/eglises/avec-verset/', eglises_avec_verset_du_jour, name='eglise-avec-verset'),

    path('donations/categories/', CategoryListView.as_view()),
    path('donations/intents/', CreateIntentView.as_view()),
    path('paystack/webhook/', PaystackWebhookView.as_view()),
    path('donations/verify/<str:reference>/', DonationVerifyAPIView.as_view(), name='donation-verify'),
    path('donations/mes-dons/', MesDonsView.as_view(), name='mes-dons'),
    path('donations/<str:reference>/recu/', RecuDonView.as_view(), name='recu-don'),
    path("donations/thanks/", paystack_return_view, name="donations-thanks"),

    path("banners/", BannerListView.as_view(), name="banner-list"),

    path('user/', UserDetailView.as_view(), name='user-detail'),

    path('fideles/', FideleListView.as_view(), name='fidele-list'),
    path('fideles/<int:pk>/', FideleDetailView.as_view(), name='fidele-detail'),
    path('fideles/create/', FideleCreateView.as_view(), name='fidele-create'),

    path('profile-completion/', ProfileCompletionView.as_view(), name='profile-completion'),

    path('participations/', ParticipationListCreateView.as_view(), name='participation-list-create'),
    path('scan-qr/<str:event_code>/', ScanQRCodeAPIView.as_view(), name='scan-qr-code'),
    # Application 1.13.0 et antérieures : le contenu brut d'un QR « adresse » (…/q/EV123) est placé dans le
    # chemin ; le code d'événement en fin de chemin suffit (même vue, mêmes contrôles).
    re_path(r'^scan-qr/.+/(?P<event_code>EV\d+)/?$', ScanQRCodeAPIView.as_view(), name='scan-qr-code-adresse'),

    path('eglise/verse-du-jour/', VerseDuJourView.as_view(), name='verse-du-jour'),
    path("events/upcoming/", UpcomingEventsView.as_view(), name="events-upcoming"),
    path("events/home/", UpcomingEventsHomeView.as_view(), name="events-home"),
    path("events/past/", PastEventsView.as_view(), name="events-past"),
    path("events/", AllEventsView.as_view(), name="events-all"),

    path("choices/<str:kind>/", ChoicesView.as_view(), name="choices"),
    path("choices/<str:kind>/<int:pk>/", ChoicesView.as_view(), name="choice-detail"),
    path("users/search/", UserSearchView.as_view(), name="users-search"),

] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)


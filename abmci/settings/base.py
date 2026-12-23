# abmci/settings/base.py
import base64
import json
import os
import re
from pathlib import Path
from datetime import timedelta
import firebase_admin
from celery.schedules import crontab
from firebase_admin import credentials

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def env_int(key: str, default: int) -> int:
    val = os.getenv(key)
    try:
        return int(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def env_bool(key: str, default: bool = False) -> bool:
    # os.getenv renvoie une chaîne : "False" serait évalué comme vrai sans conversion
    val = os.getenv(key)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _split_csv_env(name: str) -> list[str]:
    raw = os.getenv(name, "")
    return [x.strip() for x in raw.split(",") if x.strip()]


def _with_scheme(origin: str) -> str:
    # si déjà un schéma → OK
    if origin.startswith(("http://", "https://")):
        return origin
    # localhost + IP → http par défaut (dev)
    if origin in ("localhost",) or re.match(r"^\d{1,3}(\.\d{1,3}){3}$", origin):
        return f"http://{origin}"
    # par défaut pour un domaine → https
    return f"https://{origin}"




DEBUG = env_bool("DEBUG", False)


INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.gis",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "abmci.apps.StaticFilesSansSecrets",  # = django.contrib.staticfiles sans les fichiers secrets
    "django.contrib.sites",
    "django.contrib.humanize",
    "simple_history",
    "rest_framework",
    "rest_framework.authtoken",
    "rest_framework_simplejwt",
    "dj_rest_auth",
    "dj_rest_auth.registration",
    'django_filters',
    "corsheaders",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "qr_code",
    "eden",
    "event",
    "invitations",
    "recurrence",
    "fidele",
    "crispy_forms",
    "crispy_bootstrap4",
    "notifications",
    "channels",
    "django_select2",
    "django_countries",
    "phonenumber_field",
    "drf_yasg",
    'celery',
    'mathfilters',
    "django_celery_beat",
    'widget_tweaks',
    'tinymce',
    'formation',
    'rbac',
    'console',
    'alliance_id',
    'communaute',
    'messagerie',
    'portail',
    'pastorale',
    'mediatheque',
    'spiritualite',
    'solidarite',
    'financement',
    'benevolat',
    'emploi',
    'business',
    'billetterie',
    'academy',
    'quiz',
    'kids',
    'connais_eglise',
    'bible',
    'mentorat',
    'ia',
    'vision',
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "console.ancienne_interface.AncienneInterfaceMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]
# SITE_ID = int(os.environ.get("SITE_ID", 1))
SITE_ID = 1

ROOT_URLCONF = "abmci.urls"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {
        "context_processors": [
            "django.template.context_processors.debug",
            "django.template.context_processors.request",
            "django.contrib.auth.context_processors.auth",
            "django.contrib.messages.context_processors.messages",
            "fidele.context_processors.departement_processor",
        ],
    },
}]

WSGI_APPLICATION = "abmci.wsgi.application"
ASGI_APPLICATION = "abmci.asgi.application"

# DB: par défaut sqlite (override en prod)
DATABASES = {
    "default": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": os.getenv("DB_NAME"),
        "USER": os.getenv("DB_USER"),
        "PASSWORD": os.getenv("DB_PASSWORD"),
        "HOST": os.getenv("DB_HOST", "localhost"),
        "PORT": os.getenv("DB_PORT", "5432"),
        # ASGI : un thread par requête concurrente, donc pas de connexion persistante par défaut (elles s'accumulaient
        # jusqu'à « too many clients ») ; mutualiser plutôt avec PgBouncer. Réglable, vérifiée avant usage.
        "CONN_MAX_AGE": int(os.environ.get("DB_CONN_MAX_AGE", "0")),
        "CONN_HEALTH_CHECKS": True,
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fr-FR"
TIME_ZONE = "Africa/Abidjan"
USE_I18N = True
USE_TZ = True

REST_FRAMEWORK = {
    # BasicAuthentication retirée : elle permettait de tester des mots de passe sur n'importe quel endpoint
    # sans limitation (le client mobile n'utilise que le JWT Bearer).
    "DEFAULT_AUTHENTICATION_CLASSES": [
        # "rest_framework.authentication.SessionAuthentication",
        "dj_rest_auth.jwt_auth.JWTCookieAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 100,
    # Limitation par portée : seules les vues qui déclarent un throttle_scope sont concernées
    # (dj_rest_auth : login, logout, reset/changement de mot de passe, inscription ; qr-scan).
    # Jamais de page HTML ni de trace : JSON lisible avec une référence (voir abmci/erreurs_api.py)
    "EXCEPTION_HANDLER": "abmci.erreurs_api.gestionnaire",
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    # Un seul proxy (Traefik) devant Django : le client est la dernière adresse de X-Forwarded-For. Sans ce réglage,
    # DRF identifie le client par l'en-tête entier, qu'un attaquant peut faire varier pour échapper aux limites.
    "NUM_PROXIES": env_int("NUM_PROXIES", 1),
    "DEFAULT_THROTTLE_RATES": {
        "dj_rest_auth": os.getenv("THROTTLE_AUTH_RATE", "20/min"),
        "qr-scan": os.getenv("THROTTLE_QR_SCAN_RATE", "30/min"),
        "presence": os.getenv("THROTTLE_PRESENCE_RATE", "60/min"),
        # Invitations : lien personnel et pointage web sans compte (par adresse IP)
        "invitations_publiques": os.getenv("THROTTLE_INVITATIONS_RATE", "60/min"),
        "invitations_codes": os.getenv("THROTTLE_INVITATIONS_CODES_RATE", "10/hour"),
        "console-login": os.getenv("THROTTLE_CONSOLE_LOGIN_RATE", "10/min"),
        "communaute-ecriture": os.getenv("THROTTLE_COMMUNAUTE_RATE", "60/hour"),
        "communaute-apercu": os.getenv("THROTTLE_COMMUNAUTE_APERCU_RATE", "120/hour"),
        "communaute-partage": os.getenv("THROTTLE_COMMUNAUTE_PARTAGE_RATE", "300/hour"),
        "alliance-verification": os.getenv("THROTTLE_ALLIANCE_VERIF_RATE", "60/min"),
        "portail-public": os.getenv("THROTTLE_PORTAIL_PUBLIC_RATE", "120/min"),
        "portail-login": os.getenv("THROTTLE_PORTAIL_LOGIN_RATE", "10/min"),
        "portail-invitation": os.getenv("THROTTLE_PORTAIL_INVITATION_RATE", "30/hour"),
        "portail-don": os.getenv("THROTTLE_PORTAIL_DON_RATE", "20/hour"),
        "portail-entraide": os.getenv("THROTTLE_PORTAIL_ENTRAIDE_RATE", "10/hour"),
        "rendez-vous": os.getenv("THROTTLE_RENDEZ_VOUS_RATE", "10/hour"),
        "billetterie-scan": os.getenv("THROTTLE_BILLETTERIE_SCAN_RATE", "120/min"),
        "emploi-ecriture": os.getenv("THROTTLE_EMPLOI_RATE", "30/hour"),
        "bible": os.getenv("THROTTLE_BIBLE_RATE", "300/min"),
        "bible-sync": os.getenv("THROTTLE_BIBLE_SYNC_RATE", "60/min"),
        "parcours-groupe": os.getenv("THROTTLE_PARCOURS_GROUPE_RATE", "30/hour"),
        "parcours-messages": os.getenv("THROTTLE_PARCOURS_MESSAGES_RATE", "60/hour"),
        "salons-creation": os.getenv("THROTTLE_SALONS_CREATION_RATE", "20/day"),
        "salons-invitation": os.getenv("THROTTLE_SALONS_INVITATION_RATE", "60/hour"),
        "salons-jeton": os.getenv("THROTTLE_SALONS_JETON_RATE", "30/min"),
        "salons-moderation": os.getenv("THROTTLE_SALONS_MODERATION_RATE", "120/min"),
    },
}

# Salons de prière 2.0 (INN-12) : serveur LiveKit auto-hébergé (SFU WebRTC + TURN). Secrets hors dépôt.
# Ancienne interface d'administration (Django Templates) : retirée, ses pages redirigent vers la console.
# ANCIENNE_INTERFACE=1 la rétablit temporairement (retour arrière sans redéploiement).
ANCIENNE_INTERFACE = env_bool("ANCIENNE_INTERFACE", False)

LIVEKIT_URL = os.getenv("LIVEKIT_URL", "")  # wss://salons.exemple.org
LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY", "")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET", "")

# Administration React (PWA servie sous /console/, build Vite dans console-web/dist)
CONSOLE_DIST_DIR = Path(os.getenv("CONSOLE_DIST_DIR", BASE_DIR / "console-web" / "dist"))
# Portail communautaire public (PWA servie sous /portail/, build Vite dans portail-web/dist)
PORTAIL_DIST_DIR = Path(os.getenv("PORTAIL_DIST_DIR", BASE_DIR / "portail-web" / "dist"))
# Comptes staff sans rôle RBAC : accès transitoire équivalent à l'ancien back-office.
# Passer à False une fois les rôles attribués (seuls les rôles feront foi).
RBAC_LEGACY_STAFF_FALLBACK = env_bool("RBAC_LEGACY_STAFF_FALLBACK", True)
REST_AUTH = {
    "USE_JWT": True,
    "JWT_AUTH_COOKIE": None,  # pas de cookie JWT en mobile
    "JWT_AUTH_REFRESH_COOKIE": None,
    # Le refresh token doit figurer dans la réponse JSON : l'app mobile n'utilise pas de cookie.
    # (Défaut dj-rest-auth : True → refresh vide → session perdue à l'expiration de l'access token.)
    "JWT_AUTH_HTTPONLY": False,
    "PASSWORD_RESET_USE_SITES_DOMAIN": True,
    "PASSWORD_RESET_CONFIRM_URL": "auth/password/reset/confirm/{uid}/{token}/",

    "USER_DETAILS_SERIALIZER": "api.serializers.CustomUserDetailsSerializer",
    'REGISTER_SERIALIZER': 'api.serializers.CustomRegisterSerializer',

}
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env_int("JWT_ACCESS_MIN", 60)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env_int("JWT_REFRESH_DAYS", 7)),
    "AUTH_HEADER_TYPES": ("Bearer",),
    # Un changement / une réinitialisation de mot de passe invalide tous les jetons déjà émis (empreinte du mot de
    # passe dans le jeton). Au déploiement, les jetons émis avant ce réglage sont refusés : reconnexion unique.
    "CHECK_REVOKE_TOKEN": env_bool("JWT_CHECK_REVOKE_TOKEN", True),
}

CORS_ALLOW_CREDENTIALS = True

# ALLOWED_HOSTS: pas de schéma ici !
# ALLOWED_HOSTS = _split_csv_env("ALLOWED_HOSTS")
# ex .env : ALLOWED_HOSTS=administration.abmci.com,abmci.com,127.0.0.1,localhost

# CORS/CSRF: schéma requis
CORS_ALLOWED_ORIGINS = [_with_scheme(o) for o in _split_csv_env("CORS_ALLOWED_ORIGINS")]
CSRF_TRUSTED_ORIGINS = [_with_scheme(o) for o in _split_csv_env("CSRF_TRUSTED_ORIGINS")]

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
# Fichiers privés (CV des candidats) : jamais servis par /media/, uniquement par des vues contrôlant les droits
PRIVATE_MEDIA_ROOT = Path(os.getenv("PRIVATE_MEDIA_ROOT", BASE_DIR / "private_media"))

SITE_ORIGIN = "https://administration.abmci.com"
# Liens d'application Android vérifiés (/.well-known/assetlinks.json) : empreinte SHA-256 du certificat Play
ANDROID_PACKAGE_NAME = "com.allianceconnect.app"
ANDROID_CERT_SHA256 = os.getenv("ANDROID_CERT_SHA256", "")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.environ.get("EMAIL_HOST", default="")
EMAIL_PORT = env_int("EMAIL_PORT", 25)
# EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS")
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", default="")

# Django expects SECONDS (ints), not timedelta:
SESSION_COOKIE_AGE = env_int("SESSION_COOKIE_AGE", 60 * 60 * 24 * 30)  # 30 days
CSRF_COOKIE_AGE = env_int("CSRF_COOKIE_AGE", 60 * 60 * 24 * 7)  # 7 days

# Password reset (Django expects seconds)
PASSWORD_RESET_TIMEOUT = env_int("PASSWORD_RESET_TIMEOUT", 60 * 60 * 24 * 3)  # 3 days

# Security (ints, not timedeltas)
SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", 31536000)  # 1 year

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
ACCOUNT_FORMS = {
    "signup": "fidele.form.FideleSignupForm",
    "login": "fidele.form.FideleLoginForm",
}

LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "account_login"

# Réglages allauth ≥ 65.5 (remplacent ACCOUNT_AUTHENTICATION_METHOD / ACCOUNT_EMAIL_REQUIRED / ACCOUNT_USERNAME_REQUIRED) :
# connexion par e-mail, inscription sans nom d'utilisateur (généré automatiquement).
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
# ACCOUNT_EMAIL_VERIFICATION = "mandatory"  # ou "optional"
ACCOUNT_UNIQUE_EMAIL = True
# Sans cette ligne, l'objet commence par le nom du Site Django (« [example.com] » par défaut).
ACCOUNT_EMAIL_SUBJECT_PREFIX = "[Alliance Connect] "

CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap4"
CRISPY_TEMPLATE_PACK = "bootstrap4"

CHANNEL_LAYERS = {
    "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
}
# Plusieurs processus ASGI (recette de charge, staging) : cache et couche de canaux partagés dans Redis.
# La production les configure déjà (settings/prod.py) ; ici seulement si les variables sont fournies.
if os.getenv("CACHE_REDIS_URL"):
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache",
                          "LOCATION": os.getenv("CACHE_REDIS_URL"), "KEY_PREFIX": "abmci", "TIMEOUT": 300}}
if os.getenv("CHANNELS_REDIS_URL"):
    CHANNEL_LAYERS = {"default": {"BACKEND": "channels_redis.core.RedisChannelLayer",
                                  "CONFIG": {"hosts": [os.getenv("CHANNELS_REDIS_URL")], "capacity": 1500}}}
# Live Bible : accès base hors du thread unique de Channels (les actions de salons différents ne s'attendent plus).
# Les tests transactionnels le remettent à True (même connexion que le test).
LIVE_BIBLE_THREAD_SENSITIVE = env_bool("LIVE_BIBLE_THREAD_SENSITIVE", False)
LIVE_BIBLE_DB_THREADS = int(os.getenv("LIVE_BIBLE_DB_THREADS", "4"))

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_COOKIE_SECURE = env_bool("CSRF_COOKIE_SECURE", True)
SESSION_COOKIE_SECURE = env_bool("SESSION_COOKIE_SECURE", True)

# ====== ORANGE SMS ======
ORANGE_TOKEN_URL = os.environ.get("ORANGE_TOKEN_URL", default="https://api.orange.com/oauth/v3/token")
ORANGE_SMS_URL = os.environ.get("ORANGE_SMS_URL", default="https://api.orange.com/smsmessaging/v1/outbound/{}/requests")
ORANGE_SMS_CLIENT_ID = os.environ.get("ORANGE_SMS_CLIENT_ID", default="")
ORANGE_SMS_CLIENT_SECRET = os.environ.get("ORANGE_SMS_CLIENT_SECRET", default="")
ORANGE_SMS_SENDER = os.environ.get("ORANGE_SMS_SENDER", default="")  # ex: tel:+225734201

# ====== META WhatsApp Cloud API ======
META_WA_API_VERSION = os.environ.get("META_WA_API_VERSION", default="v20.0")
META_WA_BASE_URL = os.environ.get("META_WA_BASE_URL", default="https://graph.facebook.com")
META_WA_PHONE_NUMBER_ID = os.environ.get("META_WA_PHONE_NUMBER_ID", default="")
META_WA_ACCESS_TOKEN = os.environ.get("META_WA_ACCESS_TOKEN", default="")

# Logging minimal (override prod)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

# Noms de tâches = noms enregistrés par Celery (les anciens « abmci.task_push.* » et « problems.tasks.* »
# n'existaient pas : ces entrées ne s'exécutaient jamais). Le push du verset du jour est assuré par
# send_daily_vod ; l'ancienne entrée push_vod_daily (doublon) est retirée.
CELERY_BEAT_SCHEDULE = {
    # Stories expirées depuis plus de 7 jours : fichiers et lignes supprimés (03:30)
    # Rappels des rendez-vous pastoraux confirmés (veille et heure précédente)
    # Salons de prière : rappels J-1, H-1, 15 min, 5 min et début (idempotents)
    "rappels-salons-priere": {
        "task": "spiritualite.tasks.rappels_salons",
        "schedule": crontab(minute="*"),
    },
    "rappels-rendez-vous-pastoraux": {
        "task": "pastorale.tasks.envoyer_rappels",
        "schedule": crontab(minute="*/15"),
    },
    # Rappels du parcours spirituel (lecture du jour, à l'heure choisie) et des salons de prière
    "rappels-vie-spirituelle": {
        "task": "spiritualite.tasks.envoyer_rappels",
        "schedule": crontab(minute="*/15"),
    },
    # Rappels des missions de bénévolat (veille)
    "ia-purge-conversations": {
        "task": "ia.tasks.purger_conversations",
        "schedule": crontab(hour=3, minute=10),
    },
    "quiz-du-jour": {
        "task": "quiz.tasks.preparer_quiz_du_jour",
        "schedule": crontab(hour=0, minute=5),
    },
    "quiz-podiums": {
        "task": "quiz.tasks.badges_podium",
        "schedule": crontab(hour=0, minute=20),
    },
    "rappels-benevolat": {
        "task": "benevolat.tasks.envoyer_rappels",
        "schedule": crontab(minute=0),
    },
    # Billetterie : libération des réservations expirées, rapprochement quotidien avec Paystack
    "billetterie-expirations": {
        "task": "billetterie.tasks.expirer_reservations",
        "schedule": crontab(minute="*/5"),
    },
    "billetterie-rapprochement": {
        "task": "billetterie.tasks.rapprocher",
        "schedule": crontab(minute=40, hour=2),
    },
    "purger-stories-expirees": {
        "task": "communaute.tasks.purger_stories_expirees",
        "schedule": crontab(hour=3, minute=30),
    },
    # Génère le verset du jour de chaque église (aucun producteur n'était planifié : verset figé)
    "update-daily-verses-0600": {
        "task": "abmci.tasks.update_daily_verses_for_all_eglisess",
        "schedule": crontab(minute=10, hour=0),  # Parole du jour prête dès le début de la journée
    },
    # Vision spirituelle : lancement officiel des thèmes (fil + notification, une fois), Parole du jour nationale,
    # notification à l'heure choisie par chacun (06:00 par défaut, pas de 15 minutes, dédupliquée)
    "vision-lancement-themes": {
        "task": "vision.tasks.lancer_themes",
        "schedule": crontab(minute=5),
    },
    "vision-generation-parole": {
        "task": "vision.tasks.generer_paroles",
        "schedule": crontab(minute=7, hour=0),
    },
    # Présence intelligente : annulation des rappels des pointages fermés (une seule fois par personne)
    "presence-suivi": {
        "task": "event.tasks.suivre_presences",
        "schedule": crontab(minute="*/5"),
    },
    # Invitations et mobilisation : envois échus (invitations, relances, rappels, e-mails) et remerciements
    "invitations-cycle": {
        "task": "invitations.tasks.cycle",
        "schedule": crontab(minute="*/5"),
    },
    "vision-notification-parole": {
        "task": "vision.tasks.notifier_paroles",
        "schedule": crontab(minute="*/15"),
    },
    "remind-stale-problems-daily": {
        "task": "abmci.tasks.remind_stale_problems",
        "schedule": crontab(minute=0, hour=8),  # 1 rappel par jour (un rappel horaire spammerait les assignés)
        "args": (),  # ou fixe 48
    },
    "send-daily-vod-0730": {
        "task": "abmci.tasks.send_daily_vod",
        "schedule": crontab(minute=0, hour=6),  # 06:00 : applications sans heure personnelle

    },
}

# Intelligence artificielle (lots 09-10). Sans identifiants, les fonctions IA sont simplement indisponibles.
# Fournisseur : anthropic (API Claude, clé ANTHROPIC_API_KEY), aws (Claude Platform on AWS), bedrock (Amazon Bedrock),
# google_cloud, vertex ou foundry : leurs identifiants sont lus par le SDK dans l'environnement (AWS_REGION, etc.).
IA_FOURNISSEUR = os.getenv("IA_FOURNISSEUR", "anthropic")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
# Modèle par défaut (surchargé par fonction dans la console). Bedrock : identifiant préfixé « anthropic. ».
IA_MODELE = os.getenv("IA_MODELE", "claude-opus-5-5")
IA_QUOTAS = {  # appels par personne et par jour (surchargés dans la console)
    "assistant": int(os.getenv("IA_QUOTA_ASSISTANT", "30")),
    "copilote": int(os.getenv("IA_QUOTA_COPILOTE", "60")),
}
# Plafond global de dépense estimée par mois civil (USD) : au-delà, plus aucun appel n'est envoyé.
IA_BUDGET_MENSUEL_USD = float(os.getenv("IA_BUDGET_MENSUEL_USD", "50"))
IA_CONSERVATION_JOURS = int(os.getenv("IA_CONSERVATION_JOURS", "90"))  # conversations de l'assistant
# Tarifs (USD par million de jetons) pour l'estimation des coûts et le plafond ; un modèle absent est compté au
# tarif connu le plus élevé. Surcharge possible : IA_TARIFS_JSON='{"modele": {"entree": …, "sortie": …}}'.
IA_TARIFS = {
    "claude-opus-5-5": {"entree": 4.0, "sortie": 20.0, "cache_lu": 0.20, "cache_ecrit": 5.0},
    "claude-sonnet-5-5": {"entree": 2.0, "sortie": 10.0, "cache_lu": 0.10, "cache_ecrit": 2.5},
    **json.loads(os.getenv("IA_TARIFS_JSON", "{}")),
}
# Numéros d'urgence (Côte d'Ivoire) rappelés par l'assistant en cas de détresse (modifiables dans la console)
IA_URGENCES = os.getenv("IA_URGENCES", "SAMU : 185 · Sapeurs-pompiers : 180 · Police secours : 170")
# Transcription automatique audio (prédications) : « aucun » ou « whisper_http » (service compatible
# /v1/audio/transcriptions, auto-hébergé de préférence) ; clé facultative.
IA_TRANSCRIPTION_FOURNISSEUR = os.getenv("IA_TRANSCRIPTION_FOURNISSEUR", "aucun")
IA_TRANSCRIPTION_URL = os.getenv("IA_TRANSCRIPTION_URL", "")
IA_TRANSCRIPTION_CLE = os.getenv("IA_TRANSCRIPTION_CLE", "")
IA_TRANSCRIPTION_MODELE = os.getenv("IA_TRANSCRIPTION_MODELE", "whisper-1")

PAYSTACK_SECRET_KEY = os.getenv('PAYSTACK_SECRET_KEY')
# settings.py
PAYSTACK_PUBLIC_KEY = 'pk_live_xxx'
PAYSTACK_BASE_URL = 'https://api.paystack.co'
PAYSTACK_ALLOWED_CURRENCIES = {"XOF", "NGN"}  # adapte
SITE_URL = os.environ.get("SITE_URL", "https://administration.abmci.com/api")  # pour callback web
# Origine publique des liens d'e-mail, QR et pass (invitations) ; vide : déduite de SITE_URL
URL_PUBLIQUE = os.environ.get("URL_PUBLIQUE", "")
PAYSTACK_IPS_WHITELIST = {
    # Optionnel: adresses IP Paystack (si tu sécurises par IP à l’ELB/Nginx)
}
TINYMCE_DEFAULT_CONFIG = {
    "height": 400,
    "menubar": False,
    "plugins": "link lists table code image",
    "toolbar": "undo redo | styles | bold italic underline | "
               "alignleft aligncenter alignright | bullist numlist | "
               "link image table | code",
    "block_formats": "Paragraph=p; Heading 2=h2; Heading 3=h3",
    "cleanup_on_startup": True,
    "convert_urls": False,  # garde tes URLs inchangées (utile en Docker/proxy)
}
# Option A — chemin vers le fichier de service account (recommandé en local/Docker)
# FIREBASE_SERVICE_ACCOUNT_PATH = os.environ.get("FIREBASE_SERVICE_ACCOUNT_PATH")  # ex: /run/secrets/firebase.json

# Option B — contenu JSON du service account en variable d'env (recommandé en prod PaaS)
# FIREBASE_SERVICE_ACCOUNT_JSON = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON")  # base64 du JSON

# _FIREBASE_SERVICE_ACCOUNT_JSON = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON")
# FIREBASE_SERVICE_ACCOUNT_DICT = json.loads(_FIREBASE_SERVICE_ACCOUNT_JSON) if _FIREBASE_SERVICE_ACCOUNT_JSON else None

FIREBASE_SERVICE_ACCOUNT_PATH = os.getenv("FIREBASE_SERVICE_ACCOUNT_PATH")  # optionnel
FIREBASE_SERVICE_ACCOUNT_JSON = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON")  # base64 OU JSON brut
FIREBASE_SERVICE_ACCOUNT_DICT = None


# « Connais ton Église » (INN-31) : domaines autorisés dans les liens des contenus institutionnels
CONNAIS_EGLISE_DOMAINES = ("abmci.com", "alexandreamazou.com", "youtube.com", "youtu.be", "facebook.com",
                           "instagram.com", "wa.me", "whatsapp.com")

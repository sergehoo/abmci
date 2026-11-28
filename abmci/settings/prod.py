# abmci/settings/prod.py
from .base import *
SECRET_KEY = os.environ.get("SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = ["localhost","administration.abmci.com", "127.0.0.1", "10.0.2.2"]
# Staging / domaines additionnels (ex. EXTRA_ALLOWED_HOSTS=staging.abmci.com) : aucun changement pour la production
ALLOWED_HOSTS += [h.strip() for h in os.getenv("EXTRA_ALLOWED_HOSTS", "").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [*globals().get("CSRF_TRUSTED_ORIGINS", []),
                        *[f"https://{h.strip()}" for h in os.getenv("EXTRA_ALLOWED_HOSTS", "").split(",") if h.strip()]]

# Postgres recommandé en prod
DATABASES = {
  "default": {
    "ENGINE": "django.contrib.gis.db.backends.postgis",
    "NAME": os.environ.get("DB_NAME"),
    "USER": os.environ.get("DB_USER"),
    "PASSWORD": os.environ.get("DB_PASSWORD"),
    "HOST": os.environ.get("DB_HOST"),
    "PORT": os.environ.get("DB_PORT", "5432"),
        # ASGI : un thread par requête concurrente, donc pas de connexion persistante par défaut (elles s'accumulaient
        # jusqu'à « too many clients ») ; mutualiser plutôt avec PgBouncer. Réglable, vérifiée avant usage.
        "CONN_MAX_AGE": int(os.environ.get("DB_CONN_MAX_AGE", "0")),
        "CONN_HEALTH_CHECKS": True,
  }
}

CSRF_COOKIE_SECURE = True
SESSION_COOKIE_SECURE = True

# Static files : éventuellement via WhiteNoise/CDN
# STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "[{levelname}] {asctime} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
}


SECURE_SSL_REDIRECT = True
SECURE_REDIRECT_EXEMPT = [r"^healthz$", r"^healthz/profond$"]  # sondes HTTP internes (sinon 301 = faux positif)
SECURE_HSTS_SECONDS = 31536000         # 1 an
SECURE_HSTS_INCLUDE_SUBDOMAINS = True  # uniquement si tous les sous-domaines sont HTTPS
SECURE_HSTS_PRELOAD = True             # si tu soumets au preload HSTS

CELERY_BROKER_URL = os.getenv("REDIS_URL", "redis://abmciredis:6379/0")
CELERY_RESULT_BACKEND = os.getenv("REDIS_URL", "redis://abmciredis:6379/0")

# Cache partagé (Redis, base 1) : les limitations de débit (connexion, inscription, scan…) comptent par client pour
# toute l'application. Avec le cache mémoire par défaut, chaque worker Gunicorn avait ses compteurs, remis à zéro
# à chaque recyclage (--max-requests 600) : la protection contre le bourrage d'identifiants était inopérante.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": os.getenv("CACHE_REDIS_URL", "redis://abmciredis:6379/1"),
        "KEY_PREFIX": "abmci",
        "TIMEOUT": 300,
    }
}

CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE

# Messagerie temps réel : plusieurs workers Uvicorn → couche de canaux partagée par Redis
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [os.getenv("CHANNELS_REDIS_URL", "redis://abmciredis:6379/2")], "capacity": 1500},
    }
}

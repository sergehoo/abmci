from django.contrib.staticfiles.apps import StaticFilesConfig


class StaticFilesSansSecrets(StaticFilesConfig):
    """collectstatic ignore les fichiers secrets déposés par erreur dans static/ (ex. clé de compte de service
    Firebase) : STATIC_ROOT est servi publiquement sous /static/."""
    ignore_patterns = [*StaticFilesConfig.ignore_patterns, "*firebase*.json", "*service-account*.json",
                       "*serviceAccount*.json", "*.pem", "*.key", "*.p12", ".env*", "*.dump", "*.sql"]

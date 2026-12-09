from django.apps import AppConfig


class InvitationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "invitations"
    verbose_name = "Invitations et mobilisation"

    def ready(self):
        from . import signaux  # noqa: F401 — modification, publication et suppression des événements

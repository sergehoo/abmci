from django.apps import AppConfig


class AllianceIdConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "alliance_id"
    verbose_name = "Alliance ID"

    def ready(self):
        from . import signals  # noqa: F401

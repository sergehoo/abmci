from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import AllianceId, numero_pour


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def creer_alliance_id(sender, instance, created, **kwargs):
    """Chaque compte (fidèle ou non) reçoit son Alliance ID dès sa création."""
    if created:
        AllianceId.objects.get_or_create(user=instance, defaults={"numero": numero_pour(instance.pk)})

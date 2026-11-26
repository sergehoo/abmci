"""Tâches planifiées du réseau social."""
from datetime import timedelta

from celery import shared_task
from django.utils import timezone


@shared_task
def purger_stories_expirees(jours=7):
    """Supprime (fichiers compris) les stories expirées depuis plus de `jours` jours — sauf celles visées par un
    signalement encore ouvert, conservées le temps de la modération."""
    from .models import Signalement, Story
    limite = timezone.now() - timedelta(days=jours)
    qs = Story.objects.filter(expire_le__lt=limite).exclude(signalements__statut=Signalement.Statut.OUVERT)
    n = 0
    for s in qs.iterator():
        if s.image:
            s.image.delete(save=False)
        s.delete()
        n += 1
    return n

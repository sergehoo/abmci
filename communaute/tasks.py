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


@shared_task(ignore_result=True, soft_time_limit=40, time_limit=60)
def recuperer_apercu(cle):
    """Métadonnées d'un lien publié (oEmbed / Open Graph), protégées contre la SSRF (voir communaute.apercus)."""
    from .apercus import actualiser
    actualiser(cle)


@shared_task(ignore_result=True)
def apercus_publications(jours=365, limite=2000):
    """Rattrapage : aperçus des liens des publications existantes (planifie les récupérations manquantes)."""
    from .apercus import apercus_pour
    from .models import Publication
    textes = list(Publication.objects.filter(created_at__gte=timezone.now() - timedelta(days=jours), texte__icontains="http")
                  .values_list("texte", flat=True)[:limite])
    for i in range(0, len(textes), 50):
        apercus_pour(textes[i:i + 50])
    return len(textes)

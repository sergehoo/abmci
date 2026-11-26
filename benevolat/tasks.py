"""Rappel la veille d'une mission (bénévoles inscrits ou confirmés)."""
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from .api import notifier
from .models import Engagement


@shared_task
def envoyer_rappels():
    maintenant = timezone.now()
    n = 0
    for e in (Engagement.objects.filter(statut__in=[Engagement.Statut.INSCRIT, Engagement.Statut.CONFIRME],
                                        rappel_envoye=False, mission__annulee=False,
                                        mission__debut__gte=maintenant, mission__debut__lte=maintenant + timedelta(hours=24))
              .select_related("mission")):
        Engagement.objects.filter(pk=e.pk).update(rappel_envoye=True)
        notifier({e.user_id}, f"Rappel : {e.mission.titre}",
                 f"Mission le {timezone.localtime(e.mission.debut):%d/%m à %H:%M}" + (f" — {e.mission.lieu}" if e.mission.lieu else ""),
                 {"mission_id": str(e.mission_id)})
        n += 1
    return n

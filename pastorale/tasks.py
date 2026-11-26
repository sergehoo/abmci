"""Rappels des rendez-vous confirmés : la veille et une heure avant (tâche Celery toutes les 15 min)."""
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from .models import RendezVous
from .services import notifier, quand


@shared_task
def envoyer_rappels():
    maintenant = timezone.now()
    envoyes = 0
    fenetres = (("rappel_veille", timedelta(hours=23), timedelta(hours=24, minutes=15), "demain"),
                ("rappel_heure", timedelta(minutes=45), timedelta(minutes=75), "dans une heure"))
    for champ, de, a, libelle in fenetres:
        qs = (RendezVous.objects.filter(statut=RendezVous.Statut.CONFIRME, debut__gte=maintenant + de,
                                        debut__lte=maintenant + a, **{champ: False}).select_related("pasteur"))
        for r in qs:
            RendezVous.objects.filter(pk=r.pk).update(**{champ: True})
            notifier({r.demandeur_id, r.pasteur_id}, f"Rappel : rendez-vous {libelle}",
                     f"Rendez-vous pastoral {quand(r.debut)} ({r.get_mode_display().lower()}).", r)
            envoyes += 1
    return envoyes

"""Tâches planifiées de la présence intelligente (Africa/Abidjan)."""
from celery import shared_task


@shared_task
def suivre_presences():
    from .presence import suivre
    return suivre()

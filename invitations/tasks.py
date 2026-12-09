"""Tâches Celery : envois échus (toutes les 5 min et à la demande) et remerciements après l'événement."""
from celery import shared_task


@shared_task(ignore_result=True)
def traiter_envois():
    from .envoi import traiter
    total = {"envoyes": 0, "ignores": 0, "reportes": 0, "echecs": 0}
    for _ in range(20):  # par lots de 1 000, sans monopoliser le travailleur
        bilan = traiter()
        for k, v in bilan.items():
            total[k] += v
        if sum(bilan.values()) < 1000:
            break
    return total


@shared_task(ignore_result=True)
def cycle():
    from .services import planifier_remerciements
    planifier_remerciements()
    return traiter_envois()

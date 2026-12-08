"""Tâches planifiées (Africa/Abidjan) : lancement officiel des thèmes, génération et notification de la Parole du jour."""
from celery import shared_task
from django.utils import timezone


@shared_task
def lancer_themes():
    """Lance (fil + notification, une seule fois) les thèmes validés dont la période a commencé."""
    from .services import a_lancer, lancer
    return sum(1 for t in a_lancer().values_list("pk", flat=True) if lancer(t))


@shared_task
def generer_paroles():
    """Parole du jour nationale et de chaque assemblée (historique et ancien verset du jour par assemblée)."""
    from .moteur import parole, synchroniser_eglises
    from .services import vider_cache
    jour = timezone.localdate()
    parole(jour)
    n = synchroniser_eglises(jour)
    vider_cache()
    return n


@shared_task
def notifier_paroles():
    from .services import notifier_paroles as notifier
    return notifier()

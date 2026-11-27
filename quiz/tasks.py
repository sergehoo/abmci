from celery import shared_task

from . import services


@shared_task
def preparer_quiz_du_jour():
    return bool(services.quiz_du_jour())


@shared_task
def badges_podium():
    return services.podiums_de_la_veille()

from celery import shared_task

from . import services


@shared_task
def expirer_reservations():
    return services.expirer_reservations()


@shared_task
def rapprocher():
    return services.rapprocher()

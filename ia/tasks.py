from celery import shared_task

from . import api


@shared_task
def purger_conversations():
    return api.purger()

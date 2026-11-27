from celery import shared_task

from . import api


@shared_task
def purger_conversations():
    return api.purger()


@shared_task
def analyser_predication(analyse_id, user_id=None):
    from django.contrib.auth import get_user_model

    from .predications import analyser
    return analyser(analyse_id, get_user_model().objects.filter(pk=user_id).first())


@shared_task
def traduire_predication(traduction_id, user_id=None):
    from django.contrib.auth import get_user_model

    from .predications import traduire
    return traduire(traduction_id, get_user_model().objects.filter(pk=user_id).first())


@shared_task
def transcrire_predication(media_id, user_id=None):
    from django.contrib.auth import get_user_model

    from mediatheque.models import Media

    from .transcription import transcrire
    media = Media.objects.filter(pk=media_id).first()
    return transcrire(media, get_user_model().objects.filter(pk=user_id).first()) if media else False

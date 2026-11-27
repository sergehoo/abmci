"""Notification in-app + push envoyée après validation de la transaction ; jamais bloquante."""
import logging

from django.db import transaction

logger = logging.getLogger(__name__)


def notifier_apres_commit(user_ids, type_, titre, corps, data=None):
    ids = {i for i in user_ids if i}
    if not ids:
        return

    def envoyer():
        try:
            from abmci.services.notifications import push_inapp_notification
            push_inapp_notification(ids, type=type_, title=titre, body=corps, data={"type": type_, **(data or {})})
        except Exception:
            logger.exception("Notification %s non envoyée", type_)

    transaction.on_commit(envoyer)

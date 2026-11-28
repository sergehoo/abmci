"""Rappels : lecture du jour à l'heure choisie (une fois par jour, si elle n'est pas déjà lue) et salons de
prière (moins de 20 minutes avant le début, pour les inscrits)."""
import logging
from datetime import timedelta

from celery import shared_task
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import InscriptionPlan, InscriptionSalon

logger = logging.getLogger(__name__)


def _notifier(ids, titre, corps, data):
    def envoyer():
        try:
            from abmci.services.notifications import push_inapp_notification
            push_inapp_notification(ids, type=data["type"], title=titre, body=corps, data=data)
        except Exception:
            logger.exception("Rappel non envoyé (%s)", data)
    transaction.on_commit(envoyer)


@shared_task
def envoyer_rappels():
    maintenant = timezone.localtime()
    aujourd_hui = maintenant.date()
    envoyes = 0
    for insc in (InscriptionPlan.objects.filter(active=True, plan__publie=True, heure_rappel__isnull=False,
                                                heure_rappel__lte=maintenant.time(), debut__lte=aujourd_hui)
                 .filter(Q(plan__publication_le__isnull=True) | Q(plan__publication_le__lte=timezone.now()))
                 .exclude(dernier_rappel=aujourd_hui).select_related("plan")):
        InscriptionPlan.objects.filter(pk=insc.pk).update(dernier_rappel=aujourd_hui)
        numero = (aujourd_hui - insc.debut).days + 1
        j = insc.plan.jours.filter(numero=numero).first()
        if j is None or insc.jours_lus.filter(numero=numero).exists():
            continue  # plan terminé ou lecture déjà faite
        _notifier({insc.user_id}, f"Lecture du jour — {insc.plan.titre}", j.libelle,
                  {"type": "PARCOURS", "plan": insc.plan.slug, "jour": str(numero)})
        envoyes += 1
    for insc in (InscriptionSalon.objects.filter(rappel_envoye=False, salon__annule=False,
                                                 salon__debut__gte=timezone.now(),
                                                 salon__debut__lte=timezone.now() + timedelta(minutes=20))
                 .select_related("salon")):
        InscriptionSalon.objects.filter(pk=insc.pk).update(rappel_envoye=True)
        _notifier({insc.user_id}, f"Salon de prière : {insc.salon.titre}",
                  f"Commence à {timezone.localtime(insc.salon.debut):%H:%M} — le lien est disponible.",
                  {"type": "SALON_PRIERE", "salon_id": str(insc.salon_id)})
        envoyes += 1
    return envoyes

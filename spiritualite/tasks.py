"""Rappels : lecture du jour à l'heure choisie (une fois par jour, si elle n'est pas déjà lue) et salons de
prière (J-1, H-1, 15 min, 5 min et début, pour les participants ; idempotents)."""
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
    return envoyes + rappels_salons()


# Rappels des salons : (code, début de la fenêtre avant l'heure, fin de la fenêtre). Une seule notification par
# fenêtre et par personne (codes mémorisés atomiquement) ; une fenêtre déjà passée n'est jamais rattrapée.
FENETRES_SALON = [
    ("J-1", timedelta(hours=24), timedelta(hours=12)),
    ("H-1", timedelta(hours=1), timedelta(minutes=15)),
    ("15", timedelta(minutes=15), timedelta(minutes=5)),
    ("5", timedelta(minutes=5), timedelta()),
    ("debut", timedelta(), timedelta(minutes=-10)),
]
TEXTES_SALON = {"J-1": "Rappel : le {j} à {h}", "H-1": "Dans une heure ({h})", "15": "Dans 15 minutes ({h}) — la salle ouvre",
                "5": "Dans 5 minutes ({h})", "debut": "Le salon commence maintenant"}


@shared_task
def rappels_salons():
    from .models import SalonPriere
    maintenant = timezone.now()
    envoyes = 0
    salons = SalonPriere.objects.filter(annule=False, debut__gte=maintenant - timedelta(minutes=10),
                                        debut__lte=maintenant + timedelta(hours=24)).exclude(statut="termine")
    for s in salons:
        code = next((c for c, avant, apres in FENETRES_SALON if s.debut - avant <= maintenant < s.debut - apres), None)
        if code is None:
            continue
        for insc in s.inscriptions.filter(statut__in=["inscrit", "accepte"], exclu=False, rappel_actif=True):
            with transaction.atomic():
                verrou = InscriptionSalon.objects.select_for_update().get(pk=insc.pk)
                if code in (verrou.rappels or []):
                    continue
                verrou.rappels = [*(verrou.rappels or []), code]
                verrou.rappel_envoye = True
                verrou.save(update_fields=["rappels", "rappel_envoye"])
                _notifier({insc.user_id}, f"Salon de prière : {s.titre}",
                          TEXTES_SALON[code].format(h=f"{timezone.localtime(s.debut):%H:%M}", j=f"{timezone.localtime(s.debut):%d/%m}"),
                          {"type": "SALON_PRIERE", "salon_id": str(s.pk), "action": f"rappel_{code}"})
            envoyes += 1
    return envoyes


@shared_task
def annoncer_salon(salon_id):
    """Notification de publication d'un salon annoncé par la console à toute sa portée (par lots)."""
    from django.contrib.auth import get_user_model
    from .models import SalonPriere
    s = SalonPriere.objects.filter(pk=salon_id, annule=False, annonce=True).first()
    if s is None:
        return 0
    users = get_user_model().objects.filter(is_active=True)
    if s.visibilite == SalonPriere.Visibilite.ASSEMBLEE:
        users = users.filter(fidele__eglise_id=s.eglise_id)
    elif s.visibilite == SalonPriere.Visibilite.GROUPE:
        users = users.filter(adhesions_groupes__groupe_id=s.groupe_id, adhesions_groupes__statut="actif")
    elif s.visibilite == SalonPriere.Visibilite.PRIVE:
        return 0
    ids = list(users.values_list("pk", flat=True).distinct())
    for i in range(0, len(ids), 500):
        _notifier(set(ids[i:i + 500]), f"Salon de prière : {s.titre}",
                  f"{timezone.localtime(s.debut):%d/%m à %H:%M} — inscrivez-vous pour recevoir le rappel.",
                  {"type": "SALON_PRIERE", "salon_id": str(s.pk), "action": "publication"})
    return len(ids)

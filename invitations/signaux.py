"""Événement modifié, publié ou supprimé ; e-mail vérifié (rattachement des invitations d'un invité externe)."""
import logging

from django.db import transaction
from django.db.models.signals import post_save, pre_delete, pre_save
from django.dispatch import receiver

from event.models import Evenement

logger = logging.getLogger(__name__)
SUIVIS = ("date_debut", "date_fin", "lieu")


@receiver(pre_save, sender=Evenement)
def memoriser(sender, instance, **kwargs):
    if instance.pk:
        instance._avant_invitations = Evenement.objects.filter(pk=instance.pk).values(*SUIVIS, "public").first()


@receiver(post_save, sender=Evenement)
def apres_modification(sender, instance, created, **kwargs):
    avant = getattr(instance, "_avant_invitations", None)
    if created or not avant:
        return
    from . import services
    changements = [c for c in SUIVIS if avant[c] != getattr(instance, c)]
    if changements:
        transaction.on_commit(lambda: services.sur_modification(instance, changements))
    if not avant["public"] and instance.public:
        def publier():
            services.sur_publication(instance)
            for enfant in instance.children.all():
                services.sur_publication(enfant)
        transaction.on_commit(publier)


@receiver(pre_delete, sender=Evenement)
def avant_suppression(sender, instance, **kwargs):
    """Les invitations disparaissent avec l'événement : les invités notifiés (hors déclinés) sont prévenus."""
    from .models import Invitation
    from .spirituel import date_fr, organisateur
    invitations = (Invitation.objects.filter(evenement=instance, envoyee_le__isnull=False)
                   .exclude(statut__in=[Invitation.Statut.DECLINEE, Invitation.Statut.ANNULEE])
                   .select_related("campagne", "fidele", "externe"))
    if not invitations:
        return
    titre = f"Annulé · {instance.titre}"
    membres, externes = [], []
    for inv in invitations:
        corps = f"{organisateur(inv.campagne)} vous informe que l'événement du {date_fr(instance.date_debut)} est annulé."
        if inv.fidele_id:
            membres.append((inv.fidele.user_id, titre, corps, instance.pk))
        elif not inv.externe.desinscrit_le:
            externes.append((inv.externe.email, inv.externe.prenom, titre, corps))

    def prevenir():
        from .courriel import envoyer_annulation_simple
        from .envoi import envoyer_annulation_directe
        envoyer_annulation_directe(membres)
        envoyer_annulation_simple(externes)
    transaction.on_commit(prevenir)


try:
    from allauth.account.signals import email_confirmed

    @receiver(email_confirmed)
    def rattacher_apres_verification(request, email_address, **kwargs):
        try:
            from .services import rattacher
            rattacher(email_address.user)
        except Exception:
            logger.exception("Rattachement des invitations non effectué")
except ImportError:  # pragma: no cover
    pass

"""Transfert d'un fidèle vers une autre assemblée : règle métier unique (ancien back-office et console)."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

from .models import Fidele, TransferHistory

logger = logging.getLogger(__name__)


def emails_responsables(eglise):
    # Eglise n'a pas de relation « responsables » : on cible les fidèles de l'église ayant le rôle PASTEUR
    if eglise is None:
        return []
    return list(Fidele.objects.filter(eglise=eglise, roles__code="PASTEUR")
                .exclude(user__email="").values_list("user__email", flat=True).distinct())


def notifier_transfert(fidele, ancienne_eglise, nouvelle_eglise, motif):
    from_email = getattr(settings, "DEFAULT_FROM_EMAIL", None) or None
    envois = [(e, f"Transfert de {fidele}", f"{fidele} a été transféré à {nouvelle_eglise}. Motif: {motif}")
              for e in emails_responsables(ancienne_eglise)]
    envois += [(e, f"Nouveau fidèle transféré: {fidele}",
                f"{fidele} a été transféré dans votre église. Motif: {motif}")
               for e in emails_responsables(nouvelle_eglise)]
    if fidele.user.email:
        envois.append((fidele.user.email, f"Votre transfert à {nouvelle_eglise}",
                       f"Vous avez été transféré à {nouvelle_eglise}. Motif: {motif}"))
    for destinataire, sujet, message in envois:
        try:
            send_mail(subject=sujet, message=message, from_email=from_email, recipient_list=[destinataire],
                      fail_silently=True)
        except Exception:  # adresse invalide, expéditeur non configuré… : le transfert reste valide
            logger.exception("Notification de transfert non envoyée (fidèle #%s)", fidele.pk)


def transferer_fidele(fidele, nouvelle_eglise, motif, par):
    """Enregistre l'historique, change l'assemblée et prévient les responsables (après validation)."""
    ancienne_eglise = fidele.eglise
    with transaction.atomic():
        historique = TransferHistory.objects.create(fidele=fidele, ancienne_eglise=ancienne_eglise,
                                                    nouvelle_eglise=nouvelle_eglise, effectue_par=par, motif=motif)
        fidele.eglise = nouvelle_eglise
        fidele._history_user = par
        fidele.save()
        transaction.on_commit(lambda: notifier_transfert(fidele, ancienne_eglise, nouvelle_eglise, motif))
    return historique

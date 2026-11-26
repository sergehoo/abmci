"""Témoignages d'exaucement (INN-09) : l'auteur d'une demande la marque exaucée et peut témoigner ;
ceux qui ont prié pour elle en sont informés (titre seulement, jamais le témoignage dans la notification)."""
import logging

from django.db import transaction
from django.utils import timezone

from .models import PrayerLike

logger = logging.getLogger(__name__)
TEMOIGNAGE_MAX = 3000


def marquer_exaucee(demande, temoignage=""):
    premiere_fois = not demande.exaucee
    demande.exaucee = True
    demande.exaucee_le = demande.exaucee_le or timezone.now()
    demande.temoignage = (temoignage or "").strip()[:TEMOIGNAGE_MAX]
    demande.save(update_fields=["exaucee", "exaucee_le", "temoignage", "updated_at"])
    if not premiere_fois:
        return
    ids = set(PrayerLike.objects.filter(prayer=demande).exclude(user_id=demande.user_id)
              .values_list("user_id", flat=True))

    def prevenir():
        try:
            from abmci.services.notifications import push_inapp_notification
            push_inapp_notification(ids, type="PRAYER_ANSWERED", title="Une prière exaucée 🙏",
                                    body=demande.title[:120], data={"type": "prayer", "prayer_id": str(demande.pk)})
        except Exception:
            logger.exception("Notification d'exaucement non envoyée (#%s)", demande.pk)

    if ids:
        transaction.on_commit(prevenir)

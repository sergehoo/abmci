"""Diffusion temps réel (WebSocket via Channels) et notifications push de la messagerie."""
import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db.models import Q

from communaute.models import Adhesion, Blocage

logger = logging.getLogger(__name__)


def groupe_utilisateur(user_id):
    return f"messagerie_{user_id}"


def diffuser(user_ids, donnees):
    """Envoie un évènement aux appareils connectés des utilisateurs (sans effet s'ils sont hors ligne)."""
    layer = get_channel_layer()
    if layer is None:
        return
    for uid in set(user_ids):
        try:
            async_to_sync(layer.group_send)(groupe_utilisateur(uid), {"type": "evenement", "data": donnees})
        except Exception:  # couche indisponible : le client se resynchronise (rafraîchissement / push)
            logger.exception("Diffusion temps réel impossible (utilisateur #%s)", uid)


def notifier(destinataires, expediteur_nom, conversation_id, titre_conversation=""):
    """Push FCM sans le contenu du message (rien d'intime sur l'écran verrouillé)."""
    try:
        from abmci.notifications.fcm import send_to_topic
    except Exception:
        return
    titre = f"{expediteur_nom} — {titre_conversation}" if titre_conversation else expediteur_nom
    for uid in set(destinataires):
        try:
            send_to_topic(f"user_{uid}", titre, "Nouveau message", {"type": "MESSAGE", "conversation": str(conversation_id)},
                          ttl_seconds=86400)
        except Exception:
            logger.exception("Push de message non envoyé (utilisateur #%s)", uid)


def bloque_entre(a_id, b_id):
    return Blocage.objects.filter(Q(bloqueur_id=a_id, bloque_id=b_id) | Q(bloqueur_id=b_id, bloque_id=a_id)).exists()


def peut_contacter(auteur, cible):
    """Contact direct permis : pas de blocage, et même assemblée ou un groupe en commun."""
    if auteur.pk == cible.pk or not cible.is_active or bloque_entre(auteur.pk, cible.pk):
        return False
    fa, fb = getattr(auteur, "fidele", None), getattr(cible, "fidele", None)
    if fa and fb and fa.eglise_id and fa.eglise_id == fb.eglise_id:
        return True
    mes_groupes = Adhesion.objects.filter(user=auteur, statut=Adhesion.Statut.ACTIF).values("groupe_id")
    return Adhesion.objects.filter(user=cible, statut=Adhesion.Statut.ACTIF, groupe_id__in=mes_groupes).exists()

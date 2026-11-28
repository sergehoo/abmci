"""WebSocket de la messagerie : `wss://…/ws/messagerie/`.

Le jeton JWT est envoyé dans le premier message ({"type": "auth", "token": "…"}) et non dans l'URL
(les URL finissent dans les journaux des proxys). Le portail web envoie à la place un ticket signé de 60 s
({"type": "auth", "ticket": "…"}, délivré à la session par /api/v2/portail/messagerie/ticket/).
Sans authentification valide sous 10 s : fermeture 4401.
Le serveur pousse ensuite les évènements de l'utilisateur : message, lecture, suppression."""
import asyncio

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .services import groupe_utilisateur

DELAI_AUTH = 10


def jeton_toujours_valide(jeton, user):
    """Même contrôle que l'API REST : un jeton émis avant un changement de mot de passe est refusé."""
    from rest_framework_simplejwt.settings import api_settings
    from rest_framework_simplejwt.utils import get_md5_hash_password
    if not api_settings.CHECK_REVOKE_TOKEN:
        return True
    return jeton.get(api_settings.REVOKE_TOKEN_CLAIM) == get_md5_hash_password(user.password)


class MessagerieConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.user_id = None
        await self.accept()
        self._garde = asyncio.ensure_future(self._expiration())

    async def _expiration(self):
        await asyncio.sleep(DELAI_AUTH)
        if self.user_id is None:
            await self.close(code=4401)

    async def disconnect(self, code):
        if getattr(self, "_garde", None):
            self._garde.cancel()
        if self.user_id is not None:
            await self.channel_layer.group_discard(groupe_utilisateur(self.user_id), self.channel_name)

    async def receive_json(self, content, **kwargs):
        if content.get("type") == "auth" and self.user_id is None:
            user_id = await self._authentifier(content.get("token"), content.get("ticket"))
            if user_id is None:
                await self.close(code=4401)
                return
            self.user_id = user_id
            await self.channel_layer.group_add(groupe_utilisateur(user_id), self.channel_name)
            await self.send_json({"type": "pret"})
        elif content.get("type") == "ping":
            await self.send_json({"type": "pong"})

    async def evenement(self, event):
        await self.send_json(event["data"])

    @database_sync_to_async
    def _authentifier(self, token, ticket=None):
        from django.contrib.auth import get_user_model
        from rest_framework_simplejwt.exceptions import TokenError
        from rest_framework_simplejwt.tokens import AccessToken

        from rbac.services import flags_for
        if isinstance(ticket, str) and ticket:
            from portail.membre import utilisateur_du_ticket
            user_id = utilisateur_du_ticket(ticket)
            if user_id is None:
                return None
        elif isinstance(token, str) and token:
            try:
                jeton = AccessToken(token)
                user_id = jeton["user_id"]
            except (TokenError, KeyError):
                return None
        else:
            return None
        user = get_user_model().objects.filter(pk=user_id, is_active=True).first()
        if user is None or not flags_for(user).get("messagerie"):
            return None
        if token and not ticket and not jeton_toujours_valide(jeton, user):
            return None
        return user.pk

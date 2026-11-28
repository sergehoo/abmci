"""Salle intégrée des salons de prière (INN-12) : LiveKit (SFU WebRTC auto-hébergé, TURN intégré).

Django ne fait que délivrer des jetons d'accès **temporaires** (JWT HS256 signés avec le secret de l'API LiveKit,
au format attendu par le serveur), appeler l'API d'administration des salles (Twirp, jeton administrateur à
durée courte) et vérifier les webhooks signés. Aucun SDK serveur, aucun secret côté client.

Configuration (variables d'environnement, jamais dans le dépôt) : LIVEKIT_URL (wss://…), LIVEKIT_API_KEY,
LIVEKIT_API_SECRET. Sans elles, les salles intégrées sont indisponibles (503) et les salons à lien externe
continuent de fonctionner."""
import base64
import hashlib
import json
import time
import urllib.error
import urllib.request

import jwt
from django.conf import settings

DUREE_JETON = 10 * 60  # le jeton sert seulement à rejoindre la salle
DUREE_ADMIN = 60


class ServiceIndisponible(Exception):
    pass


def configure():
    return bool(getattr(settings, "LIVEKIT_URL", "") and getattr(settings, "LIVEKIT_API_KEY", "")
                and getattr(settings, "LIVEKIT_API_SECRET", ""))


def identite(user):
    """Identifiant dans la salle : jamais l'e-mail ni le nom d'utilisateur."""
    return f"u{user.pk}"


def utilisateur_de(identity):
    try:
        return int(str(identity)[1:]) if str(identity).startswith("u") else None
    except ValueError:
        return None


def _signer(claims):
    return jwt.encode(claims, settings.LIVEKIT_API_SECRET, algorithm="HS256")


def jeton_acces(*, user, nom, salle, sources, publier_donnees=True, metadata=None, duree=DUREE_JETON):
    """Jeton d'entrée dans une salle : `sources` ⊂ {microphone, camera, screen_share, screen_share_audio}."""
    maintenant = int(time.time())
    return _signer({
        "iss": settings.LIVEKIT_API_KEY, "sub": identite(user), "name": nom[:80],
        "nbf": maintenant - 5, "exp": maintenant + duree,
        "metadata": json.dumps(metadata or {}, separators=(",", ":")),
        "video": {"roomJoin": True, "room": salle, "canSubscribe": True, "canPublish": bool(sources),
                  "canPublishSources": sorted(sources), "canPublishData": publier_donnees,
                  "canUpdateOwnMetadata": True},
    })


def _jeton_admin(salle):
    maintenant = int(time.time())
    return _signer({"iss": settings.LIVEKIT_API_KEY, "nbf": maintenant - 5, "exp": maintenant + DUREE_ADMIN,
                    "video": {"roomAdmin": True, "room": salle, "roomList": True, "roomCreate": True}})


def _http(url):
    return url.replace("wss://", "https://", 1).replace("ws://", "http://", 1).rstrip("/")


def service(methode, salle, corps):
    """Appel de l'API RoomService (MutePublishedTrack, RemoveParticipant, UpdateParticipant, DeleteRoom…)."""
    if not configure():
        raise ServiceIndisponible("Salle intégrée non configurée.")
    requete = urllib.request.Request(
        f"{_http(settings.LIVEKIT_URL)}/twirp/livekit.RoomService/{methode}", method="POST",
        data=json.dumps(corps).encode(), headers={"Authorization": f"Bearer {_jeton_admin(salle)}",
                                                  "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(requete, timeout=5) as r:
            brut = r.read()
            return json.loads(brut) if brut else {}
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise ServiceIndisponible(f"Serveur de salle injoignable ({e.__class__.__name__}).") from e


def pistes(salle, identity):
    """Pistes publiées par un participant : {source: sid}."""
    p = service("GetParticipant", salle, {"room": salle, "identity": identity})
    return {str(t.get("source", "")).upper(): t.get("sid") for t in p.get("tracks", [])}


def couper(salle, identity, source):
    """Coupe (sans jamais pouvoir le rallumer) le micro ou la caméra d'un participant."""
    sid = pistes(salle, identity).get(source)
    if sid:
        service("MutePublishedTrack", salle, {"room": salle, "identity": identity, "track_sid": sid, "muted": True})
    return bool(sid)


def permissions(salle, identity, sources, publier_donnees=True, metadata=None):
    """Met à jour ce que le participant *peut* publier ; il reste seul à décider d'ouvrir son micro.
    `metadata` (rôle, photo) : mise à jour visible immédiatement par tous les participants."""
    corps = {"room": salle, "identity": identity, "permission": {
        "can_subscribe": True, "can_publish": bool(sources), "can_publish_data": publier_donnees,
        "can_publish_sources": [s.upper() for s in sources]}}
    if metadata is not None:
        corps["metadata"] = json.dumps(metadata, separators=(",", ":"))
    service("UpdateParticipant", salle, corps)


def retirer(salle, identity):
    service("RemoveParticipant", salle, {"room": salle, "identity": identity})


def fermer(salle):
    service("DeleteRoom", salle, {"room": salle})


def verifier_webhook(corps, authorization):
    """Webhook LiveKit : en-tête Authorization = JWT signé (secret de l'API) portant le SHA-256 du corps."""
    if not configure() or not authorization:
        return None
    jeton = authorization.split(" ", 1)[1] if authorization.lower().startswith("bearer ") else authorization
    try:
        claims = jwt.decode(jeton, settings.LIVEKIT_API_SECRET, algorithms=["HS256"], issuer=settings.LIVEKIT_API_KEY,
                            options={"require": ["iss", "exp"]}, leeway=30)
    except jwt.PyJWTError:
        return None
    attendu = base64.b64encode(hashlib.sha256(corps).digest()).decode()
    if claims.get("sha256") != attendu:
        return None
    try:
        return json.loads(corps)
    except ValueError:
        return None

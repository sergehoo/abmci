"""Live Bible collaborative dans les salons de prière (INN-12 + INN-32) : `wss://…/ws/salons/<id>/bible/`.

L'organisateur pilote la Bible de tous (édition, livre, chapitre, versets, défilement, surlignage, comparaison,
audio) ou **confie la lecture** à un participant (qui accepte ou refuse) ; un seul lecteur à la fois ; l'organisateur
reprend la main quand il veut ; si le lecteur se déconnecte, la lecture revient automatiquement à l'organisateur.
Les participants suivent ou lisent librement chez eux puis se resynchronisent ; ils peuvent proposer un passage.

On synchronise des **références** (jamais des pixels) : chaque position porte sa correspondance dans toutes les
éditions publiées (numérotations différentes). État par salon dans le cache partagé (Redis en production),
versionné ; instantané complet à la connexion et à la reconnexion. Permissions vérifiées côté serveur,
cloisonnement par salon, limitation de débit par connexion, journal des délégations. Aucun enregistrement audio.

Authentification (premier message, comme la messagerie) : {"type": "auth", "token"|"ticket"|"projection": "…"} ;
le lien de projection donne un accès en lecture seule sans compte, limité dans le temps."""
import asyncio
import json
import logging
import time
from contextlib import contextmanager
from functools import lru_cache

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

DELAI_AUTH = 10
TAILLE_MAX = 4096
RAFALE, FENETRE = 30, 10.0  # 30 messages par tranche de 10 s et par connexion
MAX_PROPOSITIONS = 30
PILOTAGE = {"naviguer", "surligner", "defiler", "comparer", "audio"}
# Pilotage : seules les clés modifiées sont diffusées (« delta » versionné) ; le reste reçoit l'état complet
DELTAS = {"naviguer": ("position", "surlignes", "defilement"), "surligner": ("surlignes",), "defiler": ("defilement",),
          "comparer": ("comparer",), "audio": ("audio",)}
ANIMATION = {"confier", "reprendre", "preparer", "retenir", "ecarter"}


def groupe(pk):
    return f"salon_bible_{pk}"


def _cle(pk):
    return f"salon_bible:{pk}:etat"


def _cle_presents(pk):
    return f"salon_bible:{pk}:presents"


_EXECUTEUR = None


def _executeur():
    """Threads dédiés et bornés (LIVE_BIBLE_DB_THREADS par processus) : les actions de salons différents avancent en
    parallèle sans multiplier les connexions PostgreSQL persistantes (≈ workers × (1 + threads))."""
    global _EXECUTEUR
    if _EXECUTEUR is None:
        from concurrent.futures import ThreadPoolExecutor
        _EXECUTEUR = ThreadPoolExecutor(max_workers=getattr(settings, "LIVE_BIBLE_DB_THREADS", 4), thread_name_prefix="live-bible")
    return _EXECUTEUR


def _bd(fonction):
    """Accès base asynchrone ; hors du thread unique de Channels sauf réglage contraire (tests transactionnels)."""
    if getattr(settings, "LIVE_BIBLE_THREAD_SENSITIVE", True):
        return database_sync_to_async(fonction)
    return database_sync_to_async(fonction, thread_sensitive=False, executor=_executeur())


@contextmanager
def verrou(pk, delai=2.0):
    """Exclusion mutuelle par salon (lecture-modification-écriture de l'état), valable entre processus :
    `cache.add` est atomique (SET NX dans Redis). Lève TimeoutError si le salon reste verrouillé."""
    cle, fin = f"salon_bible:{pk}:verrou", time.monotonic() + delai
    while not cache.add(cle, 1, 5):
        if time.monotonic() > fin:
            raise TimeoutError
        time.sleep(0.005)
    try:
        yield
    finally:
        cache.delete(cle)


def _encoder(message):
    """Diffusion : message encodé une seule fois pour tous les destinataires (champs de filtrage à part)."""
    filtre = {k: message[k] for k in ("type", "uid", "cible") if k in message}
    return {"type": "diffusion", "data": filtre, "texte": json.dumps(message, ensure_ascii=False, separators=(",", ":")),
            "t": time.time()}


def etat_initial(s):
    return {"v": 0, "organisateur": s.organisateur_id, "lecteur": s.organisateur_id, "demande": None,
            "position": None, "surlignes": [], "comparer": [], "audio": {"etat": "pause", "verset": None, "vitesse": 1.0},
            "defilement": None, "propositions": []}


def lire_etat(s):
    return cache.get(_cle(s.pk)) or etat_initial(s)


def ecrire_etat(pk, etat):
    etat["v"] = int(etat.get("v", 0)) + 1
    cache.set(_cle(pk), etat, 24 * 3600)
    return etat


_EDITIONS = (0.0, None)  # mémoire du processus (60 s) devant le cache partagé (5 min)


def editions_publiees():
    """Codes des éditions publiées (consultés à chaque navigation : mémoire du processus puis cache partagé)."""
    global _EDITIONS
    if time.monotonic() - _EDITIONS[0] < 60 and _EDITIONS[1] is not None:
        return _EDITIONS[1]
    codes = cache.get("salon_bible:editions")
    if codes is None:
        from bible.services import editions_disponibles
        codes = list(editions_disponibles().values_list("code", flat=True))
        cache.set("salon_bible:editions", codes, 300)
    _EDITIONS = (time.monotonic(), codes)
    return codes


@lru_cache(maxsize=4096)
def _references(livre, chapitre, verset, editions):
    from bible.correspondances import depuis_reference
    return tuple((code, (list(r) if (r := depuis_reference(code, livre, chapitre, verset)) else None)) for code in editions)


def references(livre, chapitre, verset):
    """Position dans chaque édition publiée : {code: [chapitre, verset] | None} (mémorisée par processus)."""
    return {code: (list(r) if r else None) for code, r in _references(livre, chapitre, verset, tuple(editions_publiees()))}


def position_valide(p):
    """Référence vérifiée : édition publiée, livre et chapitre existants ; convertie en toutes éditions."""
    from bible.correspondances import vers_reference
    from bible.livres import PAR_CODE
    if not isinstance(p, dict):
        return None
    version, livre = str(p.get("version", ""))[:16], str(p.get("livre", "")).upper()[:3]
    try:
        chapitre, verset = int(p.get("chapitre")), int(p.get("verset") or 1)
        fin = int(p["fin"]) if p.get("fin") else None
    except (TypeError, ValueError):
        return None
    if livre not in PAR_CODE or version not in editions_publiees() or not 1 <= chapitre <= 150 or not 1 <= verset <= 200:
        return None
    ref = vers_reference(version, livre, chapitre, verset) or (chapitre, verset)
    return {"version": version, "livre": livre, "chapitre": chapitre, "verset": verset,
            "fin": fin if fin and verset <= fin <= 200 else None, "reference": list(ref),
            "references": references(livre, *ref)}


def _incrementer_presence(pk, uid, delta):
    with verrou(pk):
        presents = cache.get(_cle_presents(pk)) or {}
        presents[str(uid)] = max(0, presents.get(str(uid), 0) + delta)
        if not presents[str(uid)]:
            presents.pop(str(uid))
        cache.set(_cle_presents(pk), presents, 24 * 3600)
        return presents


def _diffuser_sync(pk, message):
    from asgiref.sync import async_to_sync
    from channels.layers import get_channel_layer
    couche = get_channel_layer()
    if couche is not None:
        async_to_sync(couche.group_send)(groupe(pk), _encoder(message))


def exclure_du_direct(pk, uid):
    """Appelé par la modération : ferme la Live Bible du membre exclu et lui retire la lecture."""
    from .models import SalonPriere
    s = SalonPriere.objects.filter(pk=pk).first()
    if s is None:
        return
    with verrou(pk):
        etat = lire_etat(s)
        if etat.get("lecteur") == uid:
            etat["lecteur"], etat["lecteur_nom"] = s.organisateur_id, None
            etat = ecrire_etat(pk, etat)
    _diffuser_sync(pk, {"type": "exclusion", "uid": uid})
    _diffuser_sync(pk, {"type": "etat", **etat})


def participant_parti(pk, uid):
    """Le lecteur a quitté la salle audio et la Live Bible : la lecture revient à l'organisateur."""
    from .models import SalonPriere
    s = SalonPriere.objects.filter(pk=pk).first()
    if s is None:
        return
    with verrou(pk):
        etat = lire_etat(s)
        if not (etat.get("lecteur") == uid and uid != s.organisateur_id and str(uid) not in (cache.get(_cle_presents(pk)) or {})):
            return
        etat["lecteur"], etat["lecteur_nom"] = s.organisateur_id, None
        etat = ecrire_etat(pk, etat)
    _diffuser_sync(pk, {"type": "etat", **etat})


class LiveBibleConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.pk = int(self.scope["url_route"]["kwargs"]["pk"])
        self.uid = None
        self.lecture_seule = False
        self.pret = False
        self.horodatages = []
        await self.accept()
        self._garde = asyncio.ensure_future(self._expiration())

    async def _expiration(self):
        await asyncio.sleep(DELAI_AUTH)
        if not self.pret:
            await self.close(code=4401)

    async def disconnect(self, code):
        if getattr(self, "_garde", None):
            self._garde.cancel()
        if self.pret:
            await self.channel_layer.group_discard(groupe(self.pk), self.channel_name)
            if self.uid is not None:
                await self._depart()

    async def receive(self, text_data=None, bytes_data=None, **kwargs):
        if bytes_data is not None or text_data is None or len(text_data) > TAILLE_MAX:
            await self.send_json({"type": "erreur", "message": "Message refusé."})
            return
        maintenant = time.monotonic()
        self.horodatages = [t for t in self.horodatages if maintenant - t < FENETRE] + [maintenant]
        if len(self.horodatages) > RAFALE:
            await self.send_json({"type": "erreur", "message": "Trop de messages : patientez quelques secondes."})
            return
        try:
            contenu = json.loads(text_data)
        except ValueError:
            return
        if isinstance(contenu, dict):
            await self.receive_json(contenu)

    async def receive_json(self, m, **kwargs):
        t = m.get("type")
        if not self.pret:
            if t == "auth":
                await self._authentifier(m)
            return
        if t == "ping":
            await self.send_json({"type": "pong"})
            return
        if t == "synchroniser":
            await self.send_json(await _bd(self._instantane)())
            return
        if self.lecture_seule:
            return
        reponse = await self._action(t, m)
        if reponse:
            await self.send_json(reponse)

    async def diffusion(self, event):
        data = event["data"]
        if data.get("type") == "exclusion":
            if self.uid is not None and data.get("uid") == self.uid:
                await self.send_json({"type": "exclu"})
                await self.close(code=4403)
            return
        if data.get("type") == "demande_lecture" and data.get("cible") != self.uid:
            return  # proposition de lecture : seulement pour la personne visée
        retard = time.time() - event.get("t", time.time())
        if retard > 1.0:  # mesure de charge : file de diffusion en retard (couche de canaux ou boucle saturée)
            logger.warning("Live Bible diffusion tardive salon=%s retard=%.0f ms", self.pk, retard * 1000)
        await self.send(text_data=event.get("texte") or json.dumps(data))

    async def _authentifier(self, m):
        acces = await _bd(self._acces)(m.get("token"), m.get("ticket"), m.get("projection"))
        if acces is None:
            await self.close(code=4401)
            return
        self.uid, self.lecture_seule, self.animateur, self.organisateur_id = acces
        self.pret = True
        await self.channel_layer.group_add(groupe(self.pk), self.channel_name)
        if self.uid is not None:
            await _bd(_incrementer_presence)(self.pk, self.uid, 1)
        await self.send_json(await _bd(self._instantane)())

    def _acces(self, token, ticket, projection):
        from .models import SalonPriere
        if isinstance(projection, str) and projection:
            from .salons import salon_de_projection
            s = salon_de_projection(projection)
            return (None, True, False, s.organisateur_id) if s and s.pk == self.pk else None
        from messagerie.consumers import jeton_toujours_valide
        from django.contrib.auth import get_user_model
        from rbac.services import flags_for
        user = None
        if isinstance(ticket, str) and ticket:
            from portail.membre import utilisateur_du_ticket
            uid = utilisateur_du_ticket(ticket)
            user = get_user_model().objects.filter(pk=uid, is_active=True).first() if uid else None
        elif isinstance(token, str) and token:
            from rest_framework_simplejwt.exceptions import TokenError
            from rest_framework_simplejwt.tokens import AccessToken
            try:
                jeton = AccessToken(token)
                user = get_user_model().objects.filter(pk=jeton["user_id"], is_active=True).first()
                if user and not jeton_toujours_valide(jeton, user):
                    user = None
            except (TokenError, KeyError):
                user = None
        if user is None or not flags_for(user).get("salons_priere"):
            return None
        s = SalonPriere.objects.filter(pk=self.pk, annule=False).first()
        if s is None:
            return None
        animateur = s.est_animateur(user)
        insc = s.inscriptions.filter(user=user).first()
        if insc and insc.exclu:
            return None
        if not animateur and not (insc and insc.participe):
            return None  # réservé aux participants du salon (cloisonnement)
        return user.pk, False, animateur, s.organisateur_id

    def _instantane(self):
        from .models import SalonPriere
        s = SalonPriere.objects.get(pk=self.pk)
        etat = lire_etat(s)
        from .salons import nom
        from django.contrib.auth import get_user_model
        lecteur = None if etat.get("lecteur_nom") else get_user_model().objects.filter(pk=etat.get("lecteur")).first()
        carnet = [{"id": n.pk, "auteur": nom(n.auteur), "reference": n.reference, "texte": n.texte,
                   "date": n.created_at.isoformat()} for n in s.carnet.select_related("auteur").order_by("-created_at")[:50]]
        return {"type": "etat", **etat, "lecteur_nom": etat.get("lecteur_nom") or (nom(lecteur) if lecteur else None),
                "preparation": s.preparation, "carnet": list(reversed(carnet)),
                "moi": {"uid": self.uid, "lecture_seule": self.lecture_seule, "animateur": getattr(self, "animateur", False),
                        "peut_piloter": self.uid is not None and etat.get("lecteur") == self.uid}}

    async def _diffuser(self, message):
        await self.channel_layer.group_send(groupe(self.pk), _encoder(message))

    async def _action(self, t, m):
        debut = time.monotonic()
        try:
            resultat = await _bd(self._appliquer_verrouille)(t, m)
        except TimeoutError:
            resultat = {"erreur": "Salon occupé : réessayez."}
        duree_action = time.monotonic() - debut
        if resultat is None:
            return None
        if "erreur" in resultat:
            return {"type": "erreur", "message": resultat["erreur"]}
        for message in resultat.get("diffuser", []):
            await self._diffuser(message)
        if time.monotonic() - debut > 0.25:  # mesure de charge : action ou diffusion lente
            logger.warning("Live Bible lente salon=%s action=%s appliquer=%.0f ms total=%.0f ms",
                           self.pk, t, duree_action * 1000, (time.monotonic() - debut) * 1000)
        return resultat.get("reponse")

    def _appliquer_verrouille(self, t, m):
        with verrou(self.pk):
            return self._appliquer(t, m)

    def _appliquer(self, t, m):
        from django.contrib.auth import get_user_model

        from .models import EvenementSalon, NoteCarnetSalon, SalonPriere
        from .salons import nom
        etat = cache.get(_cle(self.pk)) if t in PILOTAGE else None
        if etat is not None:  # pilotage courant : aucune requête en base
            if etat.get("lecteur") != self.uid:
                return {"erreur": "Seul le lecteur en cours pilote la Bible."}
            s = None
        else:
            s = SalonPriere.objects.only("pk", "organisateur_id", "preparation").get(pk=self.pk)
            etat = lire_etat(s)
        if t in PILOTAGE and etat.get("lecteur") != self.uid:
            return {"erreur": "Seul le lecteur en cours pilote la Bible."}
        if t in ANIMATION and not (s.organisateur_id == self.uid or s.moderateurs.filter(pk=self.uid).exists()):
            return {"erreur": "Réservé à l'organisateur et aux co-organisateurs."}
        mon_nom = nom(get_user_model().objects.filter(pk=self.uid).first()) if t in ("confier", "proposer", "carnet") else ""
        if t == "naviguer":
            position = position_valide(m.get("position"))
            if position is None:
                return {"erreur": "Passage invalide ou édition indisponible."}
            etat.update(position=position, surlignes=[], defilement=position["verset"])
        elif t == "surligner":
            etat["surlignes"] = sorted({int(v) for v in (m.get("versets") or []) if str(v).isdigit() and 0 < int(v) <= 200})[:50]
        elif t == "defiler":
            v = m.get("verset")
            etat["defilement"] = int(v) if str(v).isdigit() and 0 < int(v) <= 200 else None
        elif t == "comparer":
            codes = set(editions_publiees())
            etat["comparer"] = [c for c in (m.get("versions") or []) if c in codes][:3]
        elif t == "audio":
            a = m.get("audio") or {}
            v = a.get("verset")
            try:
                vitesse = min(max(float(a.get("vitesse", 1.0)), 0.5), 2.0)
            except (TypeError, ValueError):
                vitesse = 1.0
            etat["audio"] = {"etat": "lecture" if a.get("etat") == "lecture" else "pause",
                             "verset": int(v) if str(v).isdigit() else None, "vitesse": vitesse}
        elif t == "confier":
            try:
                cible = int(m.get("cible"))
            except (TypeError, ValueError):
                return {"erreur": "Participant invalide."}
            insc = s.inscriptions.filter(user_id=cible, exclu=False).select_related("user").first()
            if insc is None or not insc.participe or str(cible) not in (cache.get(_cle_presents(self.pk)) or {}):
                return {"erreur": "Ce participant n'est pas connecté au salon."}
            etat["demande"] = {"cible": cible, "nom": nom(insc.user)}
            EvenementSalon.objects.create(salon=s, type="bible_confier", acteur_id=self.uid, cible_id=cible)
            return {"diffuser": [{"type": "demande_lecture", "cible": cible, "par": mon_nom},
                                 {"type": "etat", **ecrire_etat(self.pk, etat)}]}
        elif t in ("accepter_lecture", "refuser_lecture"):
            demande = etat.get("demande") or {}
            if demande.get("cible") != self.uid:
                return {"erreur": "Aucune demande de lecture en attente."}
            etat["demande"] = None
            if t == "accepter_lecture":
                etat["lecteur"], etat["lecteur_nom"] = self.uid, demande.get("nom")
            EvenementSalon.objects.create(salon=s, type=f"bible_{t}", acteur_id=self.uid)
        elif t == "reprendre":
            etat.update(lecteur=self.uid, demande=None, lecteur_nom=nom(get_user_model().objects.filter(pk=self.uid).first()))
            EvenementSalon.objects.create(salon=s, type="bible_reprendre", acteur_id=self.uid)
        elif t == "proposer":
            position = position_valide(m.get("position"))
            if position is None:
                return {"erreur": "Passage invalide."}
            proposition = {"id": f"{int(time.time() * 1000)}-{self.uid}", "uid": self.uid, "auteur": mon_nom,
                           "position": position, "note": str(m.get("note") or "")[:200]}
            etat["propositions"] = (etat.get("propositions") or [])[-(MAX_PROPOSITIONS - 1):] + [proposition]
        elif t in ("retenir", "ecarter"):
            ident = m.get("id")
            proposition = next((p for p in etat.get("propositions") or [] if p["id"] == ident), None)
            etat["propositions"] = [p for p in etat.get("propositions") or [] if p["id"] != ident]
            if t == "retenir" and proposition:
                s.preparation = (s.preparation or [])[-49:] + [{**proposition["position"], "note": proposition["note"],
                                                                "propose_par": proposition["auteur"]}]
                s.save(update_fields=["preparation"])
        elif t == "preparer":
            liste = []
            for p in (m.get("preparation") or [])[:50]:
                position = position_valide(p)
                if position:
                    liste.append({**position, "note": str((p or {}).get("note") or "")[:200]})
            s.preparation = liste
            s.save(update_fields=["preparation"])
        elif t == "carnet":
            texte = str(m.get("texte") or "").strip()[:2000]
            position = position_valide(m.get("position")) if m.get("position") else None
            if not texte and not position:
                return {"erreur": "Note vide."}
            from connais_eglise.balisage import est_spam
            if est_spam(texte):
                return {"erreur": "Note refusée."}
            n = NoteCarnetSalon.objects.create(salon=s, auteur_id=self.uid, texte=texte, reference=position or {})
            return {"diffuser": [{"type": "carnet", "note": {"id": n.pk, "auteur": mon_nom, "reference": n.reference,
                                                             "texte": n.texte, "date": n.created_at.isoformat()}}]}
        else:
            return None
        etat = ecrire_etat(self.pk, etat)
        if t in DELTAS:
            return {"diffuser": [{"type": "etat", "v": etat["v"], **{k: etat.get(k) for k in DELTAS[t]}}]}
        message = {"type": "etat", **etat}
        if t in ("preparer", "retenir"):
            message["preparation"] = s.preparation
        return {"diffuser": [message]}

    async def _depart(self):
        presents = await _bd(_incrementer_presence)(self.pk, self.uid, -1)
        if str(self.uid) not in presents:
            await _bd(self._rendre_la_main)()

    def _rendre_la_main(self):
        from .models import SalonPriere
        s = SalonPriere.objects.filter(pk=self.pk).first()
        if s is None:
            return
        with verrou(self.pk):
            etat = lire_etat(s)
            changer = False
            if etat.get("lecteur") == self.uid and self.uid != s.organisateur_id:
                etat["lecteur"], etat["lecteur_nom"], changer = s.organisateur_id, None, True
            if (etat.get("demande") or {}).get("cible") == self.uid:
                etat["demande"], changer = None, True
            if changer:
                etat = ecrire_etat(self.pk, etat)
        if changer:
            _diffuser_sync(self.pk, {"type": "etat", **etat})

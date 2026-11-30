"""INN-12 Salon de prière 2.0 et Live Bible (INN-12 + INN-32) : organisation par tout membre, visibilités,
invitations sans énumération, protection des mineurs, jetons LiveKit temporaires (droits selon le rôle, aucune
activation à distance), modération, webhooks signés et idempotents, rappels J-1 → début idempotents, supervision
console, compatibilité de la liste ; Live Bible : pilotage vérifié, délégation de lecture, retour automatique,
propositions, projection en lecture seule, cloisonnement, limitation de débit."""
import base64
import hashlib
import json
import time
from datetime import date, timedelta
from unittest import mock

import jwt
from asgiref.sync import async_to_sync
from asgiref.testing import ApplicationCommunicator
from channels.routing import URLRouter
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken

from communaute.models import Adhesion, Groupe
from fidele.models import BibleVerse
from fidele.models import BibleVersion as Edition

from . import livekit
from .models import EvenementSalon, InscriptionSalon, SalonPriere
from .routing import websocket_urlpatterns
from .tasks import rappels_salons
from .tests import PUSH, Base

class WebsocketCommunicator(ApplicationCommunicator):
    """Client WebSocket de test minimal (channels.testing importe daphne, absent du serveur)."""

    def __init__(self, application, path):
        super().__init__(application, {"type": "websocket", "path": path, "query_string": b"", "headers": [],
                                        "subprotocols": []})

    async def connect(self, timeout=2):
        await self.send_input({"type": "websocket.connect"})
        r = await self.receive_output(timeout)
        return r["type"] == "websocket.accept", r.get("code")

    async def send_json_to(self, data):
        await self.send_input({"type": "websocket.receive", "text": json.dumps(data)})

    async def receive_json_from(self, timeout=2):
        r = await self.receive_output(timeout)
        assert r["type"] == "websocket.send", r
        return json.loads(r["text"])

    async def disconnect(self, code=1000, timeout=2):
        await self.send_input({"type": "websocket.disconnect", "code": code})
        await self.wait(timeout)


LK = dict(LIVEKIT_URL="wss://salons.test", LIVEKIT_API_KEY="cle-test", LIVEKIT_API_SECRET="secret-de-test-0123456789abcdef")


class SalonsBase(Base):
    def creer(self, u, **champs):
        corps = {"titre": "Intercession du soir", "visibilite": "prive", **champs}
        return self.jwt(u).post(reverse("spiritualite:salons"), corps, format="json")


class OrganisationTests(SalonsBase):
    @mock.patch(PUSH, return_value=(1, 0))
    def test_tout_membre_organise_invite_sans_enumeration(self, push):
        bintou, intrus = self.membre(), self.membre()
        bintou.email = "bintou@exemple.ci"
        bintou.save()
        with self.captureOnCommitCallbacks(execute=True):
            r = self.creer(self.awa, debut=(timezone.now() + timedelta(days=2)).isoformat(),
                           invites=["BINTOU@exemple.ci", "personne@nulle.part"], recurrence="hebdomadaire", occurrences=3)
        self.assertEqual(r.status_code, 201, r.content)
        d = r.json()
        self.assertEqual((d["mode"], d["occurrences"], d["animateur"], d["inscrit"]), ("integre", 3, True, True))
        self.assertEqual(SalonPriere.objects.filter(serie=d["serie"]).count(), 3)
        self.assertEqual(push.call_args.args[0], {bintou.pk})  # aucune trace de l'adresse inconnue
        # salon privé : visible des seuls invités
        self.assertNotIn(d["id"], [s["id"] for s in self.jwt(intrus).get(reverse("spiritualite:salons")).json()])
        invitation = next(s for s in self.jwt(bintou).get(reverse("spiritualite:salons")).json() if s["id"] == d["id"])
        self.assertEqual(invitation["mon_statut"], "invite")
        self.assertEqual(self.jwt(intrus).post(reverse("spiritualite:salon-inscription", args=[d["id"]])).status_code, 404)
        r = self.jwt(bintou).post(reverse("spiritualite:salon-reponse", args=[d["id"]]), {"accepter": True}, format="json")
        self.assertEqual(r.json()["mon_statut"], "accepte")
        self.assertEqual(self.jwt(bintou).patch(reverse("spiritualite:salon", args=[d["id"]]), {"titre": "x"},
                                                format="json").status_code, 403)

    def test_controles_creation_mineurs_spam_groupe(self):
        jeune = self.membre()
        jeune.fidele.birthdate = date.today() - timedelta(days=365 * 15)
        jeune.fidele.save()
        self.assertEqual(self.creer(jeune).status_code, 403)
        self.assertEqual(self.creer(self.awa, titre="Vente rolex replica").status_code, 400)
        g = Groupe.objects.create(nom="Jeunesse Cocody")
        self.assertEqual(self.creer(self.awa, visibilite="groupe", groupe=g.pk).status_code, 400)  # non membre
        Adhesion.objects.create(groupe=g, user=self.awa)
        membre_groupe, autre = self.membre(), self.membre()
        Adhesion.objects.create(groupe=g, user=membre_groupe)
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            sid = self.creer(self.awa, visibilite="groupe", groupe=g.pk).json()["id"]
        self.assertEqual(push.call_args.args[0], {membre_groupe.pk})
        self.assertIn(sid, [s["id"] for s in self.jwt(membre_groupe).get(reverse("spiritualite:salons")).json()])
        self.assertNotIn(sid, [s["id"] for s in self.jwt(autre).get(reverse("spiritualite:salons")).json()])

    def test_compatibilite_liste_application_publiee(self):
        externe = SalonPriere.objects.create(titre="Veillée", debut=timezone.now() + timedelta(minutes=5),
                                             lien_audio="https://meet.jit.si/veillee")
        integre = self.creer(self.awa, visibilite="tous").json()
        api = self.jwt(self.awa)
        api.post(reverse("spiritualite:salon-inscription", args=[externe.pk]))
        liste = {s["id"]: s for s in api.get(reverse("spiritualite:salons")).json()}
        cles = {"id", "titre", "sujets", "debut", "fin", "eglise", "visibilite", "moderateurs", "inscrits", "inscrit",
                "en_cours", "lien", "ouverture"}
        self.assertTrue(cles <= set(liste[externe.pk]))
        self.assertEqual(liste[externe.pk]["lien"], "https://meet.jit.si/veillee")
        self.assertTrue(liste[integre["id"]]["lien"].endswith(f"/portail/espace/salons/{integre['id']}"))


@override_settings(**LK)
class JetonEtModerationTests(SalonsBase):
    def test_jeton_temporaire_droits_selon_role(self):
        self.assertTrue(livekit.configure())
        s = self.creer(self.awa, visibilite="tous", video=True, partage_ecran=True, parole_libre=False).json()
        r = self.jwt(self.awa).post(reverse("spiritualite:salon-jeton", args=[s["id"]])).json()
        claims = jwt.decode(r["jeton"], LK["LIVEKIT_API_SECRET"], algorithms=["HS256"], issuer="cle-test")
        self.assertEqual((claims["sub"], claims["video"]["room"], r["role"], r["enregistrement"]),
                         (f"u{self.awa.pk}", r["salle"], "organisateur", False))
        self.assertEqual(json.loads(claims["metadata"]), {"role": "organisateur", "photo": ""})  # sans photo : initiales
        self.assertEqual(set(claims["video"]["canPublishSources"]), {"microphone", "camera", "screen_share", "screen_share_audio"})
        self.assertLessEqual(claims["exp"] - time.time(), 600)
        self.assertNotIn("roomAdmin", claims["video"])
        participant = self.membre()
        claims = jwt.decode(self.jwt(participant).post(reverse("spiritualite:salon-jeton", args=[s["id"]])).json()["jeton"],
                            LK["LIVEKIT_API_SECRET"], algorithms=["HS256"], issuer="cle-test")
        self.assertEqual(claims["video"]["canPublishSources"], ["camera"])  # parole donnée par l'organisateur
        mineur = self.membre()
        mineur.fidele.birthdate = date.today() - timedelta(days=365 * 14)
        mineur.fidele.save()
        claims = jwt.decode(self.jwt(mineur).post(reverse("spiritualite:salon-jeton", args=[s["id"]])).json()["jeton"],
                            LK["LIVEKIT_API_SECRET"], algorithms=["HS256"], issuer="cle-test")
        self.assertEqual(claims["video"]["canPublishSources"], [])  # ni caméra ni micro par défaut

    def test_fenetre_prive_capacite_et_service_absent(self):
        loin = self.creer(self.awa, visibilite="tous", debut=(timezone.now() + timedelta(hours=3)).isoformat()).json()
        self.assertEqual(self.jwt(self.membre()).post(reverse("spiritualite:salon-jeton", args=[loin["id"]])).status_code, 400)
        prive = self.creer(self.awa, capacite=2).json()
        self.assertEqual(self.jwt(self.membre()).post(reverse("spiritualite:salon-jeton", args=[prive["id"]])).status_code, 404)
        ouvert = self.creer(self.awa, visibilite="tous", capacite=2).json()
        InscriptionSalon.objects.filter(salon_id=ouvert["id"]).update(connecte_depuis=timezone.now())
        a, b = self.membre(), self.membre()
        self.jwt(a).post(reverse("spiritualite:salon-jeton", args=[ouvert["id"]]))
        InscriptionSalon.objects.filter(salon_id=ouvert["id"]).update(connecte_depuis=timezone.now())
        self.assertEqual(self.jwt(b).post(reverse("spiritualite:salon-jeton", args=[ouvert["id"]])).status_code, 409)
        with override_settings(LIVEKIT_URL=""):
            self.assertEqual(self.jwt(self.awa).post(reverse("spiritualite:salon-jeton", args=[ouvert["id"]])).status_code, 503)

    def test_moderation_sans_activation_a_distance(self):
        s = self.creer(self.awa, visibilite="tous").json()
        bob = self.membre()
        self.jwt(bob).post(reverse("spiritualite:salon-inscription", args=[s["id"]]))
        appels = []

        def faux(methode, salle, corps):
            appels.append((methode, corps))
            return {"tracks": [{"sid": "TR_micro", "source": "MICROPHONE"}]} if methode == "GetParticipant" else {}

        url = reverse("spiritualite:salon-moderation", args=[s["id"]])
        with mock.patch.object(livekit, "service", side_effect=faux):
            self.assertEqual(self.jwt(bob).post(url, {"action": "couper_micro", "cible": self.awa.pk}, format="json").status_code, 403)
            self.jwt(self.awa).post(url, {"action": "couper_micro", "cible": bob.pk}, format="json")
            self.jwt(self.awa).post(url, {"action": "donner_parole", "cible": bob.pk}, format="json")
            self.jwt(self.awa).post(url, {"action": "promouvoir", "cible": bob.pk}, format="json")
            promotion = appels[-1]
            self.jwt(self.awa).post(url, {"action": "exclure", "cible": bob.pk}, format="json")
        self.assertEqual(appels[1], ("MutePublishedTrack", {"room": SalonPriere.objects.get(pk=s["id"]).salle,
                                                            "identity": f"u{bob.pk}", "track_sid": "TR_micro", "muted": True}))
        self.assertFalse(any(c.get("muted") is False for _m, c in appels))  # jamais de réactivation à distance
        self.assertEqual(appels[2][0], "UpdateParticipant")
        self.assertIn("MICROPHONE", appels[2][1]["permission"]["can_publish_sources"])
        self.assertEqual(promotion[0], "UpdateParticipant")  # co-organisateur : rôle visible immédiatement
        self.assertEqual(json.loads(promotion[1]["metadata"]), {"role": "moderateur", "photo": ""})
        self.assertEqual(appels[-1][0], "RemoveParticipant")
        self.assertTrue(InscriptionSalon.objects.get(salon_id=s["id"], user=bob).exclu)
        self.assertEqual(self.jwt(bob).post(reverse("spiritualite:salon-jeton", args=[s["id"]])).status_code, 404)
        self.assertTrue(EvenementSalon.objects.filter(salon_id=s["id"], type="moderation_exclure", cible=bob).exists())

    def test_webhooks_signes_et_idempotents(self):
        s = SalonPriere.objects.get(pk=self.creer(self.awa, visibilite="tous").json()["id"])

        def envoyer(evenement, secret=LK["LIVEKIT_API_SECRET"]):
            corps = json.dumps(evenement).encode()
            jeton = jwt.encode({"iss": "cle-test", "exp": int(time.time()) + 60,
                                "sha256": base64.b64encode(hashlib.sha256(corps).digest()).decode()}, secret, algorithm="HS256")
            return self.client.post(reverse("spiritualite:livekit-webhook"), corps, content_type="application/webhook+json",
                                    HTTP_AUTHORIZATION=jeton)

        self.assertEqual(envoyer({"event": "room_started", "id": "EV1", "room": {"name": s.salle}},
                                 secret="mauvais-secret-0123456789abcdef").status_code, 401)
        envoyer({"event": "room_started", "id": "EV1", "room": {"name": s.salle}})
        envoyer({"event": "participant_joined", "id": "EV2", "room": {"name": s.salle}, "participant": {"identity": f"u{self.awa.pk}"}})
        envoyer({"event": "participant_joined", "id": "EV2", "room": {"name": s.salle}, "participant": {"identity": f"u{self.awa.pk}"}})
        s.refresh_from_db()
        self.assertEqual(s.statut, "en_direct")
        i = InscriptionSalon.objects.get(salon=s, user=self.awa)
        self.assertIsNotNone(i.connecte_depuis)
        InscriptionSalon.objects.filter(pk=i.pk).update(connecte_depuis=timezone.now() - timedelta(minutes=30))
        envoyer({"event": "participant_left", "id": "EV3", "room": {"name": s.salle}, "participant": {"identity": f"u{self.awa.pk}"}})
        envoyer({"event": "room_finished", "id": "EV4", "room": {"name": s.salle}})
        i.refresh_from_db()
        s.refresh_from_db()
        # salle vidée pendant le créneau : on peut revenir (pas « terminé »)
        self.assertEqual((s.statut, i.connecte_depuis), ("programme", None))
        SalonPriere.objects.filter(pk=s.pk).update(debut=timezone.now() - timedelta(hours=2))
        envoyer({"event": "room_finished", "id": "EV5", "room": {"name": s.salle}})
        s.refresh_from_db()
        self.assertEqual(s.statut, "termine")
        self.assertGreaterEqual(i.duree_presence, 1799)
        self.assertEqual(EvenementSalon.objects.filter(salon=s, type="livekit_participant_joined").count(), 1)


class RappelsEtConsoleTests(SalonsBase):
    @mock.patch(PUSH, return_value=(1, 0))
    def test_rappels_par_fenetre_idempotents_et_modification(self, push):
        s = SalonPriere.objects.get(pk=self.creer(self.awa, visibilite="tous",
                                                  debut=(timezone.now() + timedelta(hours=20)).isoformat()).json()["id"])
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(rappels_salons(), 1)  # J-1
            self.assertEqual(rappels_salons(), 0)
        for minutes, code in ((50, "H-1"), (10, "15"), (3, "5"), (-2, "debut")):
            SalonPriere.objects.filter(pk=s.pk).update(debut=timezone.now() + timedelta(minutes=minutes))
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(rappels_salons(), 1, code)
                self.assertEqual(rappels_salons(), 0, code)
        self.assertEqual(InscriptionSalon.objects.get(salon=s, user=self.awa).rappels, ["J-1", "H-1", "15", "5", "debut"])
        bob = self.membre()
        self.jwt(bob).post(reverse("spiritualite:salon-inscription", args=[s.pk]))
        with self.captureOnCommitCallbacks(execute=True):
            self.jwt(self.awa).patch(reverse("spiritualite:salon", args=[s.pk]),
                                     {"debut": (timezone.now() + timedelta(days=3)).isoformat()}, format="json")
        self.assertEqual(push.call_args.args[0], {bob.pk})
        self.assertEqual(push.call_args.kwargs["data"]["action"], "modification")
        self.assertEqual(InscriptionSalon.objects.get(salon=s, user=self.awa).rappels, [])

    def test_console_supervision_annonce_et_statistiques(self):
        national, local = self.membre(role="admin_national"), self.membre(role="admin_local")
        prive = self.creer(self.awa).json()
        with mock.patch("spiritualite.tasks.annoncer_salon.delay") as annonce, self.captureOnCommitCallbacks(execute=True):
            r = self.session(national).post(reverse("console:salons"), {
                "titre": "Prière nationale", "debut": (timezone.now() + timedelta(days=1)).isoformat(), "mode": "integre",
                "annonce": True}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        annonce.assert_called_once()
        ids = [x["id"] for x in self.session(local).get(reverse("console:salons")).json()["results"]]
        self.assertNotIn(prive["id"], ids)  # salons privés des membres : pas de supervision locale
        self.assertIn(prive["id"], [x["id"] for x in self.session(national).get(reverse("console:salons")).json()["results"]])
        stats = self.session(national).get(reverse("console:salons-statistiques")).json()
        self.assertEqual((stats["integres"], stats["salle_integree_configuree"]), (2, False))
        journal = self.session(national).get(reverse("console:salon-journal", args=[prive["id"]])).json()
        self.assertEqual(journal[0]["type"], "creation")


def _bible():
    """Édition minimale publiée pour la Live Bible (références vérifiées)."""
    v, _ = Edition.objects.update_or_create(code="LSG", defaults={"name": "Louis Segond", "publiee": True,
                                                                  "licence": "domaine_public", "total_verses": 2})
    for n in (16, 17):
        BibleVerse.objects.get_or_create(version=v, book="Jean", book_code="JHN", chapter=3, verse=n, defaults={"text": f"v{n}"})


@override_settings(LIVE_BIBLE_THREAD_SENSITIVE=True)  # accès base sur la connexion du test transactionnel
class LiveBibleTests(SalonsBase):
    def setUp(self):
        super().setUp()
        # channels ferme les connexions « anciennes » autour des accès base : sans effet dans un test transactionnel
        patcher = mock.patch("channels.db.close_old_connections")
        patcher.start()
        self.addCleanup(patcher.stop)
        cache.clear()
        _bible()
        self.salon = SalonPriere.objects.get(pk=self.creer(self.awa, visibilite="tous").json()["id"])
        self.bob = self.membre()
        self.jwt(self.bob).post(reverse("spiritualite:salon-inscription", args=[self.salon.pk]))

    def test_pilotage_delegation_retour_et_projection(self):
        app = URLRouter(websocket_urlpatterns)
        chemin = f"/ws/salons/{self.salon.pk}/bible/"
        jeton_projection = self.jwt(self.awa).post(reverse("spiritualite:salon-projection", args=[self.salon.pk])).json()["jeton"]
        self.assertEqual(self.jwt(self.bob).post(reverse("spiritualite:salon-projection", args=[self.salon.pk])).status_code, 403)

        async def scenario():
            async def connecter(auth):
                c = WebsocketCommunicator(app, chemin)
                ok, _ = await c.connect()
                assert ok
                await c.send_json_to({"type": "auth", **auth})
                return c, await c.receive_json_from(timeout=5)

            org, etat = await connecter({"token": str(AccessToken.for_user(self.awa))})
            assert etat["type"] == "etat" and etat["moi"]["peut_piloter"]
            bob, etat_bob = await connecter({"token": str(AccessToken.for_user(self.bob))})
            assert not etat_bob["moi"]["peut_piloter"]
            # un participant ne pilote pas
            await bob.send_json_to({"type": "naviguer", "position": {"version": "LSG", "livre": "JHN", "chapitre": 3, "verset": 16}})
            assert (await bob.receive_json_from(timeout=5))["type"] == "erreur"
            # l'organisateur navigue : tous reçoivent la référence et ses correspondances par édition
            await org.send_json_to({"type": "naviguer", "position": {"version": "LSG", "livre": "JHN", "chapitre": 3, "verset": 16}})
            for c in (org, bob):
                m = await c.receive_json_from(timeout=5)
                assert m["position"]["references"]["LSG"] == [3, 16] and m["v"] >= 1
            await org.send_json_to({"type": "naviguer", "position": {"version": "XYZ", "livre": "JHN", "chapitre": 3}})
            assert (await org.receive_json_from(timeout=5))["type"] == "erreur"
            # confier la lecture : seule la personne visée reçoit la demande ; elle accepte
            await org.send_json_to({"type": "confier", "cible": self.bob.pk})
            assert (await bob.receive_json_from(timeout=5))["type"] == "demande_lecture"
            assert (await bob.receive_json_from(timeout=5))["demande"]["cible"] == self.bob.pk
            await org.receive_json_from(timeout=5)
            await bob.send_json_to({"type": "accepter_lecture"})
            assert (await bob.receive_json_from(timeout=5))["lecteur"] == self.bob.pk
            await org.receive_json_from(timeout=5)
            await bob.send_json_to({"type": "surligner", "versets": [16, 17]})
            delta = await org.receive_json_from(timeout=5)
            # pilotage : seul le changement est diffusé (delta versionné), pas l'état complet
            assert delta["surlignes"] == [16, 17] and set(delta) == {"type", "v", "surlignes"}
            await bob.receive_json_from(timeout=5)
            # proposition d'un participant retenue dans la préparation
            await bob.send_json_to({"type": "proposer", "position": {"version": "LSG", "livre": "JHN", "chapitre": 3, "verset": 17}, "note": "Pas pour juger"})
            proposition = (await org.receive_json_from(timeout=5))["propositions"][0]
            await bob.receive_json_from(timeout=5)
            await org.send_json_to({"type": "retenir", "id": proposition["id"]})
            assert (await org.receive_json_from(timeout=5))["preparation"][0]["note"] == "Pas pour juger"
            await bob.receive_json_from(timeout=5)
            # projection : lecture seule, sans compte
            proj, etat_proj = await connecter({"projection": jeton_projection})
            assert etat_proj["moi"]["lecture_seule"] and etat_proj["position"]["verset"] == 16
            await proj.send_json_to({"type": "naviguer", "position": {"version": "LSG", "livre": "JHN", "chapitre": 3, "verset": 17}})
            assert await proj.receive_nothing(timeout=0.3)
            # le lecteur se déconnecte : la lecture revient à l'organisateur
            await bob.disconnect()
            m = await org.receive_json_from(timeout=5)
            assert m["lecteur"] == self.awa.pk
            await org.disconnect()
            await proj.disconnect()

        async_to_sync(scenario)()

    def test_cloisonnement_et_limitation(self):
        app = URLRouter(websocket_urlpatterns)
        intrus = self.membre()

        async def scenario():
            c = WebsocketCommunicator(app, f"/ws/salons/{self.salon.pk}/bible/")
            await c.connect()
            await c.send_json_to({"type": "auth", "token": str(AccessToken.for_user(intrus))})
            sortie = await c.receive_output(timeout=5)
            assert sortie["type"] == "websocket.close" and sortie["code"] == 4401
            org = WebsocketCommunicator(app, f"/ws/salons/{self.salon.pk}/bible/")
            await org.connect()
            await org.send_json_to({"type": "auth", "token": str(AccessToken.for_user(self.awa))})
            await org.receive_json_from(timeout=5)
            for _ in range(35):
                await org.send_json_to({"type": "ping"})
            reponses = [await org.receive_json_from(timeout=5) for _ in range(35)]
            assert any(r["type"] == "erreur" for r in reponses)
            await org.disconnect()

        async_to_sync(scenario)()


class RefonteMobileTests(SalonsBase):
    """Écran mobile refondu : présence réelle, organisateur, partage, rappels désactivables, historique personnel."""

    @mock.patch(PUSH, return_value=(1, 0))
    def test_presence_reelle_partage_et_rappel_desactivable(self, push):
        bob, carla = self.membre(), self.membre()
        s = SalonPriere.objects.get(pk=self.creer(self.awa, visibilite="tous").json()["id"])
        for u in (bob, carla):
            self.jwt(u).post(reverse("spiritualite:salon-inscription", args=[s.pk]))
        liste = {x["id"]: x for x in self.jwt(bob).get(reverse("spiritualite:salons")).json()}
        self.assertEqual((liste[s.pk]["connectes"], liste[s.pk]["rappel"]), (0, True))
        self.assertIn(f"/portail/espace/salons/{s.pk}", liste[s.pk]["partage"])
        self.assertIn("organisateur_photo", liste[s.pk])
        self.assertEqual((liste[s.pk]["organise"], self.jwt(self.awa).get(reverse("spiritualite:salon", args=[s.pk])).json()["organise"]),
                         (False, True))
        # Présence réelle : seules les connexions signalées par LiveKit comptent (pas les inscrits)
        SalonPriere.objects.filter(pk=s.pk).update(statut=SalonPriere.Statut.EN_DIRECT)
        InscriptionSalon.objects.filter(salon=s, user=bob).update(connecte_depuis=timezone.now())
        self.assertEqual({x["id"]: x for x in self.jwt(carla).get(reverse("spiritualite:salons")).json()}[s.pk]["connectes"], 1)
        self.assertEqual(self.jwt(carla).get(reverse("spiritualite:salon", args=[s.pk])).json()["connectes"], 1)
        # Rappels : désactivés pour Bob seulement ; réservé aux inscrits
        url = reverse("spiritualite:salon-inscription", args=[s.pk])
        self.assertEqual(self.jwt(bob).patch(url, {"rappel": False}, format="json").json(), {"rappel": False})
        self.assertEqual(self.jwt(bob).patch(url, {"rappel": "non"}, format="json").status_code, 400)
        self.assertEqual(self.jwt(self.membre()).patch(url, {"rappel": False}, format="json").status_code, 400)
        SalonPriere.objects.filter(pk=s.pk).update(debut=timezone.now() + timedelta(minutes=50), statut="programme")
        with self.captureOnCommitCallbacks(execute=True):
            rappels_salons()
        destinataires = set().union(*(c.args[0] for c in push.call_args_list if c.kwargs["data"].get("action", "").startswith("rappel")))
        self.assertEqual(destinataires, {self.awa.pk, carla.pk})

    def test_historique_personnel_seulement(self):
        bob, intrus = self.membre(), self.membre()
        passe = SalonPriere.objects.get(pk=self.creer(self.awa, visibilite="tous").json()["id"])
        self.jwt(bob).post(reverse("spiritualite:salon-inscription", args=[passe.pk]))
        SalonPriere.objects.filter(pk=passe.pk).update(debut=timezone.now() - timedelta(hours=3), statut="termine")
        annule = SalonPriere.objects.get(pk=self.creer(self.awa, debut=(timezone.now() + timedelta(days=1)).isoformat()).json()["id"])
        self.jwt(self.awa).delete(reverse("spiritualite:salon", args=[annule.pk]))
        autre = SalonPriere.objects.get(pk=self.creer(intrus, visibilite="tous").json()["id"])
        SalonPriere.objects.filter(pk=autre.pk).update(debut=timezone.now() - timedelta(hours=2))
        url = reverse("spiritualite:salons") + "?vue=historique"
        self.assertEqual([x["id"] for x in self.jwt(bob).get(url).json()], [passe.pk])
        awa = {x["id"]: x["statut"] for x in self.jwt(self.awa).get(url).json()}
        self.assertEqual(awa, {passe.pk: "termine", annule.pk: "annule"})
        self.assertNotIn(passe.pk, [x["id"] for x in self.jwt(intrus).get(url).json()])


class SupervisionConsoleTests(SalonsBase):
    """Console : supervision temps réel (métadonnées seulement), droits d'entrée, démarrage anticipé."""

    def test_supervision_temps_reel_et_entree_jamais_invisible(self):
        national = self.membre(role="admin_national")
        public = SalonPriere.objects.get(pk=self.creer(self.awa, visibilite="tous").json()["id"])
        prive = SalonPriere.objects.get(pk=self.creer(self.awa).json()["id"])
        SalonPriere.objects.filter(pk__in=[public.pk, prive.pk]).update(statut=SalonPriere.Statut.EN_DIRECT)
        brut = {"participants": [
            {"identity": f"u{self.awa.pk}", "name": "Awa", "metadata": '{"role":"organisateur"}', "joined_at": "1764400000",
             "attributes": {"q": "excellent"}, "tracks": [{"source": "MICROPHONE", "muted": False}]},
            {"identity": "u99", "name": "Bob", "metadata": "{}", "joined_at": "1764400100",
             "attributes": {"q": "poor", "main": "1"}, "tracks": [{"source": "MICROPHONE", "muted": True}]},
        ]}
        with mock.patch("spiritualite.livekit.service", return_value=brut) as service:
            r = self.session(national).get(reverse("console:salons-direct"))
        self.assertEqual(r.status_code, 200, r.content)
        salons = {x["id"]: x for x in r.json()["salons"]}
        d = salons[public.pk]
        self.assertEqual((d["connectes"], d["micros_ouverts"], d["mains_levees"], d["qualite"], d["temps_reel"]), (2, 1, 1, "poor", True))
        self.assertEqual(d["acces"], {"rejoindre": True, "animateur": False, "url": f"/portail/espace/salons/{public.pk}"})
        self.assertEqual(salons[prive.pk]["acces"]["rejoindre"], False)  # privé : supervision sans entrée
        self.assertIsNone(salons[prive.pk]["acces"]["url"])
        self.assertEqual((salons[prive.pk]["participants"], salons[prive.pk]["participants_masques"], salons[prive.pk]["connectes"]), ([], True, 2))
        self.assertEqual(service.call_args.args[0], "ListParticipants")
        # Serveur de salle injoignable : présences des webhooks, signalées comme non temps réel
        InscriptionSalon.objects.filter(salon=public, user=self.awa).update(connecte_depuis=timezone.now())
        from spiritualite import livekit as lk
        with mock.patch("spiritualite.livekit.service", side_effect=lk.ServiceIndisponible("x")):
            d = {x["id"]: x for x in self.session(national).get(reverse("console:salons-direct")).json()["salons"]}[public.pk]
        self.assertEqual((d["temps_reel"], d["connectes"], [p["nom"] for p in d["participants"]]), (False, 1, [self.awa.get_full_name() or self.awa.username]))
        # Un responsable local ne voit pas les salons privés des membres
        local = self.membre(role="admin_local")
        with mock.patch("spiritualite.livekit.service", return_value={"participants": []}):
            ids = [x["id"] for x in self.session(local).get(reverse("console:salons-direct")).json()["salons"]]
        self.assertNotIn(prive.pk, ids)

    @mock.patch(PUSH, return_value=(1, 0))
    def test_demarrer_maintenant_previent_les_participants(self, push):
        national = self.membre(role="admin_national")
        s = SalonPriere.objects.get(pk=self.creer(self.awa, visibilite="tous", debut=(timezone.now() + timedelta(hours=3)).isoformat()).json()["id"])
        bob = self.membre()
        self.jwt(bob).post(reverse("spiritualite:salon-inscription", args=[s.pk]))
        with self.captureOnCommitCallbacks(execute=True):
            r = self.session(national).patch(reverse("console:salon", args=[s.pk]), {"demarrer": True}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        s.refresh_from_db()
        self.assertLess(abs((s.debut - timezone.now()).total_seconds()), 10)
        self.assertIn(bob.pk, push.call_args.args[0])
        self.assertEqual(push.call_args.kwargs["data"]["action"], "demarrage")
        # Aucun rappel « debut » en double juste après le démarrage anticipé
        from spiritualite.tasks import rappels_salons
        push.reset_mock()
        with self.captureOnCommitCallbacks(execute=True):
            rappels_salons()
        push.assert_not_called()
        SalonPriere.objects.filter(pk=s.pk).update(statut=SalonPriere.Statut.TERMINE)
        self.assertEqual(self.session(national).patch(reverse("console:salon", args=[s.pk]), {"demarrer": True}, format="json").status_code, 400)

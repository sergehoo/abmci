"""Lot 04, vague 2 : messagerie (REST + WebSocket), stories, doublons Alliance ID."""
import io
import json
import shutil
import tempfile
from datetime import timedelta
from unittest import mock

from asgiref.sync import async_to_sync
from asgiref.testing import ApplicationCommunicator
from channels.routing import URLRouter
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from abmci.factories import fidele_of, make_eglise, make_user
from alliance_id.models import AllianceId
from communaute.models import Blocage, Signalement, Story
from communaute.tasks import purger_stories_expirees
from messagerie.models import Message
from messagerie.routing import websocket_urlpatterns
from messagerie.services import diffuser
from rbac.models import AccessRole, FeatureFlag, RoleAssignment

MEDIA = tempfile.mkdtemp(prefix="abmci-test-media-")


class WebsocketCommunicator(ApplicationCommunicator):
    """Équivalent minimal de channels.testing (qui importe daphne, absent des dépendances)."""

    def __init__(self, app, path):
        super().__init__(app, {"type": "websocket", "path": path, "headers": [], "subprotocols": [], "query_string": b""})

    async def connect(self, timeout=3):
        await self.send_input({"type": "websocket.connect"})
        reponse = await self.receive_output(timeout)
        return reponse["type"] == "websocket.accept", None

    async def send_json_to(self, data):
        await self.send_input({"type": "websocket.receive", "text": json.dumps(data)})

    async def receive_json_from(self, timeout=3):
        return json.loads((await self.receive_output(timeout))["text"])

    async def disconnect(self, code=1000):
        await self.send_input({"type": "websocket.disconnect", "code": code})
        await self.wait(1)


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


def activer(*codes):
    FeatureFlag.objects.filter(code__in=codes).update(enabled=True)


def png(nom="p.png"):
    buf = io.BytesIO()
    Image.new("RGB", (6, 6), "white").save(buf, "PNG")
    return SimpleUploadedFile(nom, buf.getvalue(), content_type="image/png")


class Base(TestCase):
    def setUp(self):
        self.a, self.b = make_eglise("Cocody"), make_eglise("Yopougon")
        self.n = 0

    def membre(self, eglise, prenom, **champs):
        self.n += 1
        u = make_user(f"m{self.n}")
        u.first_name, u.last_name = prenom, "Test"
        u.save()
        f = fidele_of(u)
        f.eglise = eglise
        for k, v in champs.items():
            setattr(f, k, v)
        f.save()
        return u.__class__.objects.get(pk=u.pk)

    def api(self, user, session=False):
        c = APIClient()
        c.force_login(user) if session else c.force_authenticate(user)
        return c


@override_settings(MEDIA_ROOT=MEDIA)
class MessagerieTests(Base):
    def setUp(self):
        super().setUp()
        self.awa, self.jean, self.paul = self.membre(self.a, "Awa"), self.membre(self.a, "Jean"), self.membre(self.b, "Paul")

    def test_flag_contacts_et_conversation_privee(self):
        url = reverse("console:conversations")
        self.assertEqual(self.api(self.awa).get(url).status_code, 403)
        activer("messagerie")
        r = self.api(self.awa).post(url, {"type": "privee", "user": self.jean.pk}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        again = self.api(self.jean).post(url, {"type": "privee", "user": self.awa.pk}, format="json")
        self.assertEqual(again.json()["id"], r.json()["id"])  # une seule conversation par paire
        self.assertEqual(self.api(self.awa).post(url, {"type": "privee", "user": self.paul.pk}, format="json").status_code,
                         403)  # autre assemblée, aucun groupe commun
        contacts = self.api(self.awa).get(reverse("console:contacts"), {"q": "je"}).json()
        self.assertEqual([c["nom"] for c in contacts], ["Jean Test"])
        Blocage.objects.create(bloqueur=self.jean, bloque=self.awa)
        conv = r.json()["id"]
        self.assertEqual(self.api(self.awa).post(reverse("console:messages", args=[conv]), {"texte": "Coucou"},
                                                 format="json").status_code, 403)

    @mock.patch("messagerie.api.notifier")
    @mock.patch("messagerie.api.diffuser")
    def test_messages_lecture_suppression_pieces_jointes(self, diffuser_mock, notifier_mock):
        activer("messagerie")
        conv = self.api(self.awa).post(reverse("console:conversations"), {"type": "privee", "user": self.jean.pk},
                                       format="json").json()["id"]
        url = reverse("console:messages", args=[conv])
        with self.captureOnCommitCallbacks(execute=True):
            m = self.api(self.awa).post(url, {"texte": "Shalom"}, format="json")
        self.assertEqual(m.status_code, 201)
        self.assertEqual(sorted(diffuser_mock.call_args[0][0]), sorted([self.awa.pk, self.jean.pk]))
        self.assertEqual(notifier_mock.call_args[0][0], [self.jean.pk])  # pas l'auteur
        liste = self.api(self.jean).get(reverse("console:conversations")).json()
        self.assertEqual((liste[0]["non_lus"], liste[0]["titre"]), (1, "Awa Test"))
        self.api(self.jean).post(reverse("console:lu", args=[conv]), {"message": m.json()["id"]}, format="json")
        self.assertEqual(self.api(self.jean).get(reverse("console:conversations")).json()[0]["non_lus"], 0)
        self.assertEqual(self.api(self.awa).get(reverse("console:conversations")).json()[0]["non_lus"], 0)

        photo = self.api(self.jean).post(url, {"fichier": png()}, format="multipart")
        self.assertEqual((photo.status_code, photo.json()["type"]), (201, "image"))
        exe = SimpleUploadedFile("virus.exe", b"MZ", content_type="application/octet-stream")
        self.assertEqual(self.api(self.jean).post(url, {"fichier": exe}, format="multipart").status_code, 400)
        self.assertEqual(self.api(self.paul).get(url).status_code, 404)  # non participant

        self.assertEqual(self.api(self.jean).delete(reverse("console:message", args=[m.json()["id"]])).status_code, 404)
        self.assertEqual(self.api(self.awa).delete(reverse("console:message", args=[m.json()["id"]])).status_code, 204)
        messages = self.api(self.jean).get(url).json()["messages"]
        self.assertEqual((messages[0]["supprime"], messages[0]["texte"]), (True, ""))

    def test_conversation_collective_et_signalement_d_un_message(self):
        activer("messagerie")
        ruth = self.membre(self.a, "Ruth")
        r = self.api(self.awa).post(reverse("console:conversations"),
                                    {"type": "groupe", "titre": "Chorale", "participants": [self.jean.pk]}, format="json")
        conv = r.json()["id"]
        url_p = reverse("console:participants-conversation", args=[conv])
        self.assertEqual(self.api(self.jean).post(url_p, {"action": "ajouter", "user": ruth.pk}, format="json").status_code,
                         403)  # seul l'administrateur ajoute
        self.assertEqual(self.api(self.awa).post(url_p, {"action": "ajouter", "user": ruth.pk}, format="json").status_code,
                         200)
        with mock.patch("messagerie.api.diffuser"), mock.patch("messagerie.api.notifier"):
            msg = self.api(ruth).post(reverse("console:messages", args=[conv]), {"texte": "Propos déplacés"},
                                      format="json").json()
        # Messagerie seule (sans réseau social) : signaler reste possible ; Paul, non participant, ne voit pas le message
        self.assertEqual(self.api(self.paul).post(reverse("console:signaler"), {"message": msg["id"], "motif": "harcelement"},
                                                  format="json").status_code, 404)  # non participant
        self.api(self.jean).post(reverse("console:signaler"), {"message": msg["id"], "motif": "harcelement"}, format="json")
        mod = make_user("mod")
        RoleAssignment.objects.create(user=mod, role=AccessRole.objects.get(code="moderateur"), eglise=self.a)
        c = self.api(mod, session=True)
        s = c.get(reverse("console:mod-signalements")).json()["results"][0]
        self.assertEqual(s["cible"]["type"], "message")
        c.post(reverse("console:mod-decision", args=[s["id"]]), {"decision": "masquer", "motif": "Harcèlement"}, format="json")
        self.assertTrue(Message.objects.get(pk=msg["id"]).supprime)
        self.api(self.jean).post(url_p, {"action": "quitter"}, format="json")
        self.assertEqual(self.api(self.jean).get(reverse("console:messages", args=[conv])).status_code, 404)


class WebSocketTests(TransactionTestCase):
    def test_authentification_par_premier_message_et_reception(self):
        u = make_user("ws")
        # Un TransactionTestCase précédent vide les tables (dont les flags créés par migration) : on recrée le flag
        FeatureFlag.objects.update_or_create(code="messagerie", defaults={"label": "Messagerie", "enabled": True})
        jeton = str(AccessToken.for_user(u))

        async def scenario():
            com = WebsocketCommunicator(URLRouter(websocket_urlpatterns), "/ws/messagerie/")
            ok, _ = await com.connect()
            self.assertTrue(ok)
            await com.send_json_to({"type": "auth", "token": jeton})
            self.assertEqual(await com.receive_json_from(timeout=3), {"type": "pret"})
            from asgiref.sync import sync_to_async
            await sync_to_async(diffuser)([u.pk], {"type": "message", "message": {"id": 1}})
            self.assertEqual((await com.receive_json_from(timeout=3))["type"], "message")
            await com.disconnect()

            intrus = WebsocketCommunicator(URLRouter(websocket_urlpatterns), "/ws/messagerie/")
            await intrus.connect()
            await intrus.send_json_to({"type": "auth", "token": "faux"})
            sortie = await intrus.receive_output(timeout=3)
            self.assertEqual((sortie["type"], sortie.get("code")), ("websocket.close", 4401))

        async_to_sync(scenario)()


@override_settings(MEDIA_ROOT=MEDIA)
class StoriesTests(Base):
    def test_audience_expiration_vues_et_purge(self):
        awa, jean, paul = self.membre(self.a, "Awa"), self.membre(self.a, "Jean"), self.membre(self.b, "Paul")
        url = reverse("console:stories")
        self.assertEqual(self.api(awa).get(url).status_code, 403)
        activer("stories")
        self.assertEqual(self.api(awa).post(url, {"texte": "Bon dimanche", "couleur": "rouge"}, format="multipart").status_code, 400)
        s1 = self.api(awa).post(url, {"texte": "Bon dimanche", "audience": "assemblee"}, format="multipart").json()
        self.api(awa).post(url, {"image": png()}, format="multipart")
        vues_paul = self.api(paul).get(url).json()  # Yopougon : seulement la photo publiée pour tous
        self.assertEqual([x["texte"] for g in vues_paul for x in g["stories"]], [""])
        groupes = self.api(jean).get(url).json()
        self.assertEqual((groupes[0]["auteur"]["nom"], len(groupes[0]["stories"])), ("Awa Test", 2))
        self.api(jean).post(reverse("console:story-vue", args=[s1["id"]]), {"reaction": "amen"}, format="json")
        vues = self.api(awa).get(reverse("console:story", args=[s1["id"]])).json()
        self.assertEqual((vues["vues"], vues["spectateurs"][0]["reaction"]), (1, "amen"))
        self.assertEqual(self.api(jean).get(reverse("console:story", args=[s1["id"]])).status_code, 404)  # auteur seul
        Story.objects.filter(pk=s1["id"]).update(expire_le=timezone.now() - timedelta(days=10))
        self.assertEqual(len(self.api(jean).get(url).json()[0]["stories"]), 1)  # expirée : plus visible
        self.assertEqual(purger_stories_expirees(), 1)


class DoublonsTests(Base):
    def test_detection_rapprochement_annulation(self):
        a1 = self.membre(self.a, "Awa", phone="+2250707070707")
        a2 = self.membre(self.a, "Awa", phone="+2250707070707")
        autre = self.membre(self.b, "Paul", phone="+2250101010101")
        admin = make_user("admin_a")
        RoleAssignment.objects.create(user=admin, role=AccessRole.objects.get(code="admin_local"), eglise=self.a)
        c = self.api(admin, session=True)
        candidats = c.get(reverse("console:doublons")).json()
        self.assertEqual(len(candidats), 1)
        self.assertIn("Même téléphone", candidats[0]["raisons"])
        self.assertGreaterEqual(candidats[0]["score"], 100 if False else 60)
        url = reverse("console:doublon-decision")
        self.assertEqual(c.post(url, {"a": a1.pk, "b": autre.pk, "decision": "distincts"}, format="json").status_code, 404)
        self.assertEqual(c.post(url, {"a": a1.pk, "b": a2.pk, "decision": "rapproches"}, format="json").status_code, 400)
        r = c.post(url, {"a": a1.pk, "b": a2.pk, "decision": "rapproches", "principal": a1.pk}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        a2.refresh_from_db()
        self.assertFalse(a2.is_active)
        self.assertEqual(AllianceId.objects.get(user=a2).statut, "suspendu")
        self.assertEqual(c.get(reverse("console:doublons")).json(), [])  # paire décidée
        d = c.get(reverse("console:doublon-decisions")).json()[0]
        self.assertEqual(c.delete(reverse("console:doublon-annuler", args=[d["id"]])).status_code, 204)
        a2.refresh_from_db()
        self.assertTrue(a2.is_active)
        self.assertEqual(Signalement.objects.count(), 0)

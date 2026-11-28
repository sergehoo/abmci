"""Contrôle final GO/NO-GO (28/11/2026) : non-régression des corrections de sécurité de la revue finale."""
import json
import os
import shutil
import tempfile

from asgiref.sync import async_to_sync
from asgiref.testing import ApplicationCommunicator
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework_simplejwt.tokens import AccessToken

from abmci.factories import fidele_of, make_eglise, make_user
from rbac.models import FeatureFlag

MEDIA = tempfile.mkdtemp(prefix="abmci-go-no-go-")


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


class _Ws(ApplicationCommunicator):
    def __init__(self, app, path, origine=None):
        en_tetes = [(b"host", b"testserver")] + ([(b"origin", origine.encode())] if origine else [])
        super().__init__(app, {"type": "websocket", "path": path, "headers": en_tetes, "subprotocols": [],
                               "query_string": b""})

    async def ouvrir(self):
        await self.send_input({"type": "websocket.connect"})
        return (await self.receive_output(3))["type"] == "websocket.accept"

    async def envoyer(self, data):
        await self.send_input({"type": "websocket.receive", "text": json.dumps(data)})

    async def recevoir(self):
        return json.loads((await self.receive_output(3))["text"])

    async def fermer(self):
        await self.send_input({"type": "websocket.disconnect", "code": 1000})
        await self.wait(1)


class WebSocketApplicationTests(TransactionTestCase):
    """Application ASGI réelle (abmci.asgi), pas seulement le routeur de la messagerie."""

    def setUp(self):
        from abmci.asgi import application
        self.app = application
        FeatureFlag.objects.update_or_create(code="messagerie", defaults={"label": "Messagerie", "enabled": True})

    def test_route_generique_anonyme_n_est_plus_exposee(self):
        async def scenario():
            # Avant : connexion anonyme acceptée et groupe « messagerie_<id> » rejoint / alimenté
            for chemin in ("/messagerie_1", "/user_1", "/salon"):
                with self.assertRaises(ValueError):  # URLRouter : aucune route → connexion rejetée
                    await _Ws(self.app, chemin).ouvrir()
        async_to_sync(scenario)()

    def test_origine_etrangere_refusee_mobile_et_meme_site_acceptes(self):
        u = make_user("ws-go")
        jeton = str(AccessToken.for_user(u))

        async def scenario():
            self.assertFalse(await _Ws(self.app, "/ws/messagerie/", "https://evil.example").ouvrir())
            self.assertFalse(await _Ws(self.app, "/ws/messagerie/", "null").ouvrir())
            for origine in (None, "http://testserver"):  # application mobile (sans Origin) / portail même site
                ws = _Ws(self.app, "/ws/messagerie/", origine)
                self.assertTrue(await ws.ouvrir(), origine)
                await ws.envoyer({"type": "auth", "token": jeton})
                self.assertEqual(await ws.recevoir(), {"type": "pret"})
                await ws.fermer()
        async_to_sync(scenario)()


@override_settings(MEDIA_ROOT=MEDIA)
class SuppressionCompteCompleteTests(TestCase):
    """Avant : un acheteur de billets ne pouvait pas être supprimé (PROTECT) ; les fichiers restaient sur le disque
    et l'historique gardait une copie complète de la fiche."""

    def test_compte_donnees_fichiers_et_historique_supprimes_pieces_comptables_conservees(self):
        from billetterie.models import Commande
        from billetterie.tests import evenement
        from fidele.models import AccountDeletionRequest, Donation, DonationCategory, PrayerRequest
        from fidele.views import process_account_deletion_request

        user = make_user("partant-go")
        f = fidele_of(user)
        f.photo = SimpleUploadedFile("photo.png", b"\x89PNG", content_type="image/png")
        f.save()
        priere = PrayerRequest.objects.create(user=user, title="Santé", content="…", prive=True,
                                              audio_note=SimpleUploadedFile("note.m4a", b"audio"))
        chemins = [f.photo.path, priere.audio_note.path]
        commande = Commande.objects.create(reference="CMD-GO-1", user=user, evenement=evenement(make_eglise("Cocody")),
                                           statut="payee", montant=5000)
        don = Donation.objects.create(user=user, category=DonationCategory.objects.create(name="Dîme"), amount=5000,
                                      reference="DON-GO-1", status="success")
        self.assertTrue(f.history.exists())
        req = AccountDeletionRequest.objects.create(user=user)

        with self.captureOnCommitCallbacks(execute=True):
            process_account_deletion_request(req.pk)

        req.refresh_from_db()
        self.assertEqual(req.status, "done", req.notes)
        self.assertFalse(user.__class__.objects.filter(pk=user.pk).exists())
        self.assertFalse(PrayerRequest.objects.filter(pk=priere.pk).exists())
        for chemin in chemins:
            self.assertFalse(os.path.exists(chemin), chemin)
        self.assertFalse(f.history.model.objects.filter(id=f.pk).exists())  # y compris l'instantané « suppression »
        commande.refresh_from_db()
        don.refresh_from_db()
        self.assertIsNone(commande.user_id)
        self.assertIsNone(don.user_id)


class RevocationJwtTests(TransactionTestCase):
    """Avant : un jeton (accès 60 min, refresh 7 jours) restait valide après un changement de mot de passe."""

    def test_changement_de_mot_de_passe_invalide_les_jetons_rest_et_websocket(self):
        from rest_framework.test import APIClient
        from rest_framework_simplejwt.tokens import RefreshToken

        from abmci.asgi import application
        FeatureFlag.objects.update_or_create(code="messagerie", defaults={"label": "Messagerie", "enabled": True})
        u = make_user("revocation-go")
        refresh = RefreshToken.for_user(u)
        acces = str(refresh.access_token)
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {acces}")
        self.assertEqual(c.get("/api/auth/user/").status_code, 200)

        u.set_password("Nouveau-mot-de-passe-2026!")
        u.save()
        self.assertEqual(c.get("/api/auth/user/").status_code, 401)
        # Le refresh est refusé (avant : 200 avec un accès aussitôt refusé → boucle d'erreurs dans l'application)
        r = APIClient().post("/api/auth/token/refresh/", {"refresh": str(refresh)}, format="json")
        self.assertEqual(r.status_code, 401, r.content)
        # Jeton émis avant l'activation du contrôle (sans empreinte) : refusé aussi → reconnexion unique
        ancien = RefreshToken.for_user(u)
        del ancien["hash_password"]
        self.assertEqual(APIClient().post("/api/auth/token/refresh/", {"refresh": str(ancien)}, format="json")
                         .status_code, 401)
        # Jeton valide : refresh accepté
        self.assertEqual(APIClient().post("/api/auth/token/refresh/", {"refresh": str(RefreshToken.for_user(u))},
                                          format="json").status_code, 200)

        async def scenario():
            ws = _Ws(application, "/ws/messagerie/")
            self.assertTrue(await ws.ouvrir())
            await ws.envoyer({"type": "auth", "token": acces})
            sortie = await ws.receive_output(3)
            self.assertEqual((sortie["type"], sortie.get("code")), ("websocket.close", 4401))
        async_to_sync(scenario)()

        nouveau = APIClient()
        nouveau.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(u).access_token}")
        self.assertEqual(nouveau.get("/api/auth/user/").status_code, 200)


@override_settings(MEDIA_ROOT=MEDIA)
class FichiersPrivesTests(TestCase):
    """Avant : /media/messagerie/2026/11/vocal_<horodatage>.m4a, /media/prayer_audios/<nom d'origine> — devinables."""

    def test_noms_imprevisibles_extension_conservee(self):
        import re

        from fidele.models import PrayerRequest
        from messagerie.models import Message
        u = make_user("fichiers-go")
        p = PrayerRequest.objects.create(user=u, title="x", content="x", prive=True,
                                         audio_note=SimpleUploadedFile("vocal_1764322345123.m4a", b"a"))
        self.assertRegex(p.audio_note.name, r"^prayer_audios/[0-9a-f]{32}\.m4a$")
        champ = Message._meta.get_field("fichier")
        self.assertRegex(champ.generate_filename(None, "IMG_20261128_093011.JPG"), r"^messagerie/\d{4}/\d{2}/[0-9a-f]{32}\.jpg$")
        self.assertRegex(champ.generate_filename(None, "contrat.pdf.<script>"), r"^messagerie/\d{4}/\d{2}/[0-9a-f]{32}$")
        self.assertIsNone(re.search("vocal|IMG|contrat", p.audio_note.name))


class StatiquesSansSecretsTests(TestCase):
    def test_collectstatic_ignore_les_cles_de_service(self):
        from django.apps import apps
        from django.contrib.staticfiles.utils import get_files
        from django.core.files.storage import FileSystemStorage
        source = tempfile.mkdtemp(prefix="abmci-static-")
        self.addCleanup(shutil.rmtree, source, ignore_errors=True)
        for nom in ("abmci-62f4d-firebase.json", "cle.pem", "google-services.json", "app.css"):
            with open(os.path.join(source, nom), "w") as f:
                f.write("x")
        motifs = apps.get_app_config("staticfiles").ignore_patterns
        self.assertEqual(sorted(get_files(FileSystemStorage(location=source), ignore_patterns=motifs)),
                         ["app.css", "google-services.json"])


class LimitationDebitTests(TestCase):
    def test_x_forwarded_for_falsifie_ne_contourne_pas_la_limite(self):
        from django.core.cache import cache
        from rest_framework.test import APIRequestFactory
        from rest_framework.throttling import ScopedRateThrottle
        cache.clear()
        usine = APIRequestFactory()
        identites = {ScopedRateThrottle().get_ident(usine.post("/", HTTP_X_FORWARDED_FOR=f"10.9.{i}.{i}, 41.202.1.7"))
                     for i in range(20)}
        self.assertEqual(identites, {"41.202.1.7"})  # l'adresse ajoutée par Traefik, pas la partie forgée
        self.assertEqual(ScopedRateThrottle().get_ident(usine.post("/", REMOTE_ADDR="1.2.3.4")), "1.2.3.4")


class AssetLinksTests(TestCase):
    def test_assetlinks_selon_l_empreinte_configuree(self):
        self.assertEqual(self.client.get("/.well-known/assetlinks.json").status_code, 404)
        with override_settings(ANDROID_CERT_SHA256="aa:bb:cc"):
            r = self.client.get("/.well-known/assetlinks.json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()[0]["target"], {"namespace": "android_app", "package_name": "com.allianceconnect.app",
                                                  "sha256_cert_fingerprints": ["AA:BB:CC"]})

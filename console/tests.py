"""API v2 de l'administration : connexion par session + CSRF, session, tableau de bord cloisonné, PWA."""
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from fidele.models import Donation, DonationCategory, PrayerRequest
from rbac.models import AccessRole, RoleAssignment

MDP = "Motdepasse-test-1"


def attribuer(user, code, eglise=None):
    RoleAssignment.objects.create(user=user, role=AccessRole.objects.get(code=code), eglise=eglise)


def membre(username, eglise):
    u = make_user(username)
    f = fidele_of(u)
    f.eglise = eglise
    f.save()
    return u


class ConnexionTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.eglise = make_eglise("Cocody")

    def _csrf(self):
        self.client.get(reverse("console:csrf"))
        return self.client.cookies["csrftoken"].value

    def test_connexion_par_email_avec_csrf(self):
        u = make_user("secretaire", email="secretaire@example.com")
        attribuer(u, "secretaire", self.eglise)
        token = self._csrf()
        r = self.client.post(reverse("console:login"), {"email": "Secretaire@example.com", "password": MDP},
                             content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(r.status_code, 200, r.content)
        data = r.json()
        self.assertEqual(data["permissions"]["fideles.view"], [self.eglise.pk])
        self.assertFalse(data["national"])
        modules = {m["code"]: m for m in data["navigation"]}
        self.assertEqual(sorted(modules), ["communication", "dashboard", "evenements", "fideles", "formation", "rapports"])
        # compte non staff : uniquement les écrans React, jamais de lien vers l'ancien back-office
        self.assertTrue(all(i["kind"] == "spa" for m in modules.values() for i in m["items"]))
        self.assertEqual(self.client.get(reverse("console:session")).status_code, 200)

    def test_connexion_sans_jeton_csrf_refusee(self):
        make_user("x", staff=True)
        r = self.client.post(reverse("console:login"), {"email": "x@example.com", "password": MDP},
                             content_type="application/json")
        self.assertEqual(r.status_code, 403)

    def test_compte_sans_acces_et_mauvais_mot_de_passe(self):
        make_user("fidele", email="fidele@example.com")
        token = self._csrf()
        r = self.client.post(reverse("console:login"), {"email": "fidele@example.com", "password": MDP},
                             content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(r.status_code, 403)
        r = self.client.post(reverse("console:login"), {"email": "fidele@example.com", "password": "faux"},
                             content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(r.status_code, 400)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_session_anonyme_refusee_et_deconnexion(self):
        self.assertIn(self.client.get(reverse("console:session")).status_code, (401, 403))
        staff = make_user("op", staff=True)
        self.client.force_login(staff)
        session = self.client.get(reverse("console:session")).json()
        self.assertTrue(session["legacy_access"])
        self.assertEqual(session["legacy_backoffice_url"], "/back-office/")
        modules = {m["code"]: m for m in session["navigation"]}
        self.assertIn("fideles", modules)
        self.assertEqual(modules["fideles"]["items"][0], {"label": "Référentiel", "kind": "spa", "href": "/fideles"})
        self.assertIn({"label": "Ancienne interface", "kind": "legacy", "href": reverse("membres")},
                      modules["fideles"]["items"])
        token = self.client.cookies["csrftoken"].value if "csrftoken" in self.client.cookies else self._csrf()
        self.assertEqual(self.client.post(reverse("console:logout"), HTTP_X_CSRFTOKEN=token).status_code, 204)
        self.assertIn(self.client.get(reverse("console:session")).status_code, (401, 403))


class TableauDeBordTests(TestCase):
    def setUp(self):
        envoi = mock.patch("fidele.signals.send_to_topic")  # pas de push Firebase en test
        envoi.start()
        self.addCleanup(envoi.stop)
        self.a, self.b = make_eglise("Cocody"), make_eglise("Yopougon")
        for i in range(3):
            membre(f"a{i}", self.a)
        for i in range(5):
            membre(f"b{i}", self.b)
        cat = DonationCategory.objects.create(code="dime", name="Dîme")
        donateur = membre("donateur_a", self.a)
        Donation.objects.create(user=donateur, category=cat, amount=5000, reference="r1", status="success",
                                paid_at=timezone.now())
        Donation.objects.create(user=membre("donateur_b", self.b), category=cat, amount=7000, reference="r2",
                                status="success", paid_at=timezone.now())
        Donation.objects.create(category=cat, amount=1000, reference="r3", status="success", paid_at=timezone.now())
        PrayerRequest.objects.create(user=donateur, title="Santé", content="…")

    def kpis(self, user, **params):
        self.client.force_login(user)
        r = self.client.get(reverse("console:dashboard"), params)
        self.assertEqual(r.status_code, 200, r.content)
        return {k["code"]: k for k in r.json()["kpis"]}, r.json()

    def test_admin_local_ne_voit_que_son_assemblee(self):
        u = make_user("admin_a")
        attribuer(u, "admin_local", self.a)
        k, data = self.kpis(u)
        self.assertEqual(k["effectif"]["value"], 4)  # 3 membres + 1 donateur de A
        self.assertEqual(k["dons"]["value"], 5000)
        self.assertNotIn("prieres", k)  # pas d'accès pastoral
        self.assertEqual([e["id"] for e in data["filters"]["eglises"]], [self.a.pk])
        self.assertEqual(k["effectif"]["href"], "/console/fideles")  # écran React (aucun lien vers l'ancien web)
        self.assertIsNone(k["dons"].get("href"))  # module non migré : lien réservé au staff
        self.assertEqual(self.client.get(reverse("console:dashboard"), {"eglise": self.b.pk}).status_code, 403)

    def test_tresorier_et_pasteur(self):
        t = make_user("tresorier_b")
        attribuer(t, "tresorier", self.b)
        k, _ = self.kpis(t)
        self.assertEqual(k["dons"]["value"], 7000)
        self.assertNotIn("effectif", k)
        p = make_user("pasteur_a")
        attribuer(p, "pasteur", self.a)
        k, _ = self.kpis(p)
        self.assertEqual(k["prieres"]["value"], 1)
        self.assertNotIn("dons", k)

    def test_national_filtre_et_courbes(self):
        staff = make_user("national", staff=True)
        k, data = self.kpis(staff)
        self.assertEqual(k["effectif"]["value"], 11)  # 10 membres + la fiche du compte staff (sans assemblée)
        self.assertEqual(k["dons"]["value"], 13000)  # y compris le don sans compte
        self.assertEqual(k["assemblees"]["value"], 2)
        self.assertEqual(len(data["series"]["mois"]), 12)
        self.assertEqual(sum(next(c for c in data["series"]["courbes"] if c["code"] == "nouveaux")["values"]), 11)
        k, _ = self.kpis(staff, eglise=self.b.pk)
        self.assertEqual(k["effectif"]["value"], 6)

    def test_filtres_invalides_et_acces(self):
        self.client.force_login(make_user("staff_f", staff=True))
        self.assertEqual(self.client.get(reverse("console:dashboard"), {"periode": 12}).status_code, 400)
        self.assertEqual(self.client.get(reverse("console:dashboard"), {"eglise": "x"}).status_code, 400)
        self.client.force_login(make_user("simple"))
        self.assertEqual(self.client.get(reverse("console:dashboard")).status_code, 403)


class FlagsApiTests(TestCase):
    def test_flags_pour_le_mobile_jwt(self):
        api = APIClient()
        api.force_authenticate(make_user("mobile"))
        r = api.get(reverse("console:flags"))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["prieres"])
        self.assertFalse(r.json()["messagerie"])


class PwaTests(TestCase):
    def setUp(self):
        self.dist = Path(tempfile.mkdtemp(prefix="console-dist-"))
        (self.dist / "assets").mkdir()
        (self.dist / "index.html").write_text("<!doctype html><div id=root></div>")
        (self.dist / "assets" / "app-abc123.js").write_text("console.log(1)")
        (self.dist / "manifest.webmanifest").write_text("{}")

    def tearDown(self):
        shutil.rmtree(self.dist, ignore_errors=True)

    def test_service_de_la_pwa(self):
        with override_settings(CONSOLE_DIST_DIR=self.dist):
            r = self.client.get("/console/")
            self.assertEqual(r.status_code, 200)
            self.assertIn("frame-ancestors 'none'", r["Content-Security-Policy"])
            self.assertIn("no-cache", r["Cache-Control"])
            self.assertEqual(self.client.get("/console/fideles/123").status_code, 200)  # routage client
            asset = self.client.get("/console/assets/app-abc123.js")
            self.assertEqual(asset.status_code, 200)
            self.assertIn("immutable", asset["Cache-Control"])
            self.assertEqual(self.client.get("/console/manifest.webmanifest")["Content-Type"],
                             "application/manifest+json")
            self.assertEqual(self.client.get("/console/assets/absent.js").status_code, 404)
            self.assertEqual(self.client.get("/console/../manage.py").status_code, 404)

    def test_build_absente(self):
        with override_settings(CONSOLE_DIST_DIR=self.dist / "absent"):
            self.assertEqual(self.client.get("/console/").status_code, 503)


class RacineConsoleTests(TestCase):
    """La console est l'administration par défaut : la racine y redirige ; l'ancien back-office reste servi."""

    def test_racine_redirige_vers_la_console(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/console/")

    def test_ancien_back_office_sous_back_office(self):
        self.assertEqual(reverse("home"), "/back-office/")
        anonyme = self.client.get("/back-office/")
        self.assertEqual(anonyme.status_code, 302)
        self.assertTrue(anonyme["Location"].startswith(reverse("account_login") + "?next="), anonyme["Location"])
        self.client.force_login(make_user("operateur-racine", staff=True))
        self.assertEqual(self.client.get("/back-office/").status_code, 200)

"""Lot 10 — non-régression transversale : balayage de toutes les routes GET de l'API sous sept profils (aucune
erreur serveur), confidentialité des demandes de prière privées (INN-09)."""
import re
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import URLPattern, URLResolver, get_resolver, reverse
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from fidele.models import PrayerRequest
from rbac.models import AccessRole, FeatureFlag, RoleAssignment

CONVERTISSEURS = re.compile(r"<(?:(\w+):)?(\w+)>")
EXCLUS = ("admin/", "console/", "portail/", "media/", "static/", "attestations/", "certificats/", "swagger", "redoc")


def routes(resolver=None, prefixe=""):
    for p in (resolver or get_resolver()).url_patterns:
        motif = prefixe + str(p.pattern)
        if isinstance(p, URLResolver):
            yield from routes(p, motif)
        elif isinstance(p, URLPattern):
            yield motif


def chemin(motif):
    if motif.startswith("^") or "(?P" in motif:
        return None  # motifs regex (anciennes vues) : ignorés
    return "/" + CONVERTISSEURS.sub(lambda m: "999999" if m.group(1) == "int" else "inexistant", motif)


@override_settings(PAYSTACK_SECRET_KEY="sk_test_lot10", ANTHROPIC_API_KEY="")
class BalayageTests(TestCase):
    def setUp(self):
        FeatureFlag.objects.update(enabled=True)
        self.eglise = make_eglise("ABMCI Cocody")

    def compte(self, nom, role=None, national=False):
        u = make_user(nom)
        f = fidele_of(u)
        f.eglise = self.eglise
        f.save()
        if role:
            RoleAssignment.objects.create(user=u, role=AccessRole.objects.get(code=role), eglise=None if national else self.eglise)
        return u

    def test_aucune_erreur_serveur_sur_les_routes_get(self):
        chemins = sorted({c for c in map(chemin, routes()) if c and c.startswith("/api") and not c.startswith(tuple("/" + e for e in EXCLUS))})
        self.assertGreater(len(chemins), 250)
        anonyme = APIClient()
        anonyme.raise_request_exception = False
        profils = {"anonyme": anonyme}
        for nom, role, national in [("national", "admin_national", True), ("local", "admin_local", False), ("pasteur", "pasteur", False),
                                    ("secretaire", "secretaire", False), ("tresorier", "tresorier", False), ("membre", None, False)]:
            u = self.compte(f"balayage-{nom}", role, national)
            c = APIClient()
            c.raise_request_exception = False  # collecter toutes les erreurs 500 plutôt que s'arrêter à la première
            c.force_login(u)  # session (console, portail)
            c.force_authenticate(u)  # et JWT (application)
            profils[nom] = c
        erreurs = []
        with mock.patch("requests.get", side_effect=AssertionError("appel réseau interdit")), \
                mock.patch("requests.post", side_effect=AssertionError("appel réseau interdit")):
            for nom, c in profils.items():
                for ch in chemins:
                    try:
                        r = c.get(ch)
                    except AssertionError as e:
                        erreurs.append(f"{nom} {ch} : {e}")
                        continue
                    if r.status_code >= 500:
                        erreurs.append(f"{nom} {ch} : {r.status_code}")
        self.assertEqual(erreurs, [], "\n" + "\n".join(erreurs))


class PrierePriveeTests(TestCase):
    def setUp(self):
        FeatureFlag.objects.filter(code__in=["prieres", "portail"]).update(enabled=True)
        self.cocody, self.yop = make_eglise("ABMCI Cocody"), make_eglise("ABMCI Yopougon")
        self.auteur, self.autre = self.membre("auteur", self.cocody), self.membre("autre", self.cocody)

    def membre(self, nom, eglise, role=None):
        u = make_user(f"priv-{nom}")
        f = fidele_of(u)
        f.eglise = eglise
        f.save()
        if role:
            RoleAssignment.objects.create(user=u, role=AccessRole.objects.get(code=role), eglise=eglise)
        return u.__class__.objects.get(pk=u.pk)

    def test_demande_privee_reservee_a_l_auteur_et_aux_pasteurs(self):
        pasteur, pasteur_yop = self.membre("pasteur", self.cocody, "pasteur"), self.membre("pasteur-yop", self.yop, "pasteur")
        with mock.patch("fidele.signals.send_to_topic") as topic, \
                mock.patch("abmci.services.notifications.push_inapp_notification") as push, \
                self.captureOnCommitCallbacks(execute=True):
            c = APIClient()
            c.force_authenticate(self.auteur)
            r = c.post("/api/prayer-requests/", {"title": "Épreuve familiale", "content": "Situation délicate", "prive": True})
        self.assertEqual(r.status_code, 201, r.content)
        topic.assert_not_called()  # jamais diffusée
        self.assertEqual(push.call_args.args[0], {pasteur.pk})
        self.assertNotIn("délicate", str(push.call_args))
        PrayerRequest.objects.create(user=self.autre, title="Publique", content="Merci de prier")
        voir = APIClient()
        voir.force_authenticate(self.autre)
        donnees = voir.get("/api/prayer-requests/").json()
        titres = [p["title"] for p in (donnees["results"] if isinstance(donnees, dict) else donnees)]
        self.assertEqual(titres, ["Publique"])
        moi = APIClient()
        moi.force_authenticate(self.auteur)
        mes = moi.get("/api/prayer-requests/").json()
        self.assertIn("Épreuve familiale", str(mes))
        portail = APIClient()
        portail.force_login(self.autre)
        self.assertNotIn("Épreuve familiale", str(portail.get(reverse("portail:prieres")).json()))
        console = APIClient()
        console.force_login(pasteur)
        self.assertIn("Épreuve familiale", str(console.get(reverse("console:prieres")).json()))
        console.force_login(pasteur_yop)
        self.assertNotIn("Épreuve familiale", str(console.get(reverse("console:prieres")).json()))


class AnonymisationTests(TestCase):
    """Commande de préparation du staging : refus hors environnement explicite, identités et contenus remplacés."""

    def test_refus_puis_anonymisation(self):
        import os
        from django.core.management import CommandError, call_command
        eglise = make_eglise("ABMCI Yopougon")
        u = make_user("kouassi.jean")
        f = fidele_of(u)
        f.phone, f.eglise = "+2250700000001", eglise
        f.save()
        PrayerRequest.objects.create(user=u, title="Santé", content="Guérison de ma mère", prive=True)
        for env in ("", "prod", "production"):
            with mock.patch.dict(os.environ, {"DJANGO_ENV": env}), self.assertRaises(CommandError):
                call_command("anonymiser_base", "--copie-confirmee")
        with mock.patch.dict(os.environ, {"DJANGO_ENV": "staging"}):
            with self.assertRaises(CommandError):
                call_command("anonymiser_base")  # sans confirmation explicite
            call_command("anonymiser_base", "--copie-confirmee", stdout=open(os.devnull, "w"))
        u.refresh_from_db()
        f.refresh_from_db()
        self.assertNotIn("kouassi", (u.username + u.email + u.first_name + u.last_name).lower())
        self.assertFalse(u.has_usable_password())
        self.assertIsNone(f.phone)
        self.assertEqual(f.eglise, eglise)  # rattachements conservés
        p = PrayerRequest.objects.get()
        self.assertNotIn("mère", p.content)
        self.assertTrue(p.prive)


class SupervisionTests(TestCase):
    def test_healthcheck_profond(self):
        r = self.client.get("/healthz/profond")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json(), {"statut": "ok", "base": "ok", "cache": "ok", "stockage_prive": "ok"})
        with mock.patch("django.core.cache.cache.get", return_value=None):
            r = self.client.get("/healthz/profond")
        self.assertEqual((r.status_code, r.json()["cache"]), (503, "ko"))
        self.assertEqual(self.client.get("/healthz").status_code, 200)


@override_settings(PAYSTACK_SECRET_KEY="sk_test_lot10_dons")
class ChaineDonTests(TestCase):
    """Paiement → webhook signé → confirmation → notification → reçu (donateur seul) → console (périmètre, export)."""

    def setUp(self):
        from emploi.tests import BaseModules
        self.b = BaseModules()
        self.b.setUp()
        from fidele.models import DonationCategory
        self.cat = DonationCategory.objects.create(name="Dîme")

    def webhook(self, reference, montant):
        import hashlib, hmac, json
        corps = json.dumps({"event": "charge.success", "data": {"reference": reference, "status": "success",
                                                                 "amount": montant, "currency": "XOF"}})
        sig = hmac.new(b"sk_test_lot10_dons", corps.encode(), hashlib.sha512).hexdigest()
        with mock.patch("abmci.services.notifications.push_inapp_notification", return_value=(1, 0)) as push, \
                self.captureOnCommitCallbacks(execute=True):
            r = APIClient().post("/api/paystack/webhook/", corps, content_type="application/json",
                                 HTTP_X_PAYSTACK_SIGNATURE=sig)
        return r, push

    def test_verification_manuelle_previent_une_fois_et_page_de_retour_locale(self):
        from fidele.models import Donation
        donateur = self.b.membre("cocody")
        Donation.objects.create(user=donateur, category=self.cat, amount=5000, reference="DON-VERIF-1")
        reponse = mock.Mock(status_code=200)
        reponse.json.return_value = {"status": True, "data": {"status": "success", "amount": 500000}}
        with mock.patch("api.views.ps_verify", return_value=reponse), \
                mock.patch("abmci.services.notifications.push_inapp_notification", return_value=(1, 0)) as push, \
                self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(APIClient().get("/api/donations/verify/DON-VERIF-1/").json(), {"status": "success"})
            APIClient().get("/api/donations/verify/DON-VERIF-1/")  # déjà confirmé : rien de plus
        self.assertEqual(push.call_count, 1)
        # Le webhook arrivé ensuite ne renotifie pas
        _, push2 = self.webhook("DON-VERIF-1", 500000)
        push2.assert_not_called()
        # Page de retour Paystack : liens sur l'hôte courant, vrai identifiant Play Store, pas de lien fictif
        html = APIClient().get("/api/donations/thanks/?reference=DON-VERIF-1&status=success").content.decode()
        self.assertIn("http://testserver/api/donations/verify/DON-VERIF-1/", html)
        self.assertIn("id=com.allianceconnect.app", html)
        for fictif in ("com.your.app", "idXXXXXXXXXX", "administration.abmci.com", "thanks-app"):
            self.assertNotIn(fictif, html)

    def test_lien_de_reinitialisation_reste_sur_l_hote(self):
        html = APIClient().get("/api/auth/password/reset/confirm/q/dipx8w-8f727ef0/").content.decode()
        self.assertIn("http://testserver/app/reset-password?uid=q", html)
        self.assertNotIn("administration.abmci.com", html)

    def test_chaine_complete(self):
        from fidele.models import Donation
        donateur = self.b.membre("cocody")
        autre = self.b.membre("yop")
        d = Donation.objects.create(user=donateur, category=self.cat, amount=5000, reference="DON-E2E-1")
        Donation.objects.create(user=autre, category=self.cat, amount=2000, reference="DON-E2E-2")
        # Montant incohérent : ignoré
        r, push = self.webhook("DON-E2E-1", 1)
        d.refresh_from_db()
        self.assertEqual((r.status_code, d.status), (200, "pending"))
        r, push = self.webhook("DON-E2E-1", 500000)
        d.refresh_from_db()
        self.assertEqual((d.status, push.call_args.args[0]), ("success", [donateur.pk]))
        self.assertIn("5 000 F CFA", push.call_args.kwargs["body"])
        # Rejeu du même webhook : aucune seconde notification
        _, push2 = self.webhook("DON-E2E-1", 500000)
        push2.assert_not_called()
        mes = self.b.jwt(donateur).get("/api/donations/mes-dons/").json()
        self.assertEqual((mes[0]["statut"], mes[0]["recu"]), ("success", "/api/donations/DON-E2E-1/recu/"))
        pdf = self.b.jwt(donateur).get("/api/donations/DON-E2E-1/recu/")
        self.assertEqual((pdf.status_code, pdf["Content-Type"], pdf.content[:5]), (200, "application/pdf", b"%PDF-"))
        self.assertEqual(self.b.jwt(autre).get("/api/donations/DON-E2E-1/recu/").status_code, 404)
        self.assertEqual(self.b.jwt(autre).get("/api/donations/DON-E2E-2/recu/").status_code, 404)  # non confirmé
        # Console : trésorier local de Cocody → seulement les dons de son assemblée ; export réservé
        tresorier = self.b.membre("cocody", role="tresorier")
        vue = self.b.session(tresorier).get("/api/v2/console/finances/dons/").json()
        self.assertEqual([x["reference"] for x in vue["results"]], ["DON-E2E-1"])
        self.assertEqual(vue["totaux"]["success"], {"nombre": 1, "montant": 5000})
        csv = self.b.session(tresorier).get("/api/v2/console/finances/dons/?export=csv")
        self.assertEqual(csv.status_code, 200)
        self.assertIn("DON-E2E-1", csv.content.decode())
        secretaire = self.b.membre("cocody", role="secretaire")
        self.assertEqual(self.b.session(secretaire).get("/api/v2/console/finances/dons/").status_code, 403)
        national = self.b.membre(role="admin_national", national=True)
        tous = self.b.session(national).get("/api/v2/console/finances/dons/?statut=pending").json()
        self.assertEqual([x["reference"] for x in tous["results"]], ["DON-E2E-2"])


class NotificationCommentaireTests(TestCase):
    def test_auteur_prevenu_sans_contenu_et_pas_pour_soi(self):
        from communaute.models import Publication
        auteur, autre = make_user("auteur.pub"), make_user("lecteur.pub")
        autre.first_name = "Marc"
        autre.save()
        FeatureFlag.objects.filter(code="reseau_social").update(enabled=True)
        p = Publication.objects.create(auteur=auteur, texte="Témoignage")
        c = APIClient()
        c.force_authenticate(autre)
        with mock.patch("abmci.services.notifications.push_inapp_notification", return_value=(1, 0)) as push, \
                self.captureOnCommitCallbacks(execute=True):
            r = c.post(f"/api/v2/communaute/publications/{p.pk}/commentaires/", {"texte": "Amen, très touchant"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(push.call_args.args[0], [auteur.pk])
        self.assertEqual(push.call_args.kwargs["body"], "Marc a commenté votre publication.")
        c.force_authenticate(auteur)
        with mock.patch("abmci.services.notifications.push_inapp_notification") as push, \
                self.captureOnCommitCallbacks(execute=True):
            c.post(f"/api/v2/communaute/publications/{p.pk}/commentaires/", {"texte": "Merci"}, format="json")
        push.assert_not_called()


class PaginationPrieresTests(TestCase):
    """Le fil de prière respecte ?page_size (borné à 100) ; sans paramètre, 100 par page comme avant."""

    def test_page_size_respecte_et_borne(self):
        u = make_user("pagination-prieres")
        PrayerRequest.objects.bulk_create([PrayerRequest(user=u, title=f"P{i}", content="c") for i in range(105)])
        c = APIClient()
        c.force_authenticate(u)
        self.assertEqual(len(c.get("/api/prayer-requests/?page=1&page_size=10").json()["results"]), 10)
        page2 = c.get("/api/prayer-requests/?page=2&page_size=10").json()
        self.assertEqual(len(page2["results"]), 10)
        self.assertEqual(page2["count"], 105)
        self.assertEqual(len(c.get("/api/prayer-requests/").json()["results"]), 100)
        self.assertEqual(len(c.get("/api/prayer-requests/?page_size=500").json()["results"]), 100)

"""Lot 05, vague 2 : espace membre web complet — fil, prières, messagerie (WebSocket par ticket), dons,
entraide — et prédications. Vérifie aussi que les routes mobiles restent strictement inchangées."""
import shutil
import tempfile
from unittest import mock

from asgiref.sync import async_to_sync
from channels.routing import URLRouter
from django.core import signing
from django.core.cache import cache
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from abmci.factories import fidele_of, make_eglise, make_user
from console.tests_lot04_vague2 import WebsocketCommunicator
from fidele.models import (Donation, DonationCategory, PrayerComment, PrayerRequest, ProblemCategory,
                           ProblemReport)
from messagerie.routing import websocket_urlpatterns
from rbac.models import AccessRole, FeatureFlag, RoleAssignment

from .membre import SEL_TICKET_WS
from .models import ParametresPortail

MEDIA = tempfile.mkdtemp(prefix="abmci-portail-v2-media-")
FLUX = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/"
      xmlns="http://www.w3.org/2005/Atom">
 <entry><yt:videoId>abcDEF12345</yt:videoId><title>Culte du dimanche</title>
  <published>2026-11-22T10:00:00+00:00</published>
  <media:group><media:description>Pr\xc3\xa9dication sur la foi</media:description></media:group></entry>
 <entry><yt:videoId>&quot;&gt;&lt;script&gt;</yt:videoId><title>Pi\xc3\xa8ge</title></entry>
</feed>"""


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


def activer(*codes, actif=True):
    FeatureFlag.objects.filter(code__in=codes).update(enabled=actif)


@override_settings(MEDIA_ROOT=MEDIA)
class Base(TestCase):
    def setUp(self):
        cache.clear()
        activer("portail")
        self.cocody = make_eglise("ABMCI Cocody")
        self.n = 0

    def membre(self, prenom="Awa", eglise="defaut"):
        self.n += 1
        u = make_user(f"m{self.n}")
        u.first_name, u.last_name = prenom, "Koné"
        u.save()
        f = fidele_of(u)
        f.eglise = self.cocody if eglise == "defaut" else eglise
        f.save()
        return u.__class__.objects.get(pk=u.pk)

    def web(self, user, csrf=False):
        c = APIClient(enforce_csrf_checks=csrf)
        c.force_login(user)
        return c


class SessionEtCloisonnementTests(Base):
    def test_espaces_selon_les_flags(self):
        activer("reseau_social", "messagerie", actif=False)
        u = self.membre()
        espaces = self.web(u).get(reverse("portail:session")).json()["membre"]["espaces"]
        self.assertEqual(espaces, {"fil": False, "prieres": True, "messagerie": False, "dons": True, "entraide": True,
                                   "rendez_vous": False, "parcours": False, "journal": False, "salons_priere": False,
                                   "solidarite": False, "benevolat": False, "emploi": False,
                                   "business": False, "billets": False, "academy": False,
                                   "quiz": False, "kids": False, "mentorat": False,
                                   "assistant": False})
        sans_assemblee = self.membre("Paul", eglise=None)
        self.assertFalse(self.web(sans_assemblee).get(reverse("portail:session")).json()["membre"]["espaces"]["entraide"])

    def test_fil_web_en_session_avec_csrf(self):
        activer("reseau_social")
        u = self.membre()
        c = APIClient(enforce_csrf_checks=True)
        c.force_login(u)
        url = reverse("portail:fil")
        self.assertEqual(c.post(url, {"texte": "Bonjour"}, format="json").status_code, 403)  # sans jeton CSRF
        c.get(reverse("portail:csrf"))
        r = c.post(url, {"texte": "Bonjour"}, format="json", HTTP_X_CSRFTOKEN=c.cookies["csrftoken"].value)
        self.assertEqual(r.status_code, 201, r.content)
        fil = c.get(url)
        self.assertEqual(fil.json()["results"][0]["texte"], "Bonjour")
        self.assertIn("no-cache", fil["Cache-Control"])
        self.assertEqual(fil["X-Robots-Tag"], "noindex, nofollow")

    def test_routes_mobiles_inchangees_et_jwt_refuse_sur_le_web(self):
        activer("reseau_social")
        u = self.membre()
        jwt = APIClient(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(u)}")
        self.assertEqual(jwt.get(reverse("console:fil")).status_code, 200)  # application : JWT
        self.assertEqual(jwt.get(reverse("portail:fil")).status_code, 403)  # portail : session seulement
        self.assertIn(self.web(u).get(reverse("console:fil")).status_code, (401, 403))  # pas de session côté mobile

    def test_invitation_creee_depuis_l_application_avec_le_jwt(self):
        u = self.membre()
        jwt = APIClient(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(u)}")
        r = jwt.post(reverse("portail:invitations"), {"message": "Viens dimanche"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertIn("/portail/i/", r.json()["url"])
        activer("portail", actif=False)  # portail fermé : l'application masque le bouton, l'API refuse
        self.assertEqual(jwt.post(reverse("portail:invitations"), {}, format="json").status_code, 404)

    def test_fil_ferme_par_flag_et_portail_ferme(self):
        activer("reseau_social", actif=False)
        u = self.membre()
        self.assertEqual(self.web(u).get(reverse("portail:fil")).status_code, 403)
        activer("reseau_social")
        activer("portail", actif=False)
        self.assertEqual(self.web(u).get(reverse("portail:fil")).status_code, 404)


@mock.patch("fidele.signals.send_to_topic")  # aucune notification Firebase en test
class PrieresTests(Base):
    def test_visibilite_anonymat_et_moderation(self, _push):
        auteur, lecteur = self.membre("Awa"), self.membre("Jean")
        PrayerRequest.objects.create(user=auteur, title="Guérison", content="Pour ma mère", is_anonymous=True)
        PrayerRequest.objects.create(user=auteur, title="Masquée", content="x", masque=True)
        vue_lecteur = self.web(lecteur).get(reverse("portail:prieres")).json()
        self.assertEqual([p["titre"] for p in vue_lecteur["results"]], ["Guérison"])
        self.assertEqual(vue_lecteur["results"][0]["auteur"], "Anonyme")
        self.assertNotIn("@", str(vue_lecteur))
        vue_auteur = self.web(auteur).get(reverse("portail:prieres")).json()["results"]
        self.assertEqual(len(vue_auteur), 2)  # sa demande masquée reste visible pour lui
        self.assertEqual({p["auteur"] for p in vue_auteur}, {"Awa Koné"})

    def test_creer_prier_commenter_retirer(self, _push):
        a, b = self.membre("Awa"), self.membre("Jean")
        r = self.web(a).post(reverse("portail:prieres"), {"titre": "Examen", "contenu": "Priez pour moi", "type": "IN"},
                             format="json")
        self.assertEqual(r.status_code, 201, r.content)
        pk = r.json()["id"]
        amen = self.web(b).post(reverse("portail:priere-amen", args=[pk])).json()
        self.assertEqual(amen, {"a_prie": True, "amen": 1})
        self.assertEqual(self.web(b).post(reverse("portail:priere-amen", args=[pk])).json()["a_prie"], False)
        self.assertEqual(self.web(b).post(reverse("portail:priere-commentaires", args=[pk]), {"texte": "Je prie"},
                                          format="json").status_code, 201)
        self.assertEqual(PrayerComment.objects.filter(prayer_id=pk).count(), 1)
        self.assertEqual(self.web(b).delete(reverse("portail:priere", args=[pk])).status_code, 403)
        self.assertEqual(self.web(a).delete(reverse("portail:priere", args=[pk])).status_code, 204)

    def test_flag_prieres_desactive(self, _push):
        activer("prieres", actif=False)
        self.assertEqual(self.web(self.membre()).get(reverse("portail:prieres")).status_code, 404)


@override_settings(PAYSTACK_SECRET_KEY="sk_test_portail", PAYSTACK_ALLOWED_CURRENCIES={"XOF"})
class DonsTests(Base):
    def setUp(self):
        super().setUp()
        self.offrande = DonationCategory.objects.create(code="offrande", name="Offrande", min_amount=500,
                                                        max_amount=1_000_000)

    def paystack_init(self, url="https://checkout.paystack.com/abc"):
        reponse = mock.Mock(status_code=200)
        reponse.json.return_value = {"status": True, "data": {"authorization_url": url}}
        return mock.patch("portail.dons.ps_initialize", return_value=reponse)

    def test_don_puis_verification_serveur(self):
        u = self.membre()
        with self.paystack_init() as init:
            r = self.web(u).post(reverse("portail:dons"), {"categorie": self.offrande.pk, "montant": 5000}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["authorization_url"], "https://checkout.paystack.com/abc")
        args = init.call_args.args
        self.assertEqual(args[0], 500000)  # unités de base
        self.assertEqual(args[3], "http://testserver/portail/espace/dons")
        ref = r.json()["reference"]
        verif = mock.Mock(status_code=200)
        verif.json.return_value = {"status": True, "data": {"status": "success", "amount": 500000}}
        with mock.patch("portail.dons.ps_verify", return_value=verif), \
                mock.patch("abmci.services.notifications.push_inapp_notification", return_value=(1, 0)) as push, \
                self.captureOnCommitCallbacks(execute=True):
            d = self.web(u).get(reverse("portail:don-verifier", args=[ref])).json()
            self.web(u).get(reverse("portail:don-verifier", args=[ref]))  # déjà confirmé : pas de seconde notification
        self.assertEqual(d["statut"], "success")
        self.assertEqual(push.call_count, 1)
        self.assertEqual(push.call_args.args[0], [u.pk])
        don = self.web(u).get(reverse("portail:dons")).json()["dons"][0]
        self.assertEqual((don["reference"], don["recu"]), (ref, f"/api/v2/portail/dons/{ref}/recu/"))
        # Reçu PDF par session (même vue que l'application), réservé au donateur
        pdf = self.web(u).get(don["recu"])
        self.assertEqual((pdf.status_code, pdf["Content-Type"], pdf.content[:5]), (200, "application/pdf", b"%PDF-"))
        self.assertIn("no-store", pdf["Cache-Control"])
        self.assertEqual(self.web(self.membre("Paul")).get(don["recu"]).status_code, 404)
        self.assertEqual(APIClient().get(don["recu"]).status_code, 403)
        # Personne d'autre ne peut consulter ce don
        self.assertEqual(self.web(self.membre("Jean")).get(reverse("portail:don-verifier", args=[ref])).status_code, 404)

    def test_montant_paye_incoherent_reste_en_attente(self):
        u = self.membre()
        with self.paystack_init():
            ref = self.web(u).post(reverse("portail:dons"), {"categorie": self.offrande.pk, "montant": 5000},
                                   format="json").json()["reference"]
        verif = mock.Mock(status_code=200)
        verif.json.return_value = {"status": True, "data": {"status": "success", "amount": 100}}
        with mock.patch("portail.dons.ps_verify", return_value=verif):
            self.assertEqual(self.web(u).get(reverse("portail:don-verifier", args=[ref])).json()["statut"], "pending")

    def test_redirection_paystack_seulement(self):
        u = self.membre()
        with self.paystack_init(url="https://paystack.com.pirate.io/x"):
            r = self.web(u).post(reverse("portail:dons"), {"categorie": self.offrande.pk, "montant": 5000}, format="json")
        self.assertEqual(r.status_code, 502)
        self.assertFalse(Donation.objects.exists())

    def test_franc_cfa_propose_en_premier(self):
        with override_settings(PAYSTACK_ALLOWED_CURRENCIES={"NGN", "XOF"}):
            self.assertEqual(self.web(self.membre()).get(reverse("portail:dons")).json()["devises"], ["XOF", "NGN"])

    def test_bornes_de_la_categorie_et_paystack_indisponible(self):
        u = self.membre()
        r = self.web(u).post(reverse("portail:dons"), {"categorie": self.offrande.pk, "montant": 100}, format="json")
        self.assertEqual(r.status_code, 400)
        with mock.patch("portail.dons.ps_initialize", side_effect=OSError("réseau")):
            r = self.web(u).post(reverse("portail:dons"), {"categorie": self.offrande.pk, "montant": 5000}, format="json")
        self.assertEqual(r.status_code, 502)
        self.assertFalse(Donation.objects.exists())
        with override_settings(PAYSTACK_SECRET_KEY=""):
            self.assertEqual(self.web(u).post(reverse("portail:dons"), {"categorie": self.offrande.pk, "montant": 5000},
                                              format="json").status_code, 503)

    def test_don_anonyme_non_rattache_mais_verifiable_dans_la_session(self):
        u = self.membre()
        c = self.web(u)
        with self.paystack_init():
            ref = c.post(reverse("portail:dons"), {"categorie": self.offrande.pk, "montant": 5000, "anonyme": True},
                         format="json").json()["reference"]
        don = Donation.objects.get(reference=ref)
        self.assertIsNone(don.user_id)
        self.assertEqual(don.meta, {"source": "portail"})
        verif = mock.Mock(status_code=200)
        verif.json.return_value = {"status": True, "data": {"status": "abandoned"}}
        with mock.patch("portail.dons.ps_verify", return_value=verif):
            self.assertEqual(c.get(reverse("portail:don-verifier", args=[ref])).json()["statut"], "abandoned")
        self.assertEqual(c.get(reverse("portail:dons")).json()["dons"], [])  # historique : dons nominatifs seulement


class EntraideTests(Base):
    def test_demande_d_aide_rattachee_a_l_assemblee(self):
        cat = ProblemCategory.objects.create(name="Maladie / Visite / Soutien")
        u, autre = self.membre("Awa"), self.membre("Jean")
        ProblemReport.objects.create(reporter=fidele_of(autre), eglise=self.cocody, title="Autre", description="x")
        r = self.web(u).post(reverse("portail:entraide"), {"categorie": cat.pk, "titre": "Hospitalisation",
                                                           "description": "Ma mère est hospitalisée"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        rapport = ProblemReport.objects.get(pk=r.json()["id"])
        self.assertEqual((rapport.eglise_id, rapport.reporter.user_id), (self.cocody.pk, u.pk))
        demandes = self.web(u).get(reverse("portail:entraide")).json()["demandes"]
        self.assertEqual([d["titre"] for d in demandes], ["Hospitalisation"])  # jamais celles des autres
        rapport.mark_resolved("Visite faite par le pasteur")
        self.assertEqual(self.web(u).get(reverse("portail:entraide")).json()["demandes"][0]["reponse"],
                         "Visite faite par le pasteur")

    def test_sans_assemblee(self):
        u = self.membre(eglise=None)
        self.assertEqual(self.web(u).get(reverse("portail:entraide")).status_code, 403)


class PredicationsTests(Base):
    def test_non_configure(self):
        d = self.client.get(reverse("portail:predications")).json()
        self.assertEqual((d["configure"], d["videos"]), (False, []))

    def test_flux_youtube_lu_filtre_et_mis_en_cache(self):
        ParametresPortail.objects.update_or_create(pk=1, defaults={"youtube_chaine": "UC" + "a" * 22})
        reponse = mock.Mock(status_code=200, content=FLUX)
        with mock.patch("portail.medias.requests.get", return_value=reponse) as get:
            d = self.client.get(reverse("portail:predications")).json()
            self.client.get(reverse("portail:predications"))
        self.assertEqual(get.call_count, 1)  # deuxième appel servi par le cache
        self.assertEqual([v["id"] for v in d["videos"]], ["abcDEF12345"])  # identifiant invalide écarté
        self.assertEqual(d["videos"][0]["miniature"], "https://i.ytimg.com/vi/abcDEF12345/hqdefault.jpg")
        self.assertEqual(d["direct"], "https://www.youtube.com/channel/UC" + "a" * 22 + "/live")
        html = self.client.get("/portail/predications").content.decode()
        self.assertIn("Culte du dimanche", html)
        self.assertIn("frame-src https://www.youtube-nocookie.com",
                      self.client.get("/portail/predications")["Content-Security-Policy"])

    def test_youtube_indisponible_sans_erreur(self):
        ParametresPortail.objects.update_or_create(pk=1, defaults={"youtube_chaine": "UC" + "b" * 22})
        with mock.patch("portail.medias.requests.get", side_effect=OSError("réseau")):
            d = self.client.get(reverse("portail:predications")).json()
        self.assertEqual((d["configure"], d["disponible"]), (True, False))
        self.assertEqual(self.client.get(reverse("portail:accueil")).json()["predications"], [])

    def test_parametres_console_reserves_au_national(self):
        local = self.membre("Local")
        RoleAssignment.objects.create(user=local, role=AccessRole.objects.get(code="admin_local"), eglise=self.cocody)
        url = reverse("console:portail-parametres")
        self.assertFalse(self.web(local).get(url).json()["modifiable"])
        self.assertEqual(self.web(local).patch(url, {"lien_facebook": "https://facebook.com/abmci"},
                                               format="json").status_code, 403)
        national = self.membre("National")
        RoleAssignment.objects.create(user=national, role=AccessRole.objects.get(code="admin_national"))
        self.assertEqual(self.web(national).patch(url, {"youtube_chaine": "pas-un-id"}, format="json").status_code, 400)
        r = self.web(national).patch(url, {"email_contact": "contact@abmci.org"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.client.get(reverse("portail:accueil")).json()["contact"]["email"], "contact@abmci.org")


class TicketWebSocketTests(TransactionTestCase):
    def test_ticket_de_session_authentifie_le_websocket(self):
        for code in ("portail", "messagerie"):  # une TransactionTestCase précédente a pu vider la table
            FeatureFlag.objects.update_or_create(code=code, defaults={"label": code, "enabled": True})
        u = make_user("wsweb")
        c = APIClient()
        c.force_login(u)
        ticket = c.get(reverse("portail:messagerie-ticket")).json()["ticket"]
        # Signature valide mais horodatée d'il y a 2 minutes (validité : 60 s)
        with mock.patch("django.core.signing.time.time", return_value=timezone.now().timestamp() - 120):
            vieux = signing.dumps({"u": u.pk}, salt=SEL_TICKET_WS)

        async def scenario():
            com = WebsocketCommunicator(URLRouter(websocket_urlpatterns), "/ws/messagerie/")
            await com.connect()
            await com.send_json_to({"type": "auth", "ticket": ticket})
            self.assertEqual(await com.receive_json_from(timeout=3), {"type": "pret"})
            await com.disconnect()
            for faux in (vieux, ticket + "x", signing.dumps({"u": u.pk}, salt="autre")):
                intrus = WebsocketCommunicator(URLRouter(websocket_urlpatterns), "/ws/messagerie/")
                await intrus.connect()
                await intrus.send_json_to({"type": "auth", "ticket": faux})
                sortie = await intrus.receive_output(timeout=3)
                self.assertEqual((sortie["type"], sortie.get("code")), ("websocket.close", 4401))

        async_to_sync(scenario)()
        FeatureFlag.objects.filter(code="messagerie").update(enabled=False)
        self.assertEqual(c.get(reverse("portail:messagerie-ticket")).status_code, 404)

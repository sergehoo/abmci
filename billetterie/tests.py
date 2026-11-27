"""Lot 07, vague 2 — Billetterie (INN-14) : gratuit/payant, quotas, réservation temporaire, webhook signé et
vérification serveur idempotents, expiration, échec, remboursement, rapprochement, QR signé et anti-double scan,
concurrence (quotas et scans)."""
import hashlib
import hmac
import json
import threading
from datetime import timedelta
from unittest import mock

from django.db import connection
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from abmci.factories import make_eglise, make_user
from emploi.tests import MEDIA, PUSH, BaseModules
from event.models import Evenement, ParticipationEvenement
from rbac.models import FeatureFlag

from . import services
from .models import Billet, CategorieBillet, Commande

CLE = "sk_test_l07v2"
URL_PAYSTACK = "https://checkout.paystack.com/test-l07v2"


def reponse(code=200, **corps):
    r = mock.Mock(status_code=code)
    r.json.return_value = corps
    return r


def init_ok(*args, **kwargs):
    return reponse(status=True, data={"authorization_url": URL_PAYSTACK})


def evenement(eglise, **extra):
    debut = timezone.now() + timedelta(days=10)
    return Evenement.objects.create(**{"titre": "Concert de louange", "date_debut": debut,
                                       "date_fin": debut + timedelta(hours=4), "lieu": "Palais de la culture",
                                       "description": "Soirée", "eglise": eglise, "public": True, **extra})


class BilletterieTests(BaseModules):
    def setUp(self):
        super().setUp()
        self.e = evenement(self.cocody)
        self.gratuit = CategorieBillet.objects.create(evenement=self.e, nom="Entrée libre", prix=0, quota=50)
        self.vip = CategorieBillet.objects.create(evenement=self.e, nom="VIP", prix=5000, quota=2, max_par_commande=2)
        self.acheteur = self.membre(eglise=None)

    def commander(self, user, lignes, client=None):
        c = client or self.jwt(user)
        with mock.patch("billetterie.api.ps_initialize", side_effect=init_ok), \
                mock.patch(PUSH, return_value=(1, 0)), self.captureOnCommitCallbacks(execute=True):
            return c.post(reverse("billetterie:commander", args=[self.e.code]),
                          {"lignes": [{"categorie": k, "quantite": v} for k, v in lignes.items()]}, format="json")

    def webhook(self, reference, montant, statut="success", cle=CLE):
        corps = json.dumps({"event": "charge.success" if statut == "success" else "charge.failed",
                            "data": {"reference": reference, "status": statut, "amount": montant, "currency": "XOF"}})
        signature = hmac.new(cle.encode(), corps.encode(), hashlib.sha512).hexdigest()
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = APIClient().post("/api/paystack/webhook/", corps, content_type="application/json",
                                 HTTP_X_PAYSTACK_SIGNATURE=signature)
        return r, push

    def test_gratuit_confirme_portefeuille_pdf(self):
        r = self.commander(self.acheteur, {self.gratuit.pk: 2})
        self.assertEqual((r.status_code, r.json()["statut"]), (201, "confirmee"))
        wallet = self.jwt(self.acheteur).get(reverse("billetterie:mes-billets")).json()
        billets = wallet["a_venir"][0]["billets"]
        self.assertEqual(len(billets), 2)
        self.assertEqual(services.code_du_qr(billets[0]["qr"]), billets[0]["code"])
        pdf = self.jwt(self.acheteur).get(reverse("billetterie:pdf", args=[r.json()["reference"]]))
        self.assertEqual((pdf.status_code, pdf["Content-Type"], pdf.content[:5]), (200, "application/pdf", b"%PDF-"))
        self.assertEqual(self.jwt(self.membre()).get(reverse("billetterie:pdf", args=[r.json()["reference"]]))
                         .status_code, 404)
        info = APIClient().get(reverse("billetterie:evenement", args=[self.e.code])).json()
        self.assertEqual({c["nom"]: c["restantes"] for c in info["categories"]}, {"Entrée libre": 48, "VIP": 2})

    def test_paiement_webhook_idempotent_et_controle_du_montant(self):
        r = self.commander(self.acheteur, {self.vip.pk: 2})
        c = r.json()
        self.assertEqual((c["statut"], c["montant"], c["authorization_url"]), ("en_attente", 10000, URL_PAYSTACK))
        self.assertEqual(self.commander(self.membre(), {self.vip.pk: 1}).status_code, 409)  # places réservées
        self.assertEqual(self.webhook(c["reference"], 1000000, cle="sk_faux")[0].status_code, 401)
        self.webhook(c["reference"], 500000)  # montant incohérent : ignoré
        self.assertEqual(Commande.objects.get().statut, "en_attente")
        _, push = self.webhook(c["reference"], 1000000)
        self.assertEqual(Commande.objects.get().statut, "payee")
        self.assertEqual(push.call_count, 1)
        _, push = self.webhook(c["reference"], 1000000)  # rejeu : aucun effet
        self.assertEqual(push.call_count, 0)
        self.assertEqual(Billet.objects.filter(statut="valide").count(), 2)

    def test_verification_serveur_au_retour(self):
        ref = self.commander(self.acheteur, {self.vip.pk: 1}).json()["reference"]
        with mock.patch("billetterie.services.ps_verify",
                        return_value=reponse(status=True, data={"status": "success", "amount": 500000, "currency": "XOF"})), \
                mock.patch(PUSH, return_value=(1, 0)), self.captureOnCommitCallbacks(execute=True):
            r = self.jwt(self.acheteur).get(reverse("billetterie:commande", args=[ref]))
        self.assertEqual(r.json()["statut"], "payee")
        self.assertTrue(r.json()["billets"][0]["qr"])

    def test_echec_initialisation_et_paiement_echoue_liberent_les_places(self):
        with mock.patch("billetterie.api.ps_initialize", side_effect=OSError("réseau")):
            r = self.jwt(self.acheteur).post(reverse("billetterie:commander", args=[self.e.code]),
                                             {"lignes": [{"categorie": self.vip.pk, "quantite": 2}]}, format="json")
        self.assertEqual(r.status_code, 502)
        self.assertEqual(services.places_prises(self.vip.pk), 0)
        ref = self.commander(self.acheteur, {self.vip.pk: 2}).json()["reference"]
        self.webhook(ref, 1000000, statut="failed")
        self.assertEqual((Commande.objects.get(reference=ref).statut, services.places_prises(self.vip.pk)), ("echouee", 0))

    def test_expiration_puis_paiement_tardif(self):
        ref = self.commander(self.acheteur, {self.vip.pk: 2}).json()["reference"]
        Commande.objects.filter(reference=ref).update(expire_le=timezone.now() - timedelta(minutes=1))
        self.assertEqual(services.expirer_reservations(), 1)
        self.assertEqual(services.places_prises(self.vip.pk), 0)
        self.webhook(ref, 1000000)  # places encore libres : réattribuées
        self.assertEqual((Commande.objects.get(reference=ref).statut, services.places_prises(self.vip.pk)), ("payee", 2))
        # Deuxième cas : places reprises entre-temps → à rembourser, jamais de dépassement de quota
        cat = CategorieBillet.objects.create(evenement=self.e, nom="Balcon", prix=2000, quota=1)
        ref2 = self.commander(self.acheteur, {cat.pk: 1}).json()["reference"]
        Commande.objects.filter(reference=ref2).update(expire_le=timezone.now() - timedelta(minutes=1))
        services.expirer_reservations()
        self.assertEqual(self.commander(self.membre(), {cat.pk: 1}).status_code, 201)
        self.webhook(ref2, 200000)
        self.assertEqual(Commande.objects.get(reference=ref2).statut, "a_rembourser")
        self.assertEqual(services.places_prises(cat.pk), 1)

    def test_remboursement_reserve_aux_finances(self):
        ref = self.commander(self.acheteur, {self.vip.pk: 1}).json()["reference"]
        self.webhook(ref, 500000)
        c = Commande.objects.get(reference=ref)
        url = reverse("console:billetterie-rembourser", args=[c.pk])
        self.assertEqual(self.session(self.membre(role="admin_local")).post(url).status_code, 403)
        tresorier = self.membre(role="tresorier")
        with mock.patch("billetterie.services.ps_refund", return_value=reponse(status=True, data={})) as refund, \
                mock.patch(PUSH, return_value=(1, 0)), self.captureOnCommitCallbacks(execute=True):
            r = self.session(tresorier).post(url)
        self.assertEqual((r.status_code, r.json()["statut"]), (200, "remboursee"))
        refund.assert_called_once_with(ref)
        self.assertEqual(services.places_prises(self.vip.pk), 0)
        self.assertEqual(self.session(tresorier).post(url).status_code, 400)  # pas de double remboursement

    def test_rapprochement(self):
        ref = self.commander(self.acheteur, {self.vip.pk: 1}).json()["reference"]
        Commande.objects.filter(reference=ref).update(created_at=timezone.now() - timedelta(minutes=30))
        with mock.patch("billetterie.services.ps_verify",
                        return_value=reponse(status=True, data={"status": "success", "amount": 500000, "currency": "XOF"})):
            bilan = services.rapprocher()
        self.assertEqual((bilan["verifiees"], bilan["payees"]), (1, 1))

    def test_controle_qr_signe_anti_double_scan(self):
        c = self.commander(self.acheteur, {self.gratuit.pk: 1}).json()
        qr = c["billets"][0]["qr"]
        secretaire = self.membre(role="secretaire")
        url = reverse("console:billetterie-controle", args=[self.e.pk])
        s = self.session(secretaire)
        self.assertEqual(s.post(url, {"qr": qr}, format="json").json()["resultat"], "valide")
        second = s.post(url, {"qr": qr}, format="json").json()
        self.assertEqual((second["resultat"], second["ok"]), ("deja_utilise", False))
        self.assertEqual(s.post(url, {"qr": c["billets"][0]["code"] + ":faux"}, format="json").json()["resultat"],
                         "invalide")
        autre = evenement(self.cocody, titre="Autre")
        self.assertEqual(s.post(reverse("console:billetterie-controle", args=[autre.pk]), {"qr": qr}, format="json")
                         .json()["resultat"], "autre_evenement")
        reserve = self.commander(self.membre(), {self.vip.pk: 1}).json()["billets"][0]
        self.assertEqual(s.post(url, {"qr": reserve["code"], "manuel": True}, format="json").json()["resultat"],
                         "non_paye")
        self.assertEqual(s.post(url, {"qr": qr}, format="json").status_code, 200)
        self.assertEqual(self.session(self.membre(eglise="yop", role="secretaire")).post(url, {"qr": qr}, format="json")
                         .status_code, 404)
        stats = s.get(url).json()
        self.assertEqual((stats["entres"], stats["attendus"]), (1, 1))
        self.assertTrue(ParticipationEvenement.objects.filter(evenement=self.e, qr_code_scanned=True).exists())

    def test_regles_de_vente(self):
        self.assertEqual(self.commander(self.acheteur, {self.vip.pk: 3}).status_code, 400)  # max par commande
        self.vip.vente_fin = timezone.now() - timedelta(hours=1)
        self.vip.save()
        self.assertEqual(self.commander(self.acheteur, {self.vip.pk: 1}).status_code, 400)
        FeatureFlag.objects.filter(code="billetterie").update(enabled=False)
        self.assertEqual(self.commander(self.acheteur, {self.gratuit.pk: 1}).status_code, 404)

    def test_console_categories_et_export(self):
        secretaire = self.membre(role="secretaire")
        s = self.session(secretaire)
        r = s.post(reverse("console:billetterie-evenement", args=[self.e.pk]),
                   {"nom": "Étudiant", "prix": 1000, "quota": 30}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.commander(self.acheteur, {self.gratuit.pk: 1})
        detail = s.get(reverse("console:billetterie-evenement", args=[self.e.pk])).json()
        self.assertEqual(detail["totaux"]["vendus"], 1)
        r = s.patch(reverse("console:billetterie-categorie", args=[self.gratuit.pk]), {"quota": 0}, format="json")
        self.assertEqual(r.status_code, 400)
        csv = s.get(reverse("console:billetterie-commandes", args=[self.e.pk]), {"export": "csv"})
        self.assertEqual(csv.status_code, 200)
        self.assertIn("Entrée libre", csv.content.decode())


@override_settings(PAYSTACK_SECRET_KEY=CLE, MEDIA_ROOT=MEDIA)
class ConcurrenceTests(TransactionTestCase):
    """Accès réellement simultanés (une connexion PostgreSQL par fil d'exécution)."""

    def setUp(self):
        FeatureFlag.objects.update_or_create(code="billetterie", defaults={"label": "Billetterie", "enabled": True})
        self.e = evenement(make_eglise("ABMCI Plateau"))
        push = mock.patch(PUSH, return_value=(1, 0))
        push.start()
        self.addCleanup(push.stop)

    def en_parallele(self, n, fonction):
        depart, resultats = threading.Barrier(n), []

        def tache(i):
            try:
                depart.wait()
                resultats.append(fonction(i))
            finally:
                connection.close()
        fils = [threading.Thread(target=tache, args=(i,)) for i in range(n)]
        for f in fils:
            f.start()
        for f in fils:
            f.join()
        return resultats

    def test_quota_jamais_depasse(self):
        cat = CategorieBillet.objects.create(evenement=self.e, nom="Places", prix=0, quota=5)
        acheteurs = [make_user(f"conc-{i}") for i in range(12)]

        def reserver(i):
            try:
                services.reserver(acheteurs[i], self.e, {cat.pk: 1})
                return "ok"
            except services.Refus:
                return "complet"
        resultats = self.en_parallele(12, reserver)
        self.assertEqual((resultats.count("ok"), resultats.count("complet")), (5, 7))
        self.assertEqual(Billet.objects.filter(categorie=cat).count(), 5)

    def test_un_seul_passage_par_billet(self):
        cat = CategorieBillet.objects.create(evenement=self.e, nom="Places", prix=0, quota=5)
        commande = services.reserver(make_user("conc-titulaire"), self.e, {cat.pk: 1})
        qr = services.qr_billet(commande.billets.get())
        controleurs = [make_user(f"ctrl-{i}") for i in range(8)]
        resultats = self.en_parallele(8, lambda i: services.controler(qr, self.e, controleurs[i])["resultat"])
        self.assertEqual((resultats.count("valide"), resultats.count("deja_utilise")), (1, 7))

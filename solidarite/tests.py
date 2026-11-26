"""Lot 07 : solidarité (instruction confidentielle), financement participatif (collecte, dons Paystack),
bénévolat (places, mobilisation, rappels)."""
import shutil
import tempfile
from datetime import date, timedelta
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from benevolat.models import Engagement, Mission, ProfilBenevole
from benevolat.tasks import envoyer_rappels
from fidele.models import Donation, DonationCategory
from financement.models import Campagne
from rbac.models import AccessRole, FeatureFlag, RoleAssignment

from .models import DemandeAide

MEDIA = tempfile.mkdtemp(prefix="abmci-lot07-")
PUSH = "abmci.services.notifications.push_inapp_notification"


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


@override_settings(MEDIA_ROOT=MEDIA, PAYSTACK_SECRET_KEY="sk_test_lot07", PAYSTACK_ALLOWED_CURRENCIES={"XOF"})
class Base(TestCase):
    def setUp(self):
        FeatureFlag.objects.filter(code__in=["solidarite", "financement", "benevolat", "portail"]).update(enabled=True)
        self.cocody, self.yop = make_eglise("ABMCI Cocody"), make_eglise("ABMCI Yopougon")
        self.n = 0
        self.awa = self.membre()

    def membre(self, eglise="cocody", role=None, national=False):
        self.n += 1
        u = make_user(f"l7-{self.n}")
        u.first_name, u.last_name = f"Prenom{self.n}", "Koné"
        u.save()
        f = fidele_of(u)
        f.eglise = {"cocody": self.cocody, "yop": self.yop}[eglise]
        f.save()
        if role:
            RoleAssignment.objects.create(user=u, role=AccessRole.objects.get(code=role), eglise=None if national else f.eglise)
        return u.__class__.objects.get(pk=u.pk)

    def jwt(self, u):
        c = APIClient()
        c.force_authenticate(u)
        return c

    def session(self, u):
        c = APIClient()
        c.force_login(u)
        return c


class SolidariteTests(Base):
    def deposer(self, u=None):
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = self.jwt(u or self.awa).post(reverse("solidarite:demandes"), {
                "type": "scolaire", "situation": "Trois enfants sans fournitures, perte d'emploi", "personnes_foyer": 5,
                "montant_demande": 60000, "urgence": True}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json(), push

    def test_depot_previent_les_responsables_sans_detail(self):
        resp = self.membre(role="admin_local")
        d, push = self.deposer()
        self.assertTrue(d["numero"].startswith("SOL-"))
        self.assertIn(resp.pk, push.call_args.args[0])
        self.assertNotIn("enfants", str(push.call_args))

    def test_workflow_instruction_decision_remise(self):
        resp = self.membre(role="admin_local")
        d, _ = self.deposer()
        url = reverse("console:demande-aide", args=[d["id"]])
        c = self.session(resp)
        self.assertEqual(c.post(url, {"action": "prendre"}, format="json").json()["statut"], "instruction")
        c.post(url, {"action": "avis", "texte": "Visite faite, situation confirmée"}, format="json")
        c.post(url, {"action": "valider", "aide_accordee": "Kits scolaires x3", "montant": 45000,
                     "texte": "Retrait le samedi au secrétariat"}, format="json")
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            fiche = c.post(url, {"action": "attribuer", "montant": 45000}, format="json").json()
        self.assertEqual((fiche["statut"], fiche["total_remis"]), ("attribuee", 45000))
        self.assertEqual(push.call_args.args[0], {self.awa.pk})
        # Côté bénéficiaire : statut, aide, message, remise ; jamais l'avis interne
        vu = self.jwt(self.awa).get(reverse("solidarite:demandes")).json()["demandes"][0]
        self.assertEqual((vu["aide_accordee"], vu["message"], vu["remises"][0]["nature"]),
                         ("Kits scolaires x3", "Retrait le samedi au secrétariat", "Kits scolaires x3"))
        self.assertNotIn("Visite faite", str(vu))

    def test_confidentialite_et_portee(self):
        d, _ = self.deposer()
        autre_assemblee = self.membre(eglise="yop", role="admin_local")
        self.assertEqual(self.session(autre_assemblee).get(reverse("console:demande-aide", args=[d["id"]])).status_code, 404)
        for role in ("secretaire", "pasteur", "tresorier"):
            u = self.membre(role=role)
            self.assertEqual(self.session(u).get(reverse("console:demandes-aide")).status_code, 403, role)
        self.assertEqual(self.jwt(self.membre()).get(reverse("solidarite:demandes")).json()["demandes"], [])

    def test_statistiques_et_export_anonymes(self):
        national = self.membre(role="admin_national", national=True)
        self.deposer()
        stats = self.session(national).get(reverse("console:solidarite-stats")).json()
        self.assertEqual(stats["par_statut"], {"deposee": 1})
        csv = self.session(national).get(reverse("console:demandes-aide"), {"export": "csv"}).content.decode()
        self.assertIn("SOL-", csv)
        self.assertNotIn("Koné", csv)


class FinancementTests(Base):
    def campagne(self, **champs):
        return Campagne.objects.create(**{"titre": "Construction du temple de Bouaké", "objectif": 1_000_000,
                                          "debut": date.today() - timedelta(days=1), "publiee": True, **champs})

    def paystack(self, url="https://checkout.paystack.com/x"):
        r = mock.Mock(status_code=200)
        r.json.return_value = {"status": True, "data": {"authorization_url": url}}
        return mock.patch("portail.dons.ps_initialize", return_value=r)

    def test_collecte_ne_compte_que_les_paiements_confirmes(self):
        c = self.campagne()
        cat = DonationCategory.objects.get(code="financement-participatif")
        for i, (montant, statut) in enumerate([(200000, "success"), (50000, "pending"), (100000, "success")]):
            Donation.objects.create(category=cat, amount=montant, reference=f"R{i}", status=statut, campagne=c,
                                    user=self.awa)
        d = self.client.get(reverse("financement:campagne", args=[c.slug])).json()
        self.assertEqual((d["collecte"], d["dons"], d["pourcentage"]), (300000, 2, 30))
        self.assertNotIn("Koné", str(d))  # aucun nom de donateur public

    def test_don_depuis_l_application_et_le_portail(self):
        c = self.campagne()
        with self.paystack() as init:
            r = self.jwt(self.awa).post(reverse("financement:don", args=[c.slug]), {"montant": 5000}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(init.call_args.args[3], "http://testserver/donations/thanks/")
        self.assertEqual(Donation.objects.get(reference=r.json()["reference"]).campagne, c)
        with self.paystack() as init:
            r = self.session(self.awa).post(reverse("financement:don", args=[c.slug]), {"montant": 5000, "anonyme": True},
                                            format="json")
        self.assertEqual(init.call_args.args[3], f"http://testserver/portail/campagnes/{c.slug}")
        self.assertIsNone(Donation.objects.get(reference=r.json()["reference"]).user_id)

    def test_campagne_terminee_et_categorie_reservee(self):
        c = self.campagne(cloturee=True)
        self.assertEqual(self.jwt(self.awa).post(reverse("financement:don", args=[c.slug]), {"montant": 5000},
                                                 format="json").status_code, 400)
        codes = [x["nom"] for x in self.session(self.awa).get(reverse("portail:dons")).json()["categories"]]
        self.assertNotIn("Financement participatif", codes)
        self.assertNotIn("Financement participatif", str(self.jwt(self.awa).get("/api/donations/categories/").json()))

    def test_console_tresorier_et_rapport(self):
        tresorier = self.membre(role="tresorier")
        r = self.session(tresorier).post(reverse("console:campagnes"), {
            "titre": "Puits du village", "objectif": 500000, "debut": date.today().isoformat(), "eglise": self.cocody.pk,
            "publiee": True}, format="multipart")
        self.assertEqual(r.status_code, 201, r.content)
        cid = r.json()["id"]
        pdf = SimpleUploadedFile("facture.pdf", b"%PDF-1.4", content_type="application/pdf")
        r = self.session(tresorier).post(reverse("console:justificatifs", args=[cid]), {
            "titre": "Achat de la pompe", "montant_utilise": 150000, "fichier": pdf}, format="multipart")
        self.assertEqual(r.status_code, 201, r.content)
        slug = Campagne.objects.get(pk=cid).slug
        self.assertEqual(self.client.get(reverse("financement:campagne", args=[slug])).json()["utilise"], 150000)
        self.assertEqual(self.session(self.membre(role="admin_local")).post(reverse("console:campagnes"), {
            "titre": "X", "objectif": 1, "debut": date.today().isoformat(), "eglise": self.cocody.pk}).status_code, 403)
        self.assertEqual(self.session(tresorier).get(reverse("console:dons-campagne", args=[cid]))["Content-Type"],
                         "text/csv; charset=utf-8")

    def test_page_publique_referencee(self):
        c = self.campagne(resume="Un toit pour l'assemblée")
        self.assertContains(self.client.get(f"/portail/campagnes/{c.slug}"), "Un toit pour l&#x27;assemblée")


class BenevolatTests(Base):
    def mission(self, places=1, **champs):
        debut = timezone.now() + timedelta(days=2)
        return Mission.objects.create(**{"titre": "Accueil du culte", "eglise": self.cocody, "debut": debut,
                                         "fin": debut + timedelta(hours=3), "places": places, "publiee": True, **champs})

    def test_engagement_dans_la_limite_des_places(self):
        m = self.mission(places=1)
        r = self.jwt(self.awa).post(reverse("benevolat:engagement", args=[m.pk]), {"message": "Disponible"}, format="json")
        self.assertEqual((r.status_code, r.json()["mon_statut"]), (201, "inscrit"))
        self.assertEqual(self.jwt(self.membre()).post(reverse("benevolat:engagement", args=[m.pk])).status_code, 409)
        self.jwt(self.awa).delete(reverse("benevolat:engagement", args=[m.pk]))
        self.assertEqual(Engagement.objects.get().statut, "annule")
        self.assertEqual(self.jwt(self.membre(eglise="yop")).get(reverse("benevolat:missions")).json(), [])

    def test_mobilisation_ciblee_une_fois_par_jour(self):
        m = self.mission(places=5, competences="son")
        dispo = self.membre()
        ProfilBenevole.objects.create(user=dispo, competences="Technicien son", disponibilites=["sam"])
        ProfilBenevole.objects.create(user=self.membre(), competences="Cuisine")
        ProfilBenevole.objects.create(user=self.membre(eglise="yop"), competences="son")
        resp = self.membre(role="admin_local")
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = self.session(resp).post(reverse("console:mobiliser", args=[m.pk]), {"competence": "son"}, format="json")
        self.assertEqual(r.json(), {"sollicites": 1})
        self.assertEqual(push.call_args.args[0], {dispo.pk})
        self.assertEqual(self.session(resp).post(reverse("console:mobiliser", args=[m.pk])).status_code, 429)

    def test_presence_et_rappel(self):
        m = self.mission(places=3, debut=timezone.now() + timedelta(hours=20))
        e = Engagement.objects.create(mission=m, user=self.awa)
        resp = self.membre(role="admin_local")
        self.session(resp).patch(reverse("console:engagement", args=[m.pk, e.pk]), {"statut": "confirme"}, format="json")
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(envoyer_rappels(), 1)
            self.assertEqual(envoyer_rappels(), 0)
        self.assertEqual(push.call_args.args[0], {self.awa.pk})
        self.assertEqual(self.jwt(self.awa).get(reverse("benevolat:engagements")).json()["engagements"][0]["mon_statut"],
                         "confirme")

    def test_profil_et_portail(self):
        r = self.session(self.awa).put(reverse("portail:profil-benevole"), {
            "competences": "Infirmière", "disponibilites": ["sam", "dim"], "creneaux": "Matin",
            "accepte_sollicitations": True}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.jwt(self.awa).get(reverse("benevolat:profil")).json()["disponibilites"], ["sam", "dim"])
        FeatureFlag.objects.filter(code="benevolat").update(enabled=False)
        self.assertEqual(self.jwt(self.awa).get(reverse("benevolat:missions")).status_code, 403)

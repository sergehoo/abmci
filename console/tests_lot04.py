"""Lot 04 : Alliance ID (carte signée, révocation, rattachement) et réseau social (visibilité, blocage,
signalements, modération cloisonnée)."""
import io
import shutil
import tempfile
from importlib import import_module
from unittest import mock

from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from alliance_id.models import AllianceId, DemandeRattachement
from communaute.models import Adhesion, Groupe, Publication, Signalement
from fidele.models import TransferHistory
from rbac.models import AccessRole, FeatureFlag, RoleAssignment

MEDIA = tempfile.mkdtemp(prefix="abmci-test-media-")


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


def png(nom="photo.png"):
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buf, "PNG")
    return SimpleUploadedFile(nom, buf.getvalue(), content_type="image/png")


class Base(TestCase):
    def setUp(self):
        self.a, self.b = make_eglise("Cocody"), make_eglise("Yopougon")
        self.n = 0

    def membre(self, eglise=None, prenom=None):
        self.n += 1
        u = make_user(f"u{self.n}")
        u.first_name, u.last_name = prenom or f"Membre{self.n}", "Test"
        u.save()
        f = fidele_of(u)
        f.eglise = eglise
        f.save()
        return u.__class__.objects.get(pk=u.pk)  # recharge (fiche à jour)

    def client_pour(self, user, session=False):
        c = APIClient()
        if session:
            c.force_login(user)
        else:
            c.force_authenticate(user)
        return c

    def role(self, user, code, eglise=None):
        RoleAssignment.objects.create(user=user, role=AccessRole.objects.get(code=code), eglise=eglise)


class AllianceIdTests(Base):
    def test_carte_signee_verification_et_revocation(self):
        awa = self.membre(self.a, "Awa")
        carte = AllianceId.objects.get(user=awa)  # créée avec le compte
        self.assertEqual(carte.numero, f"ALC-{awa.pk:09d}")
        r = self.client_pour(awa).get(reverse("console:ma-carte")).json()
        self.assertTrue(r["qr"].startswith("ALC1:"))
        self.assertNotIn("Awa", r["qr"])  # aucune donnée personnelle dans le QR
        self.assertEqual(r["eglise"]["name"], "Cocody")

        accueil = make_user("accueil")
        self.role(accueil, "secretaire", self.b)  # autre assemblée : la vérification reste possible
        c = self.client_pour(accueil, session=True)
        url = reverse("console:verifier-carte")
        ok = c.post(url, {"qr": r["qr"]}, format="json").json()
        self.assertEqual((ok["valide"], ok["nom"]), (True, "Awa Test"))
        self.assertFalse(c.post(url, {"qr": r["qr"][:-3] + "abc"}, format="json").json()["valide"])  # falsifié
        self.assertFalse(c.post(url, {"qr": "https://exemple.com"}, format="json").json()["valide"])

        admin = make_user("admin_a")
        self.role(admin, "admin_local", self.a)
        ca = self.client_pour(admin, session=True)
        fidele_id = awa.fidele.pk
        self.assertEqual(ca.post(reverse("console:carte-fidele", args=[fidele_id]), {"action": "reemettre"},
                                 format="json").json()["version"], 2)
        revoquee = c.post(url, {"qr": r["qr"]}, format="json").json()
        self.assertFalse(revoquee["valide"])
        self.assertIn("révoquée", revoquee["motif"])
        ca.post(reverse("console:carte-fidele", args=[fidele_id]), {"action": "suspendre"}, format="json")
        nouvelle = self.client_pour(awa).get(reverse("console:ma-carte")).json()["qr"]
        self.assertIn("suspendue", c.post(url, {"qr": nouvelle}, format="json").json()["motif"])
        # Un fidèle sans accès console ne vérifie pas de cartes ; le secrétaire de Yopougon ne gère pas la carte
        self.assertEqual(self.client_pour(awa, session=True).post(url, {"qr": nouvelle}, format="json").status_code, 403)
        self.assertEqual(c.post(reverse("console:carte-fidele", args=[fidele_id]), {"action": "reactiver"},
                                format="json").status_code, 404)

    def test_attribution_aux_comptes_existants(self):
        u = self.membre()
        AllianceId.objects.filter(user=u).delete()
        import_module("alliance_id.migrations.0002_attribuer_alliance_id_existants").attribuer(apps, None)
        self.assertTrue(AllianceId.objects.filter(user=u, numero=f"ALC-{u.pk:09d}").exists())

    @mock.patch("alliance_id.api._notifier")
    def test_rattachement_demande_et_decisions(self, notifier):
        sans = self.membre(None, "Nouveau")
        mobile = self.client_pour(sans)
        url = reverse("console:mes-rattachements")
        self.assertEqual(mobile.post(url, {"eglise": self.a.pk, "message": "J'habite Cocody"}, format="json")
                         .status_code, 201)
        self.assertEqual(mobile.post(url, {"eglise": self.b.pk}, format="json").status_code, 400)  # une seule en attente

        admin_b = make_user("admin_b")
        self.role(admin_b, "admin_local", self.b)
        self.assertEqual(self.client_pour(admin_b, session=True).get(reverse("console:rattachements")).json()["count"], 0)
        admin_a = make_user("admin_a2")
        self.role(admin_a, "admin_local", self.a)
        ca = self.client_pour(admin_a, session=True)
        d = DemandeRattachement.objects.get(user=sans)
        self.assertEqual(ca.get(reverse("console:rattachements")).json()["results"][0]["decidable"], True)
        self.assertEqual(ca.post(reverse("console:rattachement-refuser", args=[d.pk]), {}, format="json").status_code, 400)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(ca.post(reverse("console:rattachement-accepter", args=[d.pk])).status_code, 200)
        sans.fidele.refresh_from_db()
        self.assertEqual(sans.fidele.eglise, self.a)
        notifier.assert_called_once()

        # Déjà rattaché ailleurs : l'acceptation passe par un transfert historisé
        with mock.patch("fidele.transferts.send_mail"):
            d2 = DemandeRattachement.objects.create(user=sans, eglise=self.b)
            self.client_pour(admin_b, session=True).post(reverse("console:rattachement-accepter", args=[d2.pk]))
        self.assertTrue(TransferHistory.objects.filter(fidele=sans.fidele, nouvelle_eglise=self.b).exists())
        frais = self.client_pour(sans.__class__.objects.get(pk=sans.pk))  # comme une nouvelle requête
        self.assertEqual(frais.post(url, {"eglise": self.b.pk}, format="json").status_code, 400)  # déjà membre


@override_settings(MEDIA_ROOT=MEDIA)
class ReseauSocialTests(Base):
    def setUp(self):
        super().setUp()
        flag = FeatureFlag.objects.get(code="reseau_social")
        flag.enabled = True
        flag.save()
        self.awa, self.jean, self.paul = self.membre(self.a, "Awa"), self.membre(self.a, "Jean"), self.membre(self.b, "Paul")
        self.ca, self.cj, self.cp = (self.client_pour(u) for u in (self.awa, self.jean, self.paul))
        self.fil = reverse("console:fil")

    def titres(self, client, **params):
        return [p["texte"] for p in client.get(self.fil, params).json()["results"]]

    def test_flag_desactive(self):
        FeatureFlag.objects.filter(code="reseau_social").update(enabled=False)
        self.assertEqual(self.ca.get(self.fil).status_code, 403)

    def test_publication_validation_et_images(self):
        self.assertEqual(self.ca.post(self.fil, {"texte": "  "}, format="multipart").status_code, 400)
        r = self.ca.post(self.fil, {"texte": "Bonjour la famille", "images": [png(), png("b.png")]}, format="multipart")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(len(r.json()["images"]), 2)
        trop = self.ca.post(self.fil, {"texte": "x", "images": [png(f"{i}.png") for i in range(5)]}, format="multipart")
        self.assertEqual(trop.status_code, 400)
        faux = SimpleUploadedFile("virus.png", b"pas une image", content_type="image/png")
        self.assertEqual(self.ca.post(self.fil, {"texte": "x", "images": [faux]}, format="multipart").status_code, 400)

    def test_visibilite_assemblee_groupes_masquage_blocage(self):
        self.ca.post(self.fil, {"texte": "Pour tous"}, format="json")
        self.ca.post(self.fil, {"texte": "Pour Cocody", "visibilite": "assemblee"}, format="json")
        self.assertEqual(self.titres(self.cp), ["Pour tous"])  # Paul est à Yopougon
        self.assertEqual(self.titres(self.cj), ["Pour Cocody", "Pour tous"])

        prive = Groupe.objects.create(nom="Chorale", visibilite="prive", eglise=self.a)
        self.assertEqual(self.ca.post(self.fil, {"texte": "Répétition", "groupe": prive.pk}, format="json").status_code, 403)
        self.assertEqual(self.ca.post(reverse("console:adhesion", args=[prive.pk, "rejoindre"])).json()["mon_statut"],
                         "en_attente")
        Adhesion.objects.filter(groupe=prive, user=self.awa).update(statut="actif")
        self.ca.post(self.fil, {"texte": "Répétition", "groupe": prive.pk}, format="json")
        self.assertNotIn("Répétition", self.titres(self.cj))  # non membre d'un groupe privé
        self.assertIn("Répétition", self.titres(self.ca, groupe=prive.pk))

        p = Publication.objects.get(texte="Pour tous")
        Publication.objects.filter(pk=p.pk).update(masque=True)
        self.assertNotIn("Pour tous", self.titres(self.cj))
        self.assertIn("Pour tous", self.titres(self.ca))  # l'auteur voit encore son contenu

        self.cj.post(reverse("console:blocages"), {"utilisateur": self.awa.pk}, format="json")
        self.assertEqual(self.titres(self.cj), [])
        self.assertFalse(any(t for t in self.titres(self.ca) if "Jean" in t))
        self.assertEqual(self.cj.delete(reverse("console:blocage", args=[self.awa.pk])).status_code, 204)
        self.assertIn("Pour Cocody", self.titres(self.cj))

    def test_reactions_commentaires_et_suppression(self):
        p = self.ca.post(self.fil, {"texte": "Témoignage"}, format="json").json()
        self.cj.post(reverse("console:reaction", args=[p["id"]]), {"type": "amen"}, format="json")
        self.cp.post(reverse("console:reaction", args=[p["id"]]), {"type": "coeur"}, format="json")
        vue = self.cj.get(self.fil).json()["results"][0]
        self.assertEqual((vue["reactions"], vue["ma_reaction"]), ({"amen": 1, "coeur": 1}, "amen"))
        c = self.cj.post(reverse("console:commentaires", args=[p["id"]]), {"texte": "Gloire à Dieu"}, format="json").json()
        self.assertEqual(self.cp.delete(reverse("console:commentaire-social", args=[c["id"]])).status_code, 403)
        self.assertEqual(self.ca.delete(reverse("console:commentaire-social", args=[c["id"]])).status_code, 204)
        self.assertEqual(self.cj.delete(reverse("console:publication", args=[p["id"]])).status_code, 403)
        self.assertEqual(self.ca.delete(reverse("console:publication", args=[p["id"]])).status_code, 204)

    def test_signalement_et_moderation_cloisonnee(self):
        p = self.ca.post(self.fil, {"texte": "Achetez mes produits"}, format="json").json()
        url = reverse("console:signaler")
        self.assertEqual(self.cj.post(url, {"publication": p["id"], "motif": "spam"}, format="json").status_code, 201)
        self.cj.post(url, {"publication": p["id"], "motif": "spam"}, format="json")  # doublon ignoré
        self.cp.post(url, {"publication": p["id"], "motif": "spam"}, format="json")
        self.assertEqual(Signalement.objects.filter(statut="ouvert").count(), 2)

        mod_b = make_user("mod_b")
        self.role(mod_b, "moderateur", self.b)
        self.assertEqual(self.client_pour(mod_b, session=True).get(reverse("console:mod-signalements")).json()["count"], 0)
        mod_a = make_user("mod_a")
        self.role(mod_a, "moderateur", self.a)
        cm = self.client_pour(mod_a, session=True)
        file = cm.get(reverse("console:mod-signalements")).json()
        self.assertEqual((file["count"], file["results"][0]["cible"]["type"]), (2, "publication"))
        s = file["results"][0]["id"]
        self.assertEqual(cm.post(reverse("console:mod-decision", args=[s]), {"decision": "masquer"}, format="json")
                         .status_code, 400)  # motif requis
        self.assertEqual(cm.post(reverse("console:mod-decision", args=[s]), {"decision": "masquer", "motif": "Publicité"},
                                 format="json").status_code, 200)
        self.assertEqual(Signalement.objects.filter(statut="ouvert").count(), 0)  # tous clos sur la même cible
        self.assertNotIn("Achetez mes produits", self.titres(self.cj))
        self.assertTrue(cm.get(reverse("console:mod-publications"), {"masque": 1}).json()["results"][0]["masque"])

    def test_groupes_console(self):
        mod = make_user("resp")
        self.role(mod, "admin_local", self.a)
        c = self.client_pour(mod, session=True)
        self.assertEqual(c.post(reverse("console:mod-groupes"), {"nom": "Jeunesse", "categorie": "jeunesse"},
                                format="json").status_code, 403)  # groupe national : réservé au national
        r = c.post(reverse("console:mod-groupes"), {"nom": "Jeunesse Cocody", "categorie": "jeunesse",
                                                     "visibilite": "prive", "eglise": self.a.pk}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        g = r.json()["id"]
        self.cj.post(reverse("console:adhesion", args=[g, "rejoindre"]))
        membres = c.get(reverse("console:mod-membres", args=[g])).json()
        self.assertEqual(membres[0]["statut"], "en_attente")
        c.patch(reverse("console:mod-adhesion", args=[membres[0]["id"]]), {"statut": "actif"}, format="json")
        groupes = self.cj.get(reverse("console:groupes")).json()["results"]
        self.assertEqual(next(x for x in groupes if x["id"] == g)["mon_statut"], "actif")

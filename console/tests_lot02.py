"""Lot 02 : Fidèles, Organisation et Paramètres de la console — cloisonnement, droits par action, audit."""
from unittest import mock

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from fidele.models import Fidele, TransferHistory
from rbac.models import AccessRole, FeatureFlag, RoleAssignment


def attribuer(user, code, eglise=None):
    return RoleAssignment.objects.create(user=user, role=AccessRole.objects.get(code=code), eglise=eglise)


def membre(username, eglise, **champs):
    u = make_user(username)
    u.first_name, u.last_name = champs.pop("prenom", username.title()), champs.pop("nom", "Test")
    u.save()
    f = fidele_of(u)
    f.eglise = eglise
    for k, v in champs.items():
        setattr(f, k, v)
    f.save()
    return f


class Base(TestCase):
    def setUp(self):
        self.a, self.b = make_eglise("Cocody"), make_eglise("Yopougon")
        self.awa = membre("awa", self.a, prenom="Awa", nom="Koné", sexe="Femme", membre=1)
        self.jean = membre("jean", self.a, prenom="Jean", nom="Yao", sexe="Homme")
        self.paul = membre("paul", self.b, prenom="Paul", nom="Kouadio")
        self.api = APIClient()

    def connecter(self, code=None, eglise=None, staff=False, username="op"):
        u = make_user(username, staff=staff)
        if code:
            attribuer(u, code, eglise)
        self.api.force_authenticate(None)
        self.api.force_login(u)
        return u


class FidelesListeTests(Base):
    def test_cloisonnement_recherche_filtres_tri(self):
        self.connecter("secretaire", self.a)
        r = self.api.get(reverse("console:fideles"))
        self.assertEqual(r.status_code, 200)
        noms = [x["nom"] for x in r.json()["results"]]
        self.assertEqual(noms, ["Awa Koné", "Jean Yao"])  # tri par nom, rien de Yopougon
        self.assertEqual(self.api.get(reverse("console:fideles"), {"q": "kon"}).json()["count"], 1)
        self.assertEqual(self.api.get(reverse("console:fideles"), {"statut": "membre"}).json()["count"], 1)
        self.assertEqual(self.api.get(reverse("console:fideles"), {"sexe": "Homme"}).json()["results"][0]["nom"],
                         "Jean Yao")
        desc = self.api.get(reverse("console:fideles"), {"ordering": "-nom"}).json()["results"]
        self.assertEqual(desc[0]["nom"], "Jean Yao")
        self.assertEqual(self.api.get(reverse("console:fideles"), {"ordering": "user__password"}).status_code, 200)
        self.assertEqual(self.api.get(reverse("console:fideles"), {"eglise": "x"}).status_code, 400)
        # fiche hors périmètre : 404 (l'existence n'est pas révélée)
        self.assertEqual(self.api.get(reverse("console:fidele", args=[self.paul.pk])).status_code, 404)

    def test_pagination_serveur(self):
        for i in range(30):
            membre(f"m{i}", self.a)
        self.connecter("secretaire", self.a)
        r = self.api.get(reverse("console:fideles"), {"page_size": 10, "page": 2}).json()
        self.assertEqual((r["count"], r["page"], r["pages"], len(r["results"])), (32, 2, 4, 10))

    def test_sans_droit_fideles(self):
        self.connecter("tresorier", self.a)
        self.assertEqual(self.api.get(reverse("console:fideles")).status_code, 403)


class FidelesEcritureTests(Base):
    def test_creation_dans_son_perimetre_uniquement(self):
        self.connecter("secretaire", self.a)
        data = {"first_name": "Grâce", "last_name": "Aka", "email": "grace@example.com", "eglise": self.a.pk,
                "sexe": "Femme", "phone": "+2250707070707", "membre": 1}
        r = self.api.post(reverse("console:fideles"), data, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        f = Fidele.objects.get(user__email="grace@example.com")
        self.assertEqual((f.eglise, f.sexe, f.membre), (self.a, "Femme", 1))
        self.assertFalse(f.user.has_usable_password())
        self.assertEqual(self.api.post(reverse("console:fideles"), data, format="json").status_code, 400)  # e-mail pris
        autre = dict(data, email="x@example.com", eglise=self.b.pk)
        self.assertEqual(self.api.post(reverse("console:fideles"), autre, format="json").status_code, 403)
        sans = dict(data, email="y@example.com")
        sans.pop("eglise")
        self.assertEqual(self.api.post(reverse("console:fideles"), sans, format="json").status_code, 403)

    def test_modification_et_champs_proteges(self):
        u = self.connecter("secretaire", self.a)
        url = reverse("console:fidele", args=[self.jean.pk])
        r = self.api.patch(url, {"profession": "Comptable", "first_name": "Jean-Marc", "conjoint": self.awa.pk},
                           format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.jean.refresh_from_db()
        self.assertEqual((self.jean.profession, self.jean.user.first_name, self.jean.marie_a_id),
                         ("Comptable", "Jean-Marc", self.awa.pk))
        self.assertEqual(self.jean.history.first().history_user, u)  # auteur tracé
        self.assertEqual(self.api.patch(url, {"eglise": self.b.pk}, format="json").status_code, 400)
        self.assertEqual(self.api.patch(url, {"conjoint": self.paul.pk}, format="json").status_code, 400)  # hors périmètre
        self.assertEqual(self.api.patch(url, {"conjoint": self.jean.pk}, format="json").status_code, 400)
        historique = self.api.get(reverse("console:fidele-historique", args=[self.jean.pk])).json()
        changements = {c["champ"]: c for e in historique for c in e["changements"]}
        self.assertEqual(changements["Profession"]["apres"], "Comptable")
        self.assertEqual(changements["Conjoint(e)"]["apres"], "Awa Koné")  # nom, pas l'identifiant

    def test_droits_par_action(self):
        self.connecter("pasteur", self.a)  # fideles.view seulement
        self.assertEqual(self.api.get(reverse("console:fidele", args=[self.jean.pk])).json()["droits"],
                         {"update": False, "delete": False, "transfer": False})
        self.assertEqual(self.api.patch(reverse("console:fidele", args=[self.jean.pk]), {"profession": "x"},
                                        format="json").status_code, 403)
        self.assertEqual(self.api.delete(reverse("console:fidele", args=[self.jean.pk])).status_code, 403)

    def test_corbeille_et_restauration(self):
        self.connecter("admin_local", self.a)
        self.assertEqual(self.api.delete(reverse("console:fidele", args=[self.jean.pk])).status_code, 204)
        self.assertTrue(Fidele.objects.filter(pk=self.jean.pk, is_deleted=1).exists())  # rien d'effacé
        self.assertEqual(self.api.get(reverse("console:fideles")).json()["count"], 1)
        self.assertEqual(self.api.get(reverse("console:fideles"), {"corbeille": 1}).json()["count"], 1)
        self.assertEqual(self.api.post(reverse("console:fidele-restaurer", args=[self.jean.pk])).status_code, 200)
        self.assertEqual(self.api.get(reverse("console:fideles")).json()["count"], 2)
        # un secrétaire (sans suppression) ne voit ni la corbeille ni une fiche supprimée
        self.jean.is_deleted = 1
        self.jean.save()
        self.connecter("secretaire", self.a, username="sec")
        self.assertEqual(self.api.get(reverse("console:fideles"), {"corbeille": 1}).status_code, 403)
        self.assertEqual(self.api.get(reverse("console:fidele", args=[self.jean.pk])).status_code, 404)

    @mock.patch("fidele.transferts.send_mail", side_effect=ValueError("expéditeur non configuré"))
    def test_echec_de_notification_sans_effet_sur_le_transfert(self, _mail):
        self.connecter("secretaire", self.a)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.api.post(reverse("console:fidele-transfert", args=[self.awa.pk]),
                              {"eglise": self.b.pk, "motif": "Mutation"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.awa.refresh_from_db()
        self.assertEqual(self.awa.eglise, self.b)

    @mock.patch("fidele.transferts.send_mail")
    def test_transfert_historise(self, _mail):
        u = self.connecter("secretaire", self.a)
        url = reverse("console:fidele-transfert", args=[self.jean.pk])
        self.assertEqual(self.api.post(url, {"eglise": self.a.pk, "motif": "Rien"}, format="json").status_code, 400)
        self.assertEqual(self.api.post(url, {"eglise": self.b.pk, "motif": ""}, format="json").status_code, 400)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.api.post(url, {"eglise": self.b.pk, "motif": "Déménagement à Yopougon"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(r.json()["visible"])  # sorti du périmètre de l'auteur
        t = TransferHistory.objects.get(fidele=self.jean)
        self.assertEqual((t.ancienne_eglise, t.nouvelle_eglise, t.effectue_par), (self.a, self.b, u))
        self.assertTrue(_mail.called)
        self.assertEqual(self.api.get(reverse("console:fidele", args=[self.jean.pk])).status_code, 404)


class ExportTests(Base):
    def test_export_csv_limite_et_neutralise(self):
        self.awa.profession = "x"
        self.awa.user.first_name = "=HYPERLINK(1)"
        self.awa.user.save()
        self.connecter("secretaire", self.a)
        r = self.api.get(reverse("console:fideles-export"))
        self.assertEqual(r.status_code, 200)
        contenu = r.content.decode("utf-8-sig")
        self.assertIn("Jean Yao", contenu)
        self.assertNotIn("Kouadio", contenu)  # autre assemblée
        self.assertIn("'=HYPERLINK", contenu)  # formule neutralisée
        self.connecter("pasteur", self.a, username="past")
        self.assertEqual(self.api.get(reverse("console:fideles-export")).status_code, 403)


class AssembleesTests(Base):
    def test_lecture_modification_creation(self):
        self.connecter("admin_local", self.a)
        r = self.api.get(reverse("console:assemblees")).json()
        self.assertEqual([(e["name"], e["fideles"]) for e in r["results"]], [("Cocody", 2)])
        self.assertEqual(self.api.patch(reverse("console:assemblee", args=[self.a.pk]),
                                        {"ville": "Abidjan"}, format="json").status_code, 403)  # view seulement
        self.assertEqual(self.api.post(reverse("console:assemblees"), {"name": "X"}, format="json").status_code, 403)
        self.connecter("admin_national", username="nat")
        r = self.api.patch(reverse("console:assemblee", args=[self.a.pk]),
                           {"ville": "Abidjan", "latitude": 5.35, "longitude": -3.99}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.a.refresh_from_db()
        self.assertEqual((self.a.ville, round(self.a.location.y, 2)), ("Abidjan", 5.35))
        self.assertEqual(self.api.patch(reverse("console:assemblee", args=[self.a.pk]), {"latitude": 5.0},
                                        format="json").status_code, 400)
        self.assertEqual(self.api.post(reverse("console:assemblees"), {"name": "Bouaké"}, format="json").status_code,
                         201)


class ParametresTests(Base):
    def test_roles_attributions_flags_journal(self):
        admin = self.connecter("super_admin", username="sa")
        cible = make_user("futur_secretaire")
        sec = AccessRole.objects.get(code="secretaire")
        # attribution : portée vérifiée, doublon refusé
        url = reverse("console:attributions")
        self.assertEqual(self.api.post(url, {"user": cible.pk, "role": sec.pk}, format="json").status_code, 400)
        r = self.api.post(url, {"user": cible.pk, "role": sec.pk, "eglise": self.a.pk}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(RoleAssignment.objects.get(pk=r.json()["id"]).created_by, admin)
        self.assertEqual(self.api.post(url, {"user": cible.pk, "role": sec.pk, "eglise": self.a.pk},
                                       format="json").status_code, 400)
        # séparation des pouvoirs : pas d'auto-attribution
        r = self.api.post(url, {"user": admin.pk, "role": AccessRole.objects.get(code="admin_national").pk}, format="json")
        self.assertEqual(r.status_code, 403, r.content)
        mienne = admin.role_assignments.get()
        self.assertEqual(self.api.patch(reverse("console:attribution", args=[mienne.pk]), {"is_active": False},
                                        format="json").status_code, 403)
        # rôle : permissions validées, suppression bloquée s'il est attribué
        roles = reverse("console:roles")
        self.assertEqual(self.api.post(roles, {"code": "x", "name": "X", "permissions": ["fideles.voler"]},
                                       format="json").status_code, 400)
        r = self.api.patch(reverse("console:role", args=[sec.pk]), {"permissions": ["fideles.view", "fideles.view"]},
                           format="json")
        self.assertEqual(r.json()["permissions"], ["fideles.view"])
        self.assertEqual(self.api.patch(reverse("console:role", args=[sec.pk]), {"portee": "national"},
                                        format="json").status_code, 400)
        self.assertEqual(self.api.delete(reverse("console:role", args=[sec.pk])).status_code, 409)
        # fonctionnalité pilote sur une assemblée
        flag = FeatureFlag.objects.get(code="stories")
        r = self.api.patch(reverse("console:flag", args=[flag.pk]), {"enabled": True, "eglises": [self.a.pk]},
                           format="json")
        self.assertEqual((r.json()["enabled"], r.json()["eglises"]), (True, [self.a.pk]))
        journal = self.api.get(reverse("console:journal")).json()
        self.assertTrue({"Rôle", "Attribution", "Fonctionnalité"} <= {e["objet"] for e in journal})
        self.assertEqual(self.api.get(reverse("console:utilisateurs"), {"q": "futur"}).json()[0]["id"], cible.pk)

    def test_lecture_seule_sans_gestion(self):
        self.connecter("admin_national", username="nat")  # parametres.view seulement
        self.assertEqual(self.api.get(reverse("console:roles")).status_code, 200)
        self.assertEqual(self.api.post(reverse("console:roles"), {"code": "y", "name": "Y", "permissions": []},
                                       format="json").status_code, 403)
        self.connecter("admin_local", self.a, username="loc")
        self.assertEqual(self.api.get(reverse("console:roles")).status_code, 403)

"""Lot 07, vague 2 — Alliance Emploi (INN-18) : modération, alertes, candidatures, CV privés."""
import shutil
import tempfile
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from abmci.services.competences import resoudre
from rbac.models import AccessRole, FeatureFlag, RoleAssignment

from .models import Candidature, Offre

MEDIA = tempfile.mkdtemp(prefix="abmci-l07v2-media-")
PRIVE = tempfile.mkdtemp(prefix="abmci-l07v2-prive-")
PUSH = "abmci.services.notifications.push_inapp_notification"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)
    shutil.rmtree(PRIVE, ignore_errors=True)


def pdf(nom="cv.pdf", contenu=PDF):
    return SimpleUploadedFile(nom, contenu, content_type="application/pdf")


@override_settings(MEDIA_ROOT=MEDIA, PRIVATE_MEDIA_ROOT=PRIVE, PAYSTACK_SECRET_KEY="sk_test_l07v2",
                   PAYSTACK_ALLOWED_CURRENCIES={"XOF"})
class BaseModules(TestCase):
    flags = ("emploi", "business", "billetterie", "portail")

    def setUp(self):
        FeatureFlag.objects.filter(code__in=self.flags).update(enabled=True)
        self.cocody, self.yop = make_eglise("ABMCI Cocody"), make_eglise("ABMCI Yopougon")
        self.n = 0
        self.local_eb = AccessRole.objects.create(code="emploi-local", name="Emploi local",
                                                  permissions=[f"emploi_business.{a}" for a in
                                                               ("view", "create", "update", "manage")])

    def membre(self, eglise="cocody", role=None, national=False):
        self.n += 1
        u = make_user(f"v2-{self.n}")
        u.first_name, u.last_name = f"Prenom{self.n}", "Yao"
        u.save()
        f = fidele_of(u)
        f.eglise = {"cocody": self.cocody, "yop": self.yop, None: None}[eglise]
        f.save()
        if role:
            RoleAssignment.objects.create(user=u, role=role if isinstance(role, AccessRole)
                                          else AccessRole.objects.get(code=role),
                                          eglise=None if national else f.eglise)
        return u.__class__.objects.get(pk=u.pk)

    def jwt(self, u):
        c = APIClient()
        c.force_authenticate(u)
        return c

    def session(self, u):
        c = APIClient()
        c.force_login(u)
        return c


class EmploiTests(BaseModules):
    def setUp(self):
        super().setUp()
        self.recruteur = self.membre(eglise=None)  # non-fidèle : sans assemblée → modération nationale
        self.national = self.membre(role="admin_national", national=True)
        self.jwt(self.recruteur).put(reverse("emploi:recruteur"), {"organisation": "Ivoire Logistique",
                                                                   "secteur": "Transport"}, format="json")

    def creer_offre(self, **extra):
        data = {"titre": "Développeur Python", "metier": "Développeur", "type_contrat": "cdi",
                "description": "API Django, PostgreSQL.", "localisation": "Abidjan", "experience_min": 2,
                "competences": ["Python", "django"], "soumettre": True, **extra}
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = self.jwt(self.recruteur).post(reverse("emploi:mes-offres"), data, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json(), push

    def publier(self, pk, moderateur=None):
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = self.session(moderateur or self.national).post(reverse("console:offre-emploi", args=[pk]),
                                                               {"action": "publier"}, format="json")
        return r, push

    def test_flag_ferme_masque_le_service(self):
        FeatureFlag.objects.filter(code="emploi").update(enabled=False)
        self.assertEqual(APIClient().get(reverse("emploi:offres")).status_code, 404)
        self.assertEqual(self.jwt(self.recruteur).get(reverse("emploi:candidatures")).status_code, 404)

    def test_moderation_puis_publication_et_alertes(self):
        candidat = self.membre()
        self.jwt(candidat).post(reverse("emploi:alertes"), {"mots_cles": "python", "type_contrat": "cdi"}, format="json")
        autre = self.membre()
        self.jwt(autre).post(reverse("emploi:alertes"), {"mots_cles": "comptable"}, format="json")
        offre, push = self.creer_offre()
        self.assertEqual(offre["statut"], "moderation")
        self.assertIn(self.national.pk, push.call_args.args[0])  # modération nationale prévenue
        self.assertEqual(APIClient().get(reverse("emploi:offres")).json()["count"], 0)  # pas encore publique
        # Un modérateur local n'a pas autorité sur une offre sans assemblée
        local = self.membre(role=self.local_eb)
        r, _ = self.publier(offre["id"], local)
        self.assertEqual(r.status_code, 404)
        r, push = self.publier(offre["id"])
        self.assertEqual((r.status_code, r.json()["statut"], r.json()["alertes_envoyees"]), (200, "publiee", 1))
        destinataires = [c.args[0] for c in push.call_args_list]
        self.assertIn({self.recruteur.pk}, destinataires)
        self.assertIn({candidat.pk}, destinataires)
        self.assertNotIn({autre.pk}, destinataires)
        liste = APIClient().get(reverse("emploi:offres"), {"contrat": "cdi", "experience": 3, "q": "python"}).json()
        self.assertEqual(liste["count"], 1)
        self.assertEqual(APIClient().get(reverse("emploi:offres"), {"experience": 1}).json()["count"], 0)
        self.assertEqual(APIClient().get(reverse("emploi:offres"), {"localisation": "Bouaké"}).json()["count"], 0)

    def test_refus_motive_et_modification_republiee_apres_moderation(self):
        offre, _ = self.creer_offre()
        url = reverse("console:offre-emploi", args=[offre["id"]])
        self.assertEqual(self.session(self.national).post(url, {"action": "refuser"}, format="json").status_code, 400)
        r = self.session(self.national).post(url, {"action": "refuser", "motif": "Salaire à préciser"}, format="json")
        self.assertEqual(r.json()["statut"], "refusee")
        mine = reverse("emploi:mon-offre", args=[offre["id"]])
        self.jwt(self.recruteur).patch(mine, {"remuneration": "600 000 XOF"}, format="json")
        self.assertEqual(self.jwt(self.recruteur).patch(mine, {"action": "soumettre"}, format="json").json()["statut"],
                         "moderation")
        self.publier(offre["id"])
        r = self.jwt(self.recruteur).patch(mine, {"description": "Contenu changé"}, format="json")
        self.assertEqual(r.json()["statut"], "moderation")  # nouveau contenu : nouvelle modération
        self.assertEqual(APIClient().get(reverse("emploi:offre", args=[offre["id"]])).status_code, 404)

    def test_candidature_cv_prive_et_suivi(self):
        offre, _ = self.creer_offre()
        self.publier(offre["id"])
        candidat, curieux = self.membre(eglise="yop"), self.membre()
        c = self.jwt(candidat)
        self.assertEqual(c.post(reverse("emploi:postuler", args=[offre["id"]]), {"lettre": "Bonjour"}).status_code, 400)
        self.assertEqual(c.post(reverse("emploi:cv"), {"cv": pdf(contenu=b"MZ pas un pdf")}).status_code, 400)
        self.assertEqual(c.post(reverse("emploi:cv"), {"cv": pdf()}).status_code, 201)
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = c.post(reverse("emploi:postuler", args=[offre["id"]]), {"lettre": "Motivé"})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(push.call_args.args[0], {self.recruteur.pk})
        self.assertEqual(c.post(reverse("emploi:postuler", args=[offre["id"]]), {"lettre": "x"}).status_code, 409)
        cand = Candidature.objects.get()
        self.assertTrue(cand.cv.path.startswith(PRIVE))  # stockage privé, jamais sous MEDIA
        with self.assertRaises(ValueError):
            cand.cv.url  # aucune URL publique
        cv_url = reverse("emploi:candidature-cv", args=[cand.pk])
        self.assertEqual(self.jwt(curieux).get(cv_url).status_code, 404)
        self.assertEqual(self.jwt(self.national).get(cv_url).status_code, 404)  # la modération ne voit pas les CV
        r = self.jwt(self.recruteur).get(cv_url)
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "application/pdf"))
        self.assertIn("no-store", r["Cache-Control"])
        cand.refresh_from_db()
        self.assertEqual(cand.statut, "vue")
        recues = self.jwt(self.recruteur).get(reverse("emploi:candidatures-recues", args=[offre["id"]])).json()
        self.assertEqual(recues["candidatures"][0]["candidat"]["nom"], f"{candidat.first_name} Yao")
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            self.jwt(self.recruteur).patch(reverse("emploi:candidature", args=[cand.pk]),
                                           {"statut": "entretien", "note": "Profil solide", "message": "Mardi 10 h"},
                                           format="json")
        self.assertEqual(push.call_args.args[0], {candidat.pk})
        mes = c.get(reverse("emploi:candidatures")).json()
        self.assertEqual((mes[0]["statut"], mes[0]["message"]), ("entretien", "Mardi 10 h"))
        self.assertNotIn("note", mes[0])  # la note du recruteur reste privée
        self.assertEqual(c.patch(reverse("emploi:candidature", args=[cand.pk]), {"statut": "retenue"},
                                 format="json").status_code, 403)
        self.assertEqual(c.patch(reverse("emploi:candidature", args=[cand.pk]), {"statut": "retiree"},
                                 format="json").json()["statut"], "retiree")

    def test_favoris_et_portail_en_session(self):
        offre, _ = self.creer_offre()
        self.publier(offre["id"])
        u = self.membre()
        s = APIClient(enforce_csrf_checks=True)
        s.force_login(u)
        self.assertEqual(s.post(reverse("emploi:favori", args=[offre["id"]])).status_code, 403)  # CSRF exigé
        s = self.session(u)
        s.post(reverse("emploi:favori", args=[offre["id"]]))
        self.assertTrue(s.get(reverse("emploi:offre", args=[offre["id"]])).json()["favori"])
        self.assertEqual(len(s.get(reverse("emploi:favoris")).json()), 1)

    def test_competences_sans_doublon_et_fusion(self):
        a = resoudre(["Python", "  python ", "PYTHON"])
        self.assertEqual(len(a), 1)
        doublon = resoudre(["Pyhton"])[0]
        offre, _ = self.creer_offre(competences=["Pyhton"])
        r = self.session(self.national).post(reverse("console:competences"), {"fusion": doublon.pk, "cible": a[0].pk},
                                             format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(list(Offre.objects.get(pk=offre["id"]).competences.values_list("nom", flat=True)), ["Python"])
        self.assertEqual(self.session(self.national).post(reverse("console:competences"), {"nom": "python"},
                                                          format="json").status_code, 409)

"""Lot 09, vague 2 — prédications intelligentes (INN-06) et traduction (INN-08). Client Anthropic simulé."""
import json
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from emploi.tests import BaseModules
from fidele.models import BibleVerse, BibleVersion
from mediatheque.models import Media
from rbac.models import AccessRole

from .models import AnalysePredication, Traduction
from .sous_titres import ecrire_srt, ecrire_vtt, lire
from .tests import CLE, FauxClient, reponse, texte

VTT = """WEBVTT

00:00:01.000 --> 00:00:06.500
Frères et sœurs, ouvrons nos Bibles en Matthieu chapitre 18, verset 21.

00:00:06.500 --> 00:00:14.000
Pierre demande à Jésus combien de fois il doit pardonner à son frère.

00:01:05.250 --> 00:01:12.000
Jésus répond : soixante-dix fois sept fois. <i>Le pardon n'a pas de limite.</i>
"""

ANALYSE = {
    "resume": "Le pasteur montre que le pardon chrétien n'a pas de limite, à partir de la question de Pierre.",
    "chapitres": [{"debut_secondes": 1, "titre": "La question de Pierre", "resume": "Combien de fois pardonner ?"},
                  {"debut_secondes": 65, "titre": "Soixante-dix fois sept fois", "resume": "Un pardon sans limite."},
                  {"debut_secondes": 99999, "titre": "Hors durée", "resume": "…"}],
    "versets": [{"livre": "Matthieu", "chapitre": 18, "verset_debut": 21, "verset_fin": 22}],
    "fiche": {"titre": "Pardonner encore", "verset_cle": "Matthieu 18:22", "questions": ["Qui dois-je pardonner ?"],
              "application": "Écrire une lettre de pardon.", "priere": "Seigneur, apprends-moi à pardonner."},
    "mots_cles": ["pardon", "grâce"],
}


@override_settings(ANTHROPIC_API_KEY=CLE)
class PredicationsTests(BaseModules):
    flags = ("mediatheque", "portail")

    def setUp(self):
        super().setUp()
        lsg = BibleVersion.objects.get_or_create(code="LSG", defaults={"name": "Louis Segond 1910"})[0]  # créée par bible 0003
        BibleVerse.objects.create(version=lsg, book="Matthieu", chapter=18, verse=21, text="Alors Pierre s'approcha de lui, et dit…")
        BibleVerse.objects.create(version=lsg, book="Matthieu", chapter=18, verse=22, text="Jésus lui dit : Je ne te dis pas jusqu'à sept fois…")
        self.media = Media.objects.create(titre="Le pardon sans limite", type="video", youtube_id="abcDEF12345", publie=True,
                                          eglise=self.cocody, orateur="Pasteur Yao")
        self.admin = self.membre(role="admin_local")  # mediatheque.* sur Cocody
        role = AccessRole.objects.create(code="media-redaction", name="Rédaction médias",
                                         permissions=["mediatheque.view", "mediatheque.update"])
        self.redacteur = self.membre(role=role)

    def importer(self, user=None, contenu=VTT):
        return self.session(user or self.redacteur).post(
            reverse("console:ia-predication", args=[self.media.pk]),
            {"fichier": SimpleUploadedFile("predication.vtt", contenu.encode(), "text/vtt")}, format="multipart")

    def analyser(self, faux):
        with mock.patch("ia.client.client", return_value=faux), mock.patch(
                "ia.tasks.analyser_predication.delay", side_effect=lambda pk, uid: __import__("ia.tasks").tasks.analyser_predication(pk, uid)), \
                self.captureOnCommitCallbacks(execute=True):
            return self.session(self.redacteur).post(reverse("console:ia-predication", args=[self.media.pk]), {"action": "analyser"}, format="json")

    def test_sous_titres(self):
        segments = lire(VTT)
        self.assertEqual((len(segments), segments[2]["debut"]), (3, 65.25))
        self.assertNotIn("<i>", segments[2]["texte"])
        self.assertEqual(lire(ecrire_srt(segments)), segments)
        self.assertIn("00:01:05.250 --> 00:01:12.000", ecrire_vtt(segments))

    def test_import_analyse_relecture_publication(self):
        self.assertEqual(self.importer(self.membre(eglise="yop", role="admin_local")).status_code, 404)
        r = self.importer()
        self.assertEqual((r.status_code, r.json()["analyse"]["source"], r.json()["analyse"]["nb_segments"]), (201, "vtt", 3))
        faux = FauxClient(reponse(texte(json.dumps(ANALYSE))))
        self.assertEqual(self.analyser(faux).status_code, 200)
        appel = faux.appels[0]
        self.assertTrue(appel["flux"])
        self.assertEqual((appel["output_config"]["effort"], appel["output_config"]["format"]["type"]), ("high", "json_schema"))
        self.assertIn("[01:05] Jésus répond", appel["messages"][0]["content"])
        a = AnalysePredication.objects.get()
        self.assertEqual(a.statut, "a_valider")
        self.assertEqual(a.versets[0]["reference"], "Matthieu 18:21-22")
        self.assertTrue(a.versets[0]["texte"].startswith("Alors Pierre"))
        self.assertIsNone(a.chapitres[2]["debut_secondes"])  # horodatage hors durée écarté
        slug = self.media.slug
        self.assertEqual(APIClient().get(reverse("ia:synthese", args=[slug])).status_code, 404)  # pas encore relue
        self.session(self.redacteur).patch(reverse("console:ia-predication", args=[self.media.pk]), {"resume": "Résumé relu."}, format="json")
        url = reverse("console:ia-predication", args=[self.media.pk])
        self.assertEqual(self.session(self.redacteur).post(url, {"action": "publier"}, format="json").status_code, 403)
        self.assertEqual(self.session(self.admin).post(url, {"action": "publier"}, format="json").json()["analyse"]["statut"], "publiee")
        public = APIClient().get(reverse("ia:synthese", args=[slug])).json()
        self.assertEqual((public["resume"], public["chapitres"][1]["horodatage"]), ("Résumé relu.", "01:05"))
        self.assertIn("relue par l'équipe", public["mention"])
        vtt = APIClient().get(reverse("ia:sous-titres", args=[slug, "fr", "vtt"]))
        self.assertTrue(vtt.content.decode().startswith("WEBVTT"))
        # Recherche dans les transcriptions (racines françaises : « pardonne » trouve « pardonner »)
        trouves = APIClient().get(reverse("ia:recherche"), {"q": "pardonne"}).json()
        self.assertEqual(trouves[0]["slug"], slug)
        self.assertIn("«", trouves[0]["extrait"])

    def test_traduction_alignee_puis_publiee(self):
        self.importer()
        self.analyser(FauxClient(reponse(texte(json.dumps(ANALYSE)))))
        url = reverse("console:ia-traductions", args=[self.media.pk])

        def traduire(faux):
            with mock.patch("ia.client.client", return_value=faux), mock.patch(
                    "ia.tasks.traduire_predication.delay", side_effect=lambda pk, uid: __import__("ia.tasks").tasks.traduire_predication(pk, uid)), \
                    self.captureOnCommitCallbacks(execute=True):
                return self.session(self.redacteur).post(url, {"langue": "en"}, format="json")
        textes = {"resume": "The pastor shows that Christian forgiveness has no limit.", "fiche": {**ANALYSE["fiche"], "titre": "Forgive again"}}
        mauvais = FauxClient(reponse(texte(json.dumps(textes))), reponse(texte(json.dumps({"lignes": ["Only one line"]}))))
        traduire(mauvais)
        self.assertEqual(Traduction.objects.get().statut, "erreur")  # alignement refusé
        bon = FauxClient(reponse(texte(json.dumps(textes))), reponse(texte(json.dumps({"lignes": [
            "Brothers and sisters, let us open our Bibles to Matthew 18:21.", "Peter asks Jesus how many times he must forgive.",
            "Jesus answers: seventy times seven. Forgiveness has no limit."]}))))
        self.assertEqual(traduire(bon).status_code, 201)
        t = Traduction.objects.get()
        self.assertEqual((t.statut, t.sous_titres[2]["debut"]), ("a_valider", 65.25))
        self.session(self.admin).post(reverse("console:ia-predication", args=[self.media.pk]), {"action": "publier"}, format="json")
        self.session(self.admin).post(reverse("console:ia-traduction", args=[t.pk]), {"action": "publier"}, format="json")
        public = APIClient().get(reverse("ia:synthese", args=[self.media.slug])).json()
        self.assertEqual((public["traductions"][0]["langue"], public["traductions"][0]["fiche"]["titre"]), ("en", "Forgive again"))
        srt = APIClient().get(reverse("ia:sous-titres", args=[self.media.slug, "en", "srt"])).content.decode()
        self.assertIn("00:01:05,250 --> 00:01:12,000\nJesus answers", srt)

    def test_ia_non_configuree(self):
        self.importer()
        with override_settings(ANTHROPIC_API_KEY=""):
            r = self.session(self.redacteur).post(reverse("console:ia-predication", args=[self.media.pk]), {"action": "analyser"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.importer(contenu="trop court").status_code, 400)

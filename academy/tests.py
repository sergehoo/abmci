"""Lot 08, vague 1 — Alliance Academy (INN-22) : cours en ligne d'un parcours existant, espace formateur,
inscriptions, progression, évaluations, certificat PDF vérifiable."""
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from emploi.tests import PDF, PUSH, BaseModules
from formation.models import Formation

from .models import Certificat, Cours


class AcademyTests(BaseModules):
    flags = ("academy", "portail")

    def setUp(self):
        super().setUp()
        self.national = self.membre(role="admin_national", national=True)
        self.formateur = self.membre()
        self.formation = Formation.objects.create(nom="Fondements de la foi", theme="disciple", description="Les bases.")

    def creer_cours(self, **extra):
        r = self.session(self.national).post(reverse("console:academy-cours"), {
            "formation": self.formation.pk, "resume": "Six chapitres pour bien commencer.", "niveau": "debutant",
            "formateurs": [self.formateur.fidele.pk], **extra}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def contenu(self, cours_id):
        f = self.jwt(self.formateur)
        ch = f.post(reverse("academy:gestion-chapitres", args=[cours_id]), {"titre": "Le salut", "ordre": 1}, format="json").json()
        textes = f.post(reverse("academy:gestion-ressources", args=[ch["id"]]),
                        {"type": "texte", "titre": "Introduction", "contenu": "Par la grâce, par la foi."}, format="json")
        self.assertEqual(textes.status_code, 201, textes.content)
        video = f.post(reverse("academy:gestion-ressources", args=[ch["id"]]),
                       {"type": "video", "titre": "Enseignement", "youtube": "https://youtu.be/dQw4w9WgXcQ"}, format="json")
        self.assertEqual(video.json()["youtube_id"], "dQw4w9WgXcQ")
        self.assertEqual(f.post(reverse("academy:gestion-ressources", args=[ch["id"]]), {"type": "pdf", "titre": "Fiche"},
                                format="multipart").status_code, 400)
        pdf = f.post(reverse("academy:gestion-ressources", args=[ch["id"]]),
                     {"type": "pdf", "titre": "Fiche", "fichier": SimpleUploadedFile("fiche.pdf", PDF, "application/pdf")},
                     format="multipart")
        self.assertEqual(pdf.status_code, 201, pdf.content)
        ev = f.post(reverse("academy:gestion-evaluations", args=[cours_id]), {"titre": "Bilan", "chapitre": ch["id"],
                                                                               "tentatives_max": 2}, format="json").json()
        self.assertEqual(f.post(reverse("academy:gestion-evaluation", args=[ev["id"]]),
                                {"texte": "Q", "choix": ["a"], "bonnes": [0]}, format="json").status_code, 400)
        q = f.post(reverse("academy:gestion-evaluation", args=[ev["id"]]), {
            "texte": "Comment sommes-nous sauvés ?", "choix": ["Par les œuvres", "Par la grâce, par la foi", "Par la tradition"],
            "bonnes": [1], "explication": "Éphésiens 2:8."}, format="json").json()
        return ch, ev, q, [textes.json()["id"], video.json()["id"], pdf.json()["id"]]

    def test_parcours_complet_jusqu_au_certificat(self):
        cours = self.creer_cours()
        ch, ev, q, ressources = self.contenu(cours["id"])
        # Le formateur ne publie pas ; le responsable national publie depuis la console
        self.assertEqual(self.jwt(self.formateur).patch(reverse("academy:gestion-cours", args=[cours["id"]]), {"publie": True},
                                                        format="json").status_code, 403)
        self.assertEqual(APIClient().get(reverse("academy:cours-liste")).json(), [])
        self.session(self.national).patch(reverse("console:academy-cours-detail", args=[cours["id"]]), {"publie": True}, format="json")
        liste = APIClient().get(reverse("academy:cours-liste")).json()
        self.assertEqual((liste[0]["titre"], liste[0]["chapitres"]), ("Fondements de la foi", 1))
        apprenant = self.membre(eglise=None)  # non-fidèle
        a = self.jwt(apprenant)
        self.assertEqual(a.get(reverse("academy:ressource", args=[ressources[0]])).status_code, 403)
        self.assertEqual(a.post(reverse("academy:inscription", args=["fondements-de-la-foi"])).status_code, 201)
        self.assertEqual(a.get(reverse("academy:ressource", args=[ressources[1]])).json()["youtube_id"], "dQw4w9WgXcQ")
        for r in ressources:
            a.post(reverse("academy:ressource", args=[r]))
        rate = a.post(reverse("academy:evaluation", args=[ev["id"]]), {"reponses": {str(q["id"]): [0]}}, format="json").json()
        self.assertEqual((rate["score"], rate["reussie"], rate["tentatives_restantes"]), (0, False, 1))
        self.assertNotIn("bonnes", rate["correction"][0])  # bonnes réponses non dévoilées avant la dernière tentative
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            ok = a.post(reverse("academy:evaluation", args=[ev["id"]]), {"reponses": {str(q["id"]): [1]}}, format="json").json()
        self.assertTrue(ok["reussie"])
        self.assertEqual(ok["correction"][0]["bonnes"], [1])
        self.assertEqual(ok["progression"], 100)
        self.assertTrue(ok["certificat"])
        self.assertEqual(push.call_args.args[0], {apprenant.pk})
        self.assertEqual(a.post(reverse("academy:evaluation", args=[ev["id"]]), {"reponses": {}}, format="json").status_code, 400)
        pdf = a.get(reverse("academy:certificat-pdf", args=[ok["certificat"]]))
        self.assertEqual((pdf.status_code, pdf.content[:5]), (200, b"%PDF-"))
        self.assertEqual(self.jwt(self.membre()).get(reverse("academy:certificat-pdf", args=[ok["certificat"]])).status_code, 404)
        self.assertContains(self.client.get(f"/certificats/{ok['certificat']}"), "Certificat authentique")
        self.assertEqual(self.client.get("/certificats/faux-code").status_code, 404)
        mes = a.get(reverse("academy:mes-cours")).json()
        self.assertEqual((mes[0]["mon_inscription"]["statut"], mes[0]["mon_inscription"]["certificat"]), ("terminee", ok["certificat"]))
        suivi = self.jwt(self.formateur).get(reverse("academy:gestion-apprenants", args=[cours["id"]])).json()
        self.assertEqual((suivi["apprenants"][0]["progression"], suivi["statistiques"]["certifies"]), (100, 1))
        self.assertEqual(self.jwt(apprenant).get(reverse("academy:gestion-apprenants", args=[cours["id"]])).status_code, 403)
        self.assertEqual(Certificat.objects.count(), 1)

    def test_cours_reserve_aux_fideles_et_portee(self):
        cours = self.creer_cours(ouvert_a_tous=False, eglise=self.cocody.pk, publie=True)
        self.contenu(cours["id"])
        self.assertEqual(self.jwt(self.membre(eglise=None)).post(reverse("academy:inscription", args=["fondements-de-la-foi"]))
                         .status_code, 403)
        self.assertEqual(self.jwt(self.membre(eglise="yop")).post(reverse("academy:inscription", args=["fondements-de-la-foi"]))
                         .status_code, 403)
        self.assertEqual(self.jwt(self.membre()).post(reverse("academy:inscription", args=["fondements-de-la-foi"])).status_code, 201)
        # Un responsable local d'une autre assemblée ne gère pas ce cours
        autre = self.membre(eglise="yop", role="admin_local")
        self.assertEqual(self.jwt(autre).get(reverse("academy:gestion-cours", args=[cours["id"]])).status_code, 403)
        local = self.membre(role="admin_local")
        self.assertEqual(self.jwt(local).get(reverse("academy:gestion-cours", args=[cours["id"]])).status_code, 200)
        self.assertEqual(Cours.objects.get().formateurs.get(), self.formateur)

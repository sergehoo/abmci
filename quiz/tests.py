"""Lot 08, vague 1 — Quiz bibliques (INN-23) : banque validée, quiz du jour, corrections, séries, badges,
challenges par assemblée."""
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from emploi.tests import BaseModules
from fidele.models import BibleVerse, BibleVersion

from .models import BadgeObtenu, Challenge, Participation, Question, QuizQuotidien


class QuizTests(BaseModules):
    flags = ("quiz", "portail")

    def setUp(self):
        super().setUp()
        self.responsable = self.membre(role="admin_local")  # formation.* sur Cocody

    def valider(self, n=10, niveau=None):
        qs = Question.objects.filter(statut="proposee").exclude(niveau="enfant") if niveau is None else \
            Question.objects.filter(statut="proposee", niveau=niveau)
        c = self.session(self.responsable)
        for q in qs[:n]:
            self.assertEqual(c.post(reverse("console:quiz-question", args=[q.pk]), {"action": "valider"}, format="json").status_code, 200)

    def test_banque_initiale_a_valider(self):
        self.assertGreaterEqual(Question.objects.filter(statut="proposee").count(), 35)
        self.assertFalse(Question.objects.filter(statut="validee").exists())
        u = self.membre()
        self.assertFalse(self.jwt(u).get(reverse("quiz:jour")).json()["disponible"])
        secretaire = self.membre(role="secretaire")  # rédige mais ne valide pas
        q = Question.objects.first()
        self.assertEqual(self.session(secretaire).post(reverse("console:quiz-question", args=[q.pk]), {"action": "valider"},
                                                       format="json").status_code, 403)
        r = self.session(secretaire).post(reverse("console:quiz-questions"), {
            "texte": "Qui a écrit la plupart des psaumes ?", "choix": ["David", "Moïse"], "bonne_reponse": 0,
            "livre": "Psaumes", "chapitre": 3, "niveau": "decouverte"}, format="json")
        self.assertEqual((r.status_code, r.json()["statut"]), (201, "proposee"))
        self.assertEqual(self.session(secretaire).post(reverse("console:quiz-questions"), {
            "texte": "x", "choix": ["a", "b"], "bonne_reponse": 0, "livre": "Livre inconnu", "chapitre": 1}, format="json").status_code, 400)

    def test_quiz_du_jour_correction_badges(self):
        self.valider()
        version = BibleVersion.objects.get_or_create(code="LSG", defaults={"name": "Louis Segond 1910"})[0]  # créée par bible 0003
        u = self.membre(eglise=None)
        c = self.jwt(u)
        jour = c.get(reverse("quiz:jour")).json()
        self.assertEqual((jour["disponible"], len(jour["questions"])), (True, 5))
        self.assertNotIn("bonne_reponse", jour["questions"][0])
        quiz = QuizQuotidien.objects.get()
        questions = list(quiz.questions.all())
        q0 = questions[0]
        if q0.verset_debut:
            BibleVerse.objects.create(version=version, book=q0.livre, chapter=q0.chapitre, verse=q0.verset_debut, text="Texte du verset.")
        r = c.post(reverse("quiz:jour"), {"reponses": {str(q.pk): q.bonne_reponse for q in questions}, "duree_secondes": 42},
                   format="json").json()
        self.assertEqual((r["bonnes"], r["total"], r["serie"]), (5, 5, 1))
        self.assertEqual({b["code"] for b in r["badges"]}, {"premier-pas", "sans-faute"})
        self.assertEqual(r["correction"][0]["reference"], q0.reference)
        if q0.verset_debut:
            self.assertEqual(r["correction"][0]["verset"], "Texte du verset.")
        self.assertEqual(c.post(reverse("quiz:jour"), {"reponses": {}}, format="json").status_code, 409)
        self.assertIn("participation", c.get(reverse("quiz:jour")).json())
        # Série : 6 jours précédents déjà joués → badge « Fidèle 7 jours » au 7e
        u2 = self.membre()
        for i in range(1, 7):
            q = QuizQuotidien.objects.create(date=timezone.localdate() - timedelta(days=i))
            Participation.objects.create(user=u2, quotidien=q, bonnes=3, total=5)
        r2 = self.jwt(u2).post(reverse("quiz:jour"), {"reponses": {}}, format="json").json()
        self.assertEqual(r2["serie"], 7)
        self.assertIn("serie-7", {b["code"] for b in r2["badges"]})
        moi = self.jwt(u2).get(reverse("quiz:moi")).json()
        self.assertEqual((moi["quiz"], moi["serie"]), (7, 7))
        self.assertTrue(next(b for b in moi["badges"] if b["code"] == "serie-7")["obtenu_le"])

    def test_modifier_une_question_validee_impose_une_relecture(self):
        self.valider(1)
        q = Question.objects.get(statut="validee")
        self.session(self.responsable).patch(reverse("console:quiz-question", args=[q.pk]), {"explication": "Précision."},
                                             format="json")
        q.refresh_from_db()
        self.assertEqual((q.statut, q.valide_par), ("proposee", None))

    def test_challenge_par_assemblee_et_classement(self):
        self.valider(6)
        ids = list(Question.objects.filter(statut="validee").values_list("pk", flat=True)[:3])
        maintenant = timezone.now()
        r = self.session(self.responsable).post(reverse("console:quiz-challenges"), {
            "titre": "Challenge de l'Avent", "niveau": "decouverte", "debut": maintenant - timedelta(hours=1),
            "fin": maintenant + timedelta(days=2), "questions": ids, "eglise": self.cocody.pk, "publie": True}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.session(self.responsable).post(reverse("console:quiz-challenges"), {
            "titre": "National", "debut": maintenant, "fin": maintenant + timedelta(days=1), "questions": ids}, format="json")
            .status_code, 403)
        ch = r.json()["id"]
        self.assertEqual(self.jwt(self.membre(eglise="yop")).get(reverse("quiz:challenge", args=[ch])).status_code, 404)
        a, b = self.membre(), self.membre()
        bonnes = {str(q.pk): q.bonne_reponse for q in Question.objects.filter(pk__in=ids)}
        self.jwt(a).post(reverse("quiz:challenge", args=[ch]), {"reponses": bonnes, "duree_secondes": 30}, format="json")
        r = self.jwt(b).post(reverse("quiz:challenge", args=[ch]), {"reponses": {}, "duree_secondes": 10}, format="json").json()
        self.assertIn("challenger", {x["code"] for x in r["badges"]})
        detail = self.jwt(b).get(reverse("quiz:challenge", args=[ch])).json()
        self.assertEqual([x["bonnes"] for x in detail["classement"]], [3, 0])
        self.assertNotIn("questions", detail)
        Challenge.objects.filter(pk=ch).update(fin=timezone.now() - timedelta(hours=1))
        from quiz.services import podiums_de_la_veille
        self.assertEqual(podiums_de_la_veille(), 2)
        self.assertTrue(BadgeObtenu.objects.filter(user=a, badge__code="podium").exists())

    def test_entrainement_enfant(self):
        self.valider(4, niveau="enfant")
        r = self.jwt(self.membre()).get(reverse("quiz:entrainement"), {"niveau": "enfant"}).json()
        self.assertEqual(len(r["questions"]), 4)
        q = Question.objects.get(pk=r["questions"][0]["id"])
        corr = self.jwt(self.membre()).post(reverse("quiz:entrainement"), {"reponses": {str(q.pk): q.bonne_reponse}},
                                            format="json").json()
        self.assertEqual((corr["bonnes"], corr["total"]), (1, 1))

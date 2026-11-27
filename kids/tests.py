"""Lot 08, vague 2 — Alliance Kids (INN-24) : profils supervisés, code parent, contenus validés par âge,
contrôle du temps et des plages, jeux éducatifs, journal ; aucune donnée d'enfant hors du compte parent."""
from datetime import time, timedelta
from unittest import mock

from django.urls import reverse
from django.utils import timezone

from emploi.tests import BaseModules
from quiz.models import Question

from .models import Activite, Contenu, Enfant

ANNEE_7_ANS = timezone.localdate().year - 7


class KidsTests(BaseModules):
    flags = ("kids", "portail")

    def setUp(self):
        super().setUp()
        self.parent = self.membre()
        self.p = self.jwt(self.parent)
        self.p.put(reverse("kids:code"), {"code": "2468"}, format="json")

    def enfant(self, **extra):
        r = self.p.post(reverse("kids:enfants"), {"prenom": "Noé", "annee_naissance": ANNEE_7_ANS, "avatar": "lion",
                                                  "code_parent": "2468", **extra}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def contenu(self, **data):
        redacteur = self.membre(role="secretaire")
        r = self.session(redacteur).post(reverse("console:kids-contenus"), data, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.session(self.membre(role="admin_local")).post(reverse("console:kids-contenu", args=[r.json()["id"]]),
                                                            {"action": "valider"}, format="json")
        return r.json()["id"]

    def test_code_parent_et_profils(self):
        self.assertEqual(self.p.post(reverse("kids:enfants"), {"prenom": "Noé", "annee_naissance": ANNEE_7_ANS},
                                     format="json").status_code, 403)
        self.assertEqual(self.p.post(reverse("kids:enfants"), {"prenom": "Bébé", "annee_naissance": timezone.localdate().year - 1,
                                                               "code_parent": "2468"}, format="json").status_code, 400)
        e = self.enfant()
        self.assertEqual(e["tranche"], "6-8")
        self.assertFalse(self.p.post(reverse("kids:code"), {"code": "0000"}, format="json").json()["valide"])
        self.assertTrue(self.p.post(reverse("kids:code"), {"code": "2468"}, format="json").json()["valide"])
        for _ in range(5):
            self.p.post(reverse("kids:code"), {"code": "1111"}, format="json")
        self.assertEqual(self.p.post(reverse("kids:code"), {"code": "2468"}, format="json").status_code, 403)  # bloqué 15 min
        # Profil invisible pour un autre compte
        self.assertEqual(self.jwt(self.membre()).get(reverse("kids:contenus", args=[e["id"]])).status_code, 404)

    def test_contenus_valides_par_age_et_types(self):
        histoire = self.contenu(titre="Daniel et les lions", type="histoire", tranches=["6-8"], texte="Daniel priait trois fois par jour…",
                                livre="Daniel", chapitre=6)
        self.contenu(titre="Pour les petits", type="histoire", tranches=["3-5"], texte="Dieu a tout créé.")
        self.session(self.membre(role="secretaire")).post(reverse("console:kids-contenus"), {
            "titre": "Brouillon", "type": "histoire", "texte": "…"}, format="json")  # non validé : invisible
        self.assertEqual(self.session(self.membre(role="secretaire")).post(reverse("console:kids-contenus"), {
            "titre": "Vidéo", "type": "video"}, format="json").status_code, 400)
        video = self.contenu(titre="Chant animé", type="video", tranches=[], youtube="https://youtu.be/dQw4w9WgXcQ")
        e = self.enfant()
        ids = [c["id"] for c in self.p.get(reverse("kids:contenus", args=[e["id"]])).json()["contenus"]]
        self.assertEqual(set(ids), {histoire, video})
        self.p.patch(reverse("kids:enfant", args=[e["id"]]), {"types_autorises": ["histoire"], "code_parent": "2468"}, format="json")
        ids = [c["id"] for c in self.p.get(reverse("kids:contenus", args=[e["id"]])).json()["contenus"]]
        self.assertEqual(ids, [histoire])
        detail = self.p.get(reverse("kids:contenu", args=[e["id"], histoire])).json()
        self.assertEqual((detail["reference"], detail["texte"][:6]), ("Daniel 6", "Daniel"))

    def test_temps_quotidien_et_plage_horaire(self):
        c = self.contenu(titre="Noé et l'arche", type="histoire", texte="Dieu demanda à Noé de construire une arche.")
        e = self.enfant(minutes_par_jour=5)
        self.p.post(reverse("kids:activite", args=[e["id"]]), {"contenu": c, "duree_secondes": 300}, format="json")
        r = self.p.get(reverse("kids:contenus", args=[e["id"]])).json()
        self.assertEqual((r["acces"], r["contenus"]), (False, []))
        self.assertIn("écoulé", r["raison"])
        self.assertEqual(self.p.get(reverse("kids:contenu", args=[e["id"], c])).status_code, 403)
        e2 = self.enfant(prenom="Léa")
        Enfant.objects.filter(pk=e2["id"]).update(heure_debut=time(0, 0), heure_fin=time(0, 1))
        with mock.patch("django.utils.timezone.localtime", return_value=timezone.now().replace(hour=12)):
            self.assertFalse(self.p.get(reverse("kids:contenus", args=[e2["id"]])).json()["acces"])
        journal = self.p.get(reverse("kids:journal", args=[e["id"]])).json()
        self.assertEqual(journal["activites"][0]["minutes"], 5)

    def test_jeux_quiz_junior_et_verset(self):
        for q in Question.objects.filter(niveau="enfant")[:5]:
            q.statut = "validee"
            q.save()
        quiz = self.contenu(titre="Quiz junior", type="jeu", jeu="quiz")
        verset = self.contenu(titre="Jean 3:16", type="jeu", jeu="verset", texte="Car Dieu a tant aimé le monde", livre="Jean",
                              chapitre=3, verset_debut=16)
        e = self.enfant()
        partie = self.p.get(reverse("kids:contenu", args=[e["id"], quiz])).json()
        self.assertEqual(len(partie["questions"]), 5)
        bonnes = {str(q.pk): q.bonne_reponse for q in Question.objects.filter(pk__in=[x["id"] for x in partie["questions"]])}
        r = self.p.post(reverse("kids:activite", args=[e["id"]]), {"contenu": quiz, "duree_secondes": 60, "reponses": bonnes}, format="json").json()
        self.assertEqual((r["bonnes"], r["total"]), (5, 5))
        jeu = self.p.get(reverse("kids:contenu", args=[e["id"], verset])).json()
        self.assertEqual(sorted(jeu["mots"]), sorted("Car Dieu a tant aimé le monde".split()))
        self.assertEqual(jeu["texte"], "")  # la réponse n'est pas envoyée avant la fin du jeu
        r = self.p.post(reverse("kids:activite", args=[e["id"]]), {"contenu": verset, "duree_secondes": 30,
                                                                   "ordre": "Car Dieu a tant aimé le monde".split()}, format="json").json()
        self.assertTrue(r["juste"])
        self.assertEqual(Activite.objects.filter(enfant_id=e["id"]).count(), 2)
        stats = self.session(self.membre(role="admin_local")).get(reverse("console:kids-statistiques")).json()
        self.assertEqual(stats["profils"], 1)
        self.assertNotIn("Noé", str(stats))

    def test_modifier_un_contenu_valide_impose_une_relecture(self):
        c = self.contenu(titre="Zachée", type="histoire", texte="Zachée monta sur un sycomore.")
        self.session(self.membre(role="secretaire")).patch(reverse("console:kids-contenu", args=[c]), {"resume": "Luc 19"}, format="json")
        self.assertEqual(Contenu.objects.get(pk=c).statut, "propose")

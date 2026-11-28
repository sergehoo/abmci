"""Complément INN-32 — plans de lecture biblique sur le parcours INN-07 : catalogue réel et complet (aucune
journée vide, chaque chapitre une fois), import idempotent, enseignements exposés seulement après validation
pastorale par une autre personne, publication programmée, campagne, rattrapage, notes privées, lecture du jour,
lecture collective (invitations, discussions modérées, progression agrégée), statistiques sans données
individuelles."""
import json
from collections import Counter
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from rbac.models import AccessRole, RoleAssignment

from .catalogue import PLANS, TOUT, chapitres, construire
from .models import GroupeLecture, InscriptionPlan, JourLu, JourPlan, MembreGroupeLecture, PlanLecture
from .tests import PUSH, Base


class CatalogueTests(Base):
    def test_plans_complets_sans_journee_vide(self):
        attendu = Counter((c, ch) for c, ch, _ in chapitres(TOUT))
        self.assertEqual(sum(attendu.values()), 1189)
        for code in PLANS:
            meta, jours = construire(code)
            self.assertTrue(jours and all(lectures for _t, lectures in jours), code)
            if code in ("bible-365", "bible-90", "bible-chronologique"):
                couverts = Counter((l["code"], c) for _t, ls in jours for l in ls for c in range(l["debut"], l["fin"] + 1))
                self.assertEqual(couverts, attendu, code)  # chaque chapitre exactement une fois
        self.assertEqual(len(construire("bible-365")[1]), 365)
        self.assertEqual(len(construire("nouveau-testament")[1]), 260)
        self.assertEqual(len(construire("psaumes-30")[1]), 30)
        self.assertEqual(len(construire("proverbes-31")[1]), 31)

    def test_import_idempotent_non_publie_et_protection_des_progressions(self):
        call_command("importer_plans_lecture", stdout=StringIO())
        self.assertEqual(PlanLecture.objects.filter(modele__isnull=False).count(), len(PLANS))
        self.assertFalse(PlanLecture.objects.filter(modele__isnull=False, publie=True).exists())
        p = PlanLecture.objects.get(modele="pardon")
        self.assertEqual(p.jours.get(numero=6).libelle, "1 Jean 1:5-2:2")
        self.assertEqual(p.jours.get(numero=1).titre, "Pardonne-nous nos offenses")
        sortie = StringIO()
        call_command("importer_plans_lecture", stdout=sortie)
        self.assertIn(f"inchanges {len(PLANS)}", sortie.getvalue())
        # programme modifié localement + inscrits : l'import ne réécrit pas (progressions conservées)
        InscriptionPlan.objects.create(user=self.awa, plan=p, debut=timezone.localdate())
        JourPlan.objects.filter(plan=p, numero=14).delete()
        sortie = StringIO()
        call_command("importer_plans_lecture", "--plans", "pardon", stdout=sortie)
        self.assertIn("proteges 1", sortie.getvalue())
        self.assertEqual(p.jours.count(), 13)


class PlansMembreTests(Base):
    def setUp(self):
        super().setUp()
        call_command("importer_plans_lecture", "--plans", "priere,proverbes-31", stdout=StringIO())
        self.priere = PlanLecture.objects.get(modele="priere")
        self.priere.publie = True
        self.priere.save()
        self.editeur = self.membre(role="admin_national")
        role = AccessRole.objects.create(code="conseil_pastoral", name="Conseil pastoral", portee="national",
                                         permissions=["dashboard.view", "pastorale.manage"])
        self.pasteur = self.membre()
        RoleAssignment.objects.create(user=self.pasteur, role=role)

    def test_enseignements_exposes_seulement_apres_validation_pastorale(self):
        url_jour = reverse("console:plan-jour", args=[self.priere.pk, 1])
        r = self.session(self.editeur).patch(url_jour, {"meditation": "Jésus enseigne à prier.", "priere": "Notre Père…",
                                                        "question": "Comment je prie ?", "application": "Prier chaque matin."},
                                             format="json")
        self.assertEqual(r.json()["statut_pastoral"], "brouillon")
        detail = reverse("spiritualite:plan", args=[self.priere.slug])
        self.assertEqual(self.jwt(self.awa).get(detail).json()["programme"][0]["meditation"], "")
        pastoral = reverse("console:plan-pastoral", args=[self.priere.pk])
        self.assertEqual(self.session(self.editeur).post(pastoral, {"action": "soumettre"}, format="json").status_code, 200)
        # l'auteur ne valide pas ; un administrateur sans droit pastoral non plus
        self.assertEqual(self.session(self.editeur).post(pastoral, {"action": "valider"}, format="json").status_code, 403)
        file = self.session(self.pasteur).get(reverse("console:plans-validation")).json()
        self.assertEqual([p["id"] for p in file], [self.priere.pk])
        self.assertEqual(self.session(self.pasteur).get(pastoral).json()["programme"][0]["priere"], "Notre Père…")
        r = self.session(self.pasteur).post(pastoral, {"action": "valider"}, format="json")
        self.assertEqual(r.json()["statut_pastoral"], "valide")
        jour1 = self.jwt(self.awa).get(detail).json()["programme"][0]
        self.assertEqual((jour1["meditation"], jour1["application"]), ("Jésus enseigne à prier.", "Prier chaque matin."))
        # toute modification d'un enseignement validé le retire jusqu'à une nouvelle validation
        self.session(self.editeur).patch(url_jour, {"meditation": "Nouvelle version"}, format="json")
        self.assertEqual(self.jwt(self.awa).get(detail).json()["programme"][0]["meditation"], "")

    def test_publication_programmee_et_campagne(self):
        prov = PlanLecture.objects.get(modele="proverbes-31")
        prov.publie, prov.publication_le = True, timezone.now() + timedelta(days=2)
        prov.save()
        slugs = [p["slug"] for p in self.jwt(self.awa).get(reverse("spiritualite:plans")).json()]
        self.assertNotIn(prov.slug, slugs)
        prov.publication_le = timezone.now() - timedelta(minutes=1)
        prov.campagne, prov.campagne_debut = True, timezone.localdate() - timedelta(days=3)
        prov.save()
        r = self.jwt(self.awa).post(reverse("spiritualite:inscription", args=[prov.slug]),
                                    {"debut": str(timezone.localdate())}, format="json")
        self.assertEqual(r.json()["jour_calendrier"], 4)  # date de la campagne imposée
        self.assertEqual(self.jwt(self.awa).get(reverse("spiritualite:plans"), {"categorie": "livre"}).json()[0]["slug"],
                         prov.slug)

    def test_rattrapage_notes_privees_et_lecture_du_jour(self):
        from fidele.models import BibleVersion
        BibleVersion.objects.filter(code="KJV").update(publiee=True)
        api = self.jwt(self.awa)
        self.assertEqual(api.post(reverse("spiritualite:inscription", args=[self.priere.slug]),
                                  {"version": "NIV"}, format="json").status_code, 400)  # édition non publiée
        api.post(reverse("spiritualite:inscription", args=[self.priere.slug]),
                 {"debut": str(timezone.localdate() - timedelta(days=4)), "version": "KJV"}, format="json")
        api.post(reverse("spiritualite:jour-lu", args=[self.priere.slug, 1]))
        du_jour = api.get(reverse("spiritualite:aujourdhui")).json()
        self.assertEqual((du_jour[0]["numero"], du_jour[0]["version"], du_jour[0]["retard"]), (5, "KJV", 4))
        r = api.post(reverse("spiritualite:rattraper", args=[self.priere.slug])).json()
        self.assertEqual((r["jour_calendrier"], r["retard"]), (2, 1))  # seule la lecture du jour reste à faire
        note = reverse("spiritualite:jour-note", args=[self.priere.slug, 2])
        api.put(note, {"texte": "Demander, chercher, frapper."}, format="json")
        self.assertEqual(api.get(note).json()["texte"], "Demander, chercher, frapper.")
        autre = self.membre()
        self.assertEqual(self.jwt(autre).get(note).status_code, 404)
        d = self.session(self.editeur).get(reverse("console:plan-statistiques", args=[self.priere.pk])).json()
        self.assertEqual((d["inscrits"], d["lectures_par_jour"][0]["lectures"]), (1, 1))
        self.assertNotIn("Demander, chercher", json.dumps(d))
        self.assertNotIn(self.awa.first_name, json.dumps(d))

    @mock.patch(PUSH, return_value=(1, 0))
    def test_lecture_collective_invitations_discussions(self, push):
        api = self.jwt(self.awa)
        r = api.post(reverse("spiritualite:groupes"), {"plan": self.priere.slug, "nom": "Cellule Cocody",
                                                        "debut": str(timezone.localdate() - timedelta(days=1))},
                     format="json")
        self.assertEqual(r.status_code, 201, r.content)
        g = r.json()
        bintou, intrus = self.membre(), self.membre()
        bintou.email = "bintou@exemple.ci"
        bintou.save()
        with self.captureOnCommitCallbacks(execute=True):
            rep = api.post(reverse("spiritualite:groupe-inviter", args=[g["id"]]), {"email": "BINTOU@exemple.ci"},
                           format="json")
        self.assertEqual(rep.status_code, 202)
        self.assertEqual(api.post(reverse("spiritualite:groupe-inviter", args=[g["id"]]), {"email": "personne@x.ci"},
                                  format="json").status_code, 202)  # aucune énumération
        self.assertEqual(push.call_args.kwargs["type"], "PARCOURS_GROUPE")
        invitations = self.jwt(bintou).get(reverse("spiritualite:groupes")).json()
        self.assertEqual((invitations[0]["statut"], "code" in invitations[0]), ("invite", False))
        self.assertEqual(self.jwt(bintou).get(reverse("spiritualite:groupe", args=[g["id"]])).status_code, 404)
        self.jwt(bintou).post(reverse("spiritualite:groupe-reponse", args=[g["id"]]), {"accepter": True}, format="json")
        insc = InscriptionPlan.objects.get(user=bintou, plan=self.priere)
        self.assertEqual((insc.groupe_id, insc.debut), (g["id"], GroupeLecture.objects.get(pk=g["id"]).debut))
        self.jwt(bintou).post(reverse("spiritualite:jour-lu", args=[self.priere.slug, 1]))
        # isolation : un non-membre ne voit rien ; rejoindre par code
        self.assertEqual(self.jwt(intrus).get(reverse("spiritualite:groupe", args=[g["id"]])).status_code, 404)
        self.assertEqual(self.jwt(intrus).post(reverse("spiritualite:groupe-messages", args=[g["id"]]), {"texte": "x"},
                                               format="json").status_code, 404)
        # discussions : spam refusé, modération par l'animateur
        msgs = reverse("spiritualite:groupe-messages", args=[g["id"]])
        self.assertEqual(self.jwt(bintou).post(msgs, {"texte": "Super montre rolex replica"}, format="json").status_code, 400)
        d = self.jwt(bintou).post(msgs, {"texte": "Le Notre Père m'a touchée.", "numero": 1}, format="json").json()
        mid = d["messages"][-1]["id"]
        self.assertEqual(self.jwt(self.awa).delete(reverse("spiritualite:groupe-message", args=[g["id"], mid])).status_code, 204)
        vue_membre = self.jwt(bintou).get(reverse("spiritualite:groupe", args=[g["id"]])).json()
        self.assertEqual(vue_membre["messages"], [])
        vue = api.get(reverse("spiritualite:groupe", args=[g["id"]])).json()
        self.assertTrue(vue["messages"][0]["masque"])
        # progression agrégée seulement
        self.assertEqual(vue["progression"][0], {"numero": 1, "lecteurs": 1})
        self.assertNotIn(bintou.first_name, json.dumps(vue["progression"]))
        self.assertEqual(self.jwt(intrus).post(reverse("spiritualite:groupe-rejoindre"), {"code": g["code"]},
                                               format="json").status_code, 200)
        self.assertEqual(MembreGroupeLecture.objects.filter(groupe_id=g["id"], statut="membre").count(), 3)
        # le rattrapage individuel ne s'applique pas à une lecture commune
        self.assertEqual(self.jwt(bintou).post(reverse("spiritualite:rattraper", args=[self.priere.slug])).status_code, 400)
        self.assertEqual(JourLu.objects.filter(inscription__groupe_id=g["id"]).count(), 1)

    def test_catalogue_console_portee_nationale(self):
        local = self.membre(role="admin_local")
        self.assertEqual(self.session(local).post(reverse("console:plans-catalogue")).status_code, 403)
        r = self.session(self.editeur).get(reverse("console:plans-catalogue")).json()
        self.assertEqual(len(r), len(PLANS))
        self.assertTrue(next(x for x in r if x["code"] == "priere")["importe"])
        self.assertEqual(self.session(self.editeur).post(reverse("console:plans-catalogue")).status_code, 200)

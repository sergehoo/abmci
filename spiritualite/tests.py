"""Lot 06, vague 2 : parcours spirituel (plans générés depuis la Bible, suivi privé, rappels), journal privé
(isolation, export), salons de prière (lien réservé aux inscrits), programme et attestations des événements."""
import json
import shutil
import tempfile
from datetime import time, timedelta
from unittest import mock

from django.contrib import admin
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from event.attestations import code_attestation
from event.models import Evenement, ParticipationEvenement, ProgrammeItem
from fidele.models import BibleVerse, BibleVersion
from rbac.models import AccessRole, FeatureFlag, RoleAssignment

from .models import InscriptionPlan, InscriptionSalon, JourPlan, NoteJournal, PlanLecture, SalonPriere
from .tasks import envoyer_rappels

MEDIA = tempfile.mkdtemp(prefix="abmci-spiritualite-")
PUSH = "abmci.services.notifications.push_inapp_notification"


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


@override_settings(MEDIA_ROOT=MEDIA)
class Base(TestCase):
    def setUp(self):
        FeatureFlag.objects.filter(code__in=["parcours", "journal", "salons_priere", "portail"]).update(enabled=True)
        self.cocody, self.yop = make_eglise("ABMCI Cocody"), make_eglise("ABMCI Yopougon")
        self.n = 0
        self.awa = self.membre()

    def membre(self, eglise="cocody", role=None):
        self.n += 1
        u = make_user(f"s{self.n}")
        u.first_name, u.last_name = f"Prenom{self.n}", "Koné"
        u.save()
        f = fidele_of(u)
        f.eglise = {"cocody": self.cocody, "yop": self.yop}[eglise]
        f.save()
        if role:
            RoleAssignment.objects.create(user=u, role=AccessRole.objects.get(code=role),
                                          eglise=None if role == "admin_national" else f.eglise)
        return u.__class__.objects.get(pk=u.pk)

    def jwt(self, u):
        c = APIClient()
        c.force_authenticate(u)
        return c

    def session(self, u):
        c = APIClient()
        c.force_login(u)
        return c

    def bible(self):
        v, _ = BibleVersion.objects.update_or_create(code="LSG", defaults={"name": "Louis Segond", "total_verses": 7})
        for livre, chapitres in (("Matthieu", 3), ("Marc", 2)):
            for ch in range(1, chapitres + 1):
                BibleVerse.objects.create(version=v, book=livre, chapter=ch, verse=1, text=f"{livre} {ch}:1")

    def plan(self, publie=True, eglise=None):
        p = PlanLecture.objects.create(titre="Les Évangiles", publie=publie, eglise=eglise)
        for i, (livre, ch) in enumerate([("Matthieu", 1), ("Matthieu", 2), ("Marc", 1)], 1):
            JourPlan.objects.create(plan=p, numero=i, lectures=[{"livre": livre, "debut": ch, "fin": ch}],
                                    meditation="Méditer" if i == 1 else "")
        return p


class PlansConsoleTests(Base):
    def test_generation_depuis_la_bible_et_portee(self):
        self.bible()
        national = self.membre(role="admin_national")
        r = self.session(national).post(reverse("console:plans"), {"titre": "Évangiles en 3 jours",
                                                                   "livres": ["Matthieu", "Marc"],
                                                                   "chapitres_par_jour": 2, "publie": True},
                                        format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual([j["libelle"] for j in r.json()["programme"]], ["Matthieu 1-2", "Matthieu 3", "Marc 1-2"])
        r = self.session(national).post(reverse("console:plans"), {"titre": "X", "livres": ["Inconnu"]}, format="json")
        self.assertEqual(r.status_code, 400)
        local = self.membre(role="admin_local")
        self.assertEqual(self.session(local).post(reverse("console:plans"), {"titre": "National", "livres": ["Marc"]},
                                                  format="json").status_code, 403)

    def test_console_ne_voit_que_le_nombre_d_inscrits(self):
        p = self.plan()
        InscriptionPlan.objects.create(user=self.awa, plan=p, debut=timezone.localdate())
        d = self.session(self.membre(role="admin_national")).get(reverse("console:plan", args=[p.pk])).json()
        self.assertEqual(d["inscrits"], 1)
        self.assertNotIn(self.awa.first_name, json.dumps(d))


class ParcoursTests(Base):
    def test_inscription_progression_privee(self):
        p = self.plan()
        self.plan(publie=False)
        c = self.jwt(self.awa)
        self.assertEqual([x["titre"] for x in c.get(reverse("spiritualite:plans")).json()], ["Les Évangiles"])
        debut = timezone.localdate() - timedelta(days=1)  # 2e jour du calendrier
        r = c.post(reverse("spiritualite:inscription", args=[p.slug]), {"debut": debut.isoformat(), "heure_rappel": "06:30"},
                   format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((r.json()["jour_calendrier"], r.json()["retard"]), (2, 2))
        c.post(reverse("spiritualite:jour-lu", args=[p.slug, 1]))
        suivi = c.get(reverse("spiritualite:mon-parcours")).json()[0]
        self.assertEqual((suivi["lus"], suivi["retard"], suivi["du_jour"]["libelle"]), (1, 1, "Matthieu 2"))
        self.assertEqual(c.delete(reverse("spiritualite:jour-lu", args=[p.slug, 1])).json()["lus"], 0)
        # Un autre membre ne voit rien de cette progression
        self.assertEqual(self.jwt(self.membre()).get(reverse("spiritualite:mon-parcours")).json(), [])
        c.delete(reverse("spiritualite:inscription", args=[p.slug]))
        self.assertFalse(InscriptionPlan.objects.exists())

    def test_plan_d_une_autre_assemblee_invisible(self):
        p = self.plan(eglise=self.yop)
        self.assertEqual(self.jwt(self.awa).get(reverse("spiritualite:plan", args=[p.slug])).status_code, 404)

    def test_rappel_quotidien_une_fois_et_pas_si_deja_lu(self):
        p = self.plan()
        insc = InscriptionPlan.objects.create(user=self.awa, plan=p, debut=timezone.localdate(), heure_rappel=time(0, 0))
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(envoyer_rappels(), 1)
            self.assertEqual(envoyer_rappels(), 0)
        self.assertEqual(push.call_args.kwargs["body"], "Matthieu 1")
        InscriptionPlan.objects.filter(pk=insc.pk).update(dernier_rappel=None)
        insc.jours_lus.create(numero=1)
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(envoyer_rappels(), 0)
        push.assert_not_called()

    def test_portail_en_session_et_flag(self):
        self.plan()
        self.assertEqual(len(self.session(self.awa).get(reverse("portail:parcours-plans")).json()), 1)
        FeatureFlag.objects.filter(code="parcours").update(enabled=False)
        self.assertEqual(self.jwt(self.awa).get(reverse("spiritualite:plans")).status_code, 403)


class JournalTests(Base):
    def test_notes_strictement_privees(self):
        c = self.jwt(self.awa)
        r = c.post(reverse("spiritualite:journal"), {"titre": "Matin", "texte": "Seigneur, merci", "references": "Psaume 23"},
                   format="json")
        self.assertEqual(r.status_code, 201)
        nid = r.json()["id"]
        intrus = self.jwt(self.membre())
        self.assertEqual(intrus.get(reverse("spiritualite:note", args=[nid])).status_code, 404)
        self.assertEqual(intrus.get(reverse("spiritualite:journal")).json()["count"], 0)
        self.assertNotIn(NoteJournal, admin.site._registry)  # jamais exposé dans l'administration Django
        c.patch(reverse("spiritualite:note", args=[nid]), {"favori": True}, format="json")
        self.assertEqual(c.get(reverse("spiritualite:journal"), {"favoris": "1", "q": "merci"}).json()["count"], 1)

    def test_export_personnel(self):
        c = self.jwt(self.awa)
        c.post(reverse("spiritualite:journal"), {"texte": "Prière du soir"}, format="json")
        r = c.get(reverse("spiritualite:journal-export"), {"export": "texte"})
        self.assertIn("Prière du soir", r.content.decode())
        self.assertIn("attachment", r["Content-Disposition"])
        data = json.loads(c.get(reverse("spiritualite:journal-export")).content)
        self.assertEqual(data[0]["texte"], "Prière du soir")


class SalonsTests(Base):
    def salon(self, minutes, **champs):
        return SalonPriere.objects.create(**{"titre": "Intercession pour la nation", "debut": timezone.now() + timedelta(minutes=minutes),
                                             "duree_minutes": 60, "lien_audio": "https://meet.jit.si/abmci-intercession", **champs})

    def test_lien_reserve_aux_inscrits_et_peu_avant(self):
        loin, proche = self.salon(180), self.salon(10)
        self.salon(10, visibilite="assemblee", eglise=self.yop)  # autre assemblée : invisible
        c = self.jwt(self.awa)
        liste = {s["id"]: s for s in c.get(reverse("spiritualite:salons")).json()}
        self.assertEqual(set(liste), {loin.pk, proche.pk})
        self.assertIsNone(liste[proche.pk]["lien"])  # pas inscrit
        c.post(reverse("spiritualite:salon-inscription", args=[proche.pk]))
        c.post(reverse("spiritualite:salon-inscription", args=[loin.pk]))
        liste = {s["id"]: s for s in c.get(reverse("spiritualite:salons")).json()}
        self.assertEqual(liste[proche.pk]["lien"], "https://meet.jit.si/abmci-intercession")
        self.assertIsNone(liste[loin.pk]["lien"])  # trop tôt
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(envoyer_rappels(), 1)
        self.assertEqual(push.call_args.args[0], {self.awa.pk})
        self.assertTrue(InscriptionSalon.objects.get(salon=proche).rappel_envoye)

    def test_console_programmation_hebdomadaire(self):
        admin_local = self.membre(role="admin_local")
        debut = timezone.now() + timedelta(days=1)
        r = self.session(admin_local).post(reverse("console:salons"), {
            "titre": "Veillée", "eglise": self.cocody.pk, "visibilite": "assemblee", "debut": debut.isoformat(),
            "lien_audio": "https://meet.jit.si/veillee", "moderateurs": [self.awa.pk], "repetition_semaines": 3},
            format="json")
        self.assertEqual(r.json(), {"crees": 4})
        self.assertEqual(SalonPriere.objects.values("serie").distinct().count(), 1)
        r = self.session(admin_local).post(reverse("console:salons"), {
            "titre": "X", "debut": debut.isoformat(), "lien_audio": "http://non-securise.org"}, format="json")
        self.assertEqual(r.status_code, 400)


class EvenementsIntelligentsTests(Base):
    def evenement(self, heures=-3):
        debut = timezone.now() + timedelta(hours=heures)
        return Evenement.objects.create(titre="Conférence jeunesse", eglise=self.cocody, lieu="Temple", description="",
                                        date_debut=debut, date_fin=debut + timedelta(hours=2), public=True)

    def test_programme_console_et_portail(self):
        e = self.evenement(heures=48)
        sec = self.membre(role="secretaire")
        r = self.session(sec).post(reverse("console:programme", args=[e.pk]), {
            "debut": e.date_debut.isoformat(), "titre": "Louange", "intervenant": "Chorale Béthel", "lieu": "Nef"},
            format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.client.get(reverse("portail:evenement", args=[e.code])).json()["programme"][0]["intervenant"],
                         "Chorale Béthel")
        self.assertEqual(len(self.jwt(self.awa).get(reverse("evenements:programme", args=[e.code])).json()), 1)

    def test_attestation_verifiable_seulement_si_present_et_termine(self):
        e = self.evenement()
        p = ParticipationEvenement.objects.create(fidele=fidele_of(self.awa), evenement=e, qr_code_scanned=False)
        c = self.jwt(self.awa)
        self.assertEqual(c.get(reverse("evenements:attestation", args=[e.code])).status_code, 404)
        ParticipationEvenement.objects.filter(pk=p.pk).update(qr_code_scanned=True)
        r = c.get(reverse("evenements:attestation", args=[e.code]))
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "application/pdf"))
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertEqual([a["titre"] for a in c.get(reverse("evenements:attestations")).json()], ["Conférence jeunesse"])
        code = code_attestation(p)
        page = self.client.get(f"/attestations/{code}")
        self.assertContains(page, "Attestation authentique")
        self.assertEqual(page["X-Robots-Tag"], "noindex, nofollow")
        self.assertEqual(self.client.get(f"/attestations/{code}x").status_code, 404)  # signature altérée
        ParticipationEvenement.objects.filter(pk=p.pk).update(qr_code_scanned=False)  # présence retirée
        self.assertEqual(self.client.get(f"/attestations/{code}").status_code, 404)

    def test_attestation_console_et_portail(self):
        e = self.evenement()
        p = ParticipationEvenement.objects.create(fidele=fidele_of(self.awa), evenement=e, qr_code_scanned=True)
        sec = self.membre(role="secretaire")
        r = self.session(sec).get(reverse("console:attestation", args=[e.pk, p.pk]))
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertEqual(self.session(self.awa).get(reverse("portail:attestation", args=[e.code]))["Content-Type"],
                         "application/pdf")
        ProgrammeItem.objects.create(evenement=e, debut=e.date_debut, titre="Accueil")

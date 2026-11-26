"""Lot 02, vague 2 : événements, formations, prières (modération), Eden et rapports."""
import shutil
import tempfile
from datetime import date, timedelta
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from eden.models import Fiancailles
from event.models import Evenement, ParticipationEvenement
from fidele.models import Donation, DonationCategory, PrayerComment, PrayerRequest, TransferHistory
from formation.models import Formation, FormationInscription, FormationModule, FormationSession
from rbac.models import AccessRole, RoleAssignment

MEDIA = tempfile.mkdtemp(prefix="abmci-test-media-")


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


def membre(username, eglise, prenom=None):
    u = make_user(username)
    u.first_name, u.last_name = prenom or username.title(), "Test"
    u.save()
    f = fidele_of(u)
    f.eglise = eglise
    f.save()
    return f


@override_settings(MEDIA_ROOT=MEDIA)
class Base(TestCase):
    def setUp(self):
        envoi = mock.patch("fidele.signals.send_to_topic")  # aucune notification Firebase en test
        envoi.start()
        self.addCleanup(envoi.stop)
        self.a, self.b = make_eglise("Cocody"), make_eglise("Yopougon")
        self.fa, self.fb = membre("awa", self.a, "Awa"), membre("paul", self.b, "Paul")
        self.api = APIClient()
        self.n = 0

    def connecter(self, code=None, eglise=None, staff=False):
        self.n += 1
        u = make_user(f"op{self.n}", staff=staff)
        if code:
            RoleAssignment.objects.create(user=u, role=AccessRole.objects.get(code=code), eglise=eglise)
        self.api.force_login(u)
        return u

    def evenement(self, eglise, jours=3, **kw):
        debut = timezone.now() + timedelta(days=jours)
        return Evenement.objects.create(titre=kw.pop("titre", "Culte"), lieu="Temple", description="d", eglise=eglise,
                                        date_debut=debut, date_fin=debut + timedelta(hours=2), **kw)


class EvenementsTests(Base):
    def test_agenda_cloisonne_et_calendrier(self):
        self.evenement(self.a, titre="Culte A")
        self.evenement(self.b, titre="Culte B")
        self.evenement(self.a, jours=-10, titre="Ancien A")
        self.connecter("secretaire", self.a)
        r = self.api.get(reverse("console:evenements")).json()
        self.assertEqual([e["titre"] for e in r["results"]], ["Culte A"])
        passes = self.api.get(reverse("console:evenements"), {"periode": "passes"}).json()
        self.assertEqual([e["titre"] for e in passes["results"]], ["Ancien A"])
        j = timezone.localdate()
        cal = self.api.get(reverse("console:evenements"), {"periode": "tous", "debut": j - timedelta(days=20),
                                                           "fin": j + timedelta(days=20)}).json()
        self.assertEqual(sorted(e["titre"] for e in cal), ["Ancien A", "Culte A"])
        self.assertEqual(self.api.get(reverse("console:evenements"), {"debut": j, "fin": j + timedelta(days=90)})
                         .status_code, 400)

    @mock.patch("console.evenements.planifier_occurrences")
    def test_creation_recurrente_modification_suppression(self, planifier):
        self.connecter("secretaire", self.a)
        debut = timezone.now() + timedelta(days=1)
        data = {"titre": "Culte du dimanche", "eglise": self.a.pk, "lieu": "Temple", "date_debut": debut.isoformat(),
                "date_fin": (debut + timedelta(hours=2)).isoformat(), "is_recurrent": True,
                "recurrence_rule": "weekly:su", "end_recurrence": (debut + timedelta(days=60)).isoformat()}
        self.assertEqual(self.api.post(reverse("console:evenements"), dict(data, eglise=self.b.pk),
                                       format="json").status_code, 403)
        self.assertEqual(self.api.post(reverse("console:evenements"), dict(data, recurrence_rule="CHAQUE:XX"),
                                       format="json").status_code, 400)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.api.post(reverse("console:evenements"), data, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        ev = Evenement.objects.get(pk=r.json()["id"])
        self.assertEqual((ev.recurrence_rule, bool(ev.qr_code)), ("WEEKLY:SU", True))
        planifier.assert_called_once()
        url = reverse("console:evenement", args=[ev.pk])
        self.assertEqual(self.api.patch(url, {"lieu": "Salle B"}, format="json").json()["lieu"], "Salle B")
        self.assertEqual(self.api.patch(url, {"eglise": self.b.pk}, format="json").status_code, 403)
        fin_avant = (ev.date_debut - timedelta(hours=1)).isoformat()
        self.assertEqual(self.api.patch(url, {"date_fin": fin_avant}, format="json").status_code, 400)
        self.connecter("pasteur", self.a)  # consultation seule
        self.assertEqual(self.api.delete(url).status_code, 403)
        self.connecter("secretaire", self.a)
        self.assertEqual(self.api.delete(url).status_code, 204)

    def test_participants_presences_export(self):
        ev = self.evenement(self.a)
        self.connecter("secretaire", self.a)
        url = reverse("console:participants", args=[ev.pk])
        self.assertEqual(self.api.post(url, {"fidele": self.fa.pk}, format="json").status_code, 201)
        self.assertEqual(self.api.post(url, {"fidele": self.fa.pk}, format="json").status_code, 200)  # idempotent
        self.assertEqual(self.api.post(url, {"fidele": self.fb.pk}, format="json").status_code, 404)  # hors périmètre
        p = ParticipationEvenement.objects.get(evenement=ev, fidele=self.fa)
        r = self.api.patch(reverse("console:participant", args=[ev.pk, p.pk]), {"present": True}, format="json")
        self.assertTrue(r.json()["present"])
        liste = self.api.get(url).json()
        self.assertEqual((liste["count"], liste["results"][0]["present"]), (1, True))
        detail = self.api.get(reverse("console:evenement", args=[ev.pk])).json()
        self.assertEqual(detail["presents"], 1)
        sans_qr = Evenement.objects.bulk_create([Evenement(titre="Occurrence", lieu="T", description="d", eglise=self.a,
                                                           date_debut=ev.date_debut, date_fin=ev.date_fin)])[0]
        self.assertTrue(self.api.get(reverse("console:evenement", args=[sans_qr.pk])).json()["qr_code"])  # à la demande
        csv = self.api.get(url, {"export": "csv"})
        self.assertIn("Awa Test", csv.content.decode("utf-8-sig"))
        self.connecter("pasteur", self.a)  # evenements.view sans export
        self.assertEqual(self.api.get(url, {"export": "csv"}).status_code, 403)


class FormationsTests(Base):
    def test_catalogue_national_et_inscriptions_cloisonnees(self):
        self.connecter("secretaire", self.a)
        self.assertEqual(self.api.post(reverse("console:formations"), {"nom": "Baptême"}, format="json").status_code, 403)
        self.connecter("admin_national")
        r = self.api.post(reverse("console:formations"), {"nom": "Préparation au baptême", "theme": "bapteme"},
                          format="json")
        self.assertEqual(r.status_code, 201, r.content)
        f = Formation.objects.get(pk=r.json()["id"])
        r = self.api.post(reverse("console:sessions", args=[f.pk]), {"nom": "Promo 1", "date_debut": "2026-12-01",
                                                                    "capacite_max": 1}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        session = FormationSession.objects.get(pk=r.json()["id"])
        module = FormationModule.objects.create(session=session, ordre=1, titre="Fondements")
        FormationInscription.objects.create(session=session, fidele=self.fb)  # Yopougon

        self.connecter("secretaire", self.a)
        detail = self.api.get(reverse("console:session", args=[session.pk])).json()
        self.assertEqual(detail["inscriptions"], [])  # l'inscrit de Yopougon n'est pas visible
        self.assertEqual(self.api.post(reverse("console:session-inscriptions", args=[session.pk]),
                                       {"fidele": self.fa.pk}, format="json").status_code, 409)  # complète
        session.capacite_max = 5
        session.save()
        self.assertEqual(self.api.post(reverse("console:session-inscriptions", args=[session.pk]),
                                       {"fidele": self.fa.pk}, format="json").status_code, 201)
        self.assertEqual(self.api.post(reverse("console:session-inscriptions", args=[session.pk]),
                                       {"fidele": self.fa.pk}, format="json").status_code, 400)  # doublon
        ins = FormationInscription.objects.get(fidele=self.fa)
        self.assertEqual(self.api.patch(reverse("console:inscription", args=[ins.pk]), {"note_finale": 25},
                                        format="json").status_code, 400)
        self.assertEqual(self.api.patch(reverse("console:inscription", args=[ins.pk]),
                                        {"note_finale": 16, "statut": "diplome"}, format="json").status_code, 200)
        r = self.api.put(reverse("console:presences", args=[session.pk, module.pk]), {"presents": [ins.pk]},
                         format="json")
        self.assertEqual(r.json()["mis_a_jour"], 1)  # seul l'inscrit de son assemblée
        detail = self.api.get(reverse("console:session", args=[session.pk])).json()
        self.assertEqual((detail["inscriptions"][0]["taux_presence"], detail["inscriptions"][0]["note_finale"]), (100, 16))
        liste = self.api.get(reverse("console:formations")).json()
        self.assertEqual(liste["results"][0]["inscrits"], 1)  # inscrits de son périmètre


class PrieresTests(Base):
    def test_moderation_reversible_et_effet_mobile(self):
        auteur = self.fa.user
        anonyme = PrayerRequest.objects.create(user=auteur, title="Santé", content="…", is_anonymous=True)
        p = PrayerRequest.objects.create(user=auteur, title="Travail", content="…")
        PrayerRequest.objects.create(user=self.fb.user, title="Yopougon", content="…")
        com = PrayerComment.objects.create(prayer=p, user=self.fb.user, content="Spam")

        self.connecter("admin_local", self.a)  # pas d'accès pastoral
        self.assertEqual(self.api.get(reverse("console:prieres")).status_code, 403)
        self.connecter("pasteur", self.a)
        r = self.api.get(reverse("console:prieres")).json()
        self.assertEqual(sorted(x["titre"] for x in r["results"]), ["Santé", "Travail"])
        self.assertIsNone(next(x for x in r["results"] if x["titre"] == "Santé")["auteur"])  # anonymat préservé
        url = reverse("console:priere", args=[p.pk])
        self.assertEqual(self.api.patch(url, {"masque": True}, format="json").status_code, 400)  # motif requis
        self.assertTrue(self.api.patch(url, {"masque": True, "motif": "Données personnelles"}, format="json")
                        .json()["masque"])
        self.assertEqual(self.api.patch(reverse("console:commentaire", args=[p.pk, com.pk]),
                                        {"masque": True, "motif": "Publicité"}, format="json").status_code, 200)

        mobile = APIClient()
        mobile.force_authenticate(self.fb.user)  # un autre fidèle
        titres = [x["title"] for x in mobile.get("/api/prayer-requests/").json().get("results", [])]
        self.assertNotIn("Travail", titres)
        mobile.force_authenticate(auteur)  # l'auteur voit encore sa demande
        titres = [x["title"] for x in mobile.get("/api/prayer-requests/").json().get("results", [])]
        self.assertIn("Travail", titres)
        commentaires = mobile.get(f"/api/prayer-requests/{p.pk}/comments/").json()
        self.assertEqual(commentaires, [])  # commentaire masqué
        self.assertFalse(self.api.patch(url, {"masque": False}, format="json").json()["masque"])  # rétabli
        self.assertIsNotNone(anonyme.pk)


class EdenTests(Base):
    def test_fiancailles_cloisonnees(self):
        homme = membre("jean", self.a, "Jean")
        Fiancailles.objects.create(homme=self.fb, femme=membre("ruth", self.b, "Ruth"), date_demande=date(2026, 9, 1),
                                   date_ceremonie=date(2027, 1, 10), lieu_ceremonie="Yopougon")
        self.connecter("pasteur", self.a)
        self.assertEqual(self.api.get(reverse("console:fiancailles")).json()["results"], [])
        data = {"homme": homme.pk, "femme": self.fa.pk, "date_demande": "2026-11-01", "date_ceremonie": "2027-02-14",
                "lieu_ceremonie": "Cocody"}
        r = self.api.post(reverse("console:fiancailles"), data, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.api.post(reverse("console:fiancailles"), dict(data, femme=self.fb.pk),
                                       format="json").status_code, 400)  # hors périmètre... (Paul est à Yopougon)
        url = reverse("console:fiancailles-detail", args=[r.json()["id"]])
        self.assertEqual(self.api.patch(url, {"sessions_terminees": 5}, format="json").status_code, 400)
        self.assertEqual(self.api.patch(url, {"sessions_terminees": 2, "statut": "En cours"}, format="json")
                         .json()["sessions_terminees"], 2)


class RapportsTests(Base):
    def test_rapport_par_assemblee_et_droits(self):
        self.evenement(self.a, jours=0)
        cat = DonationCategory.objects.create(code="dime", name="Dîme")
        Donation.objects.create(user=self.fa.user, category=cat, amount=5000, reference="r1", status="success",
                                paid_at=timezone.now())
        TransferHistory.objects.create(fidele=self.fb, ancienne_eglise=self.a, nouvelle_eglise=self.b, motif="x")
        self.connecter("admin_national")
        r = self.api.get(reverse("console:rapport-assemblees")).json()
        lignes = {l["eglise"]["name"]: l for l in r["lignes"]}
        self.assertEqual((lignes["Cocody"]["nouveaux"], lignes["Cocody"]["transferts_sortants"]), (1, 1))
        self.assertEqual(lignes["Cocody"]["dons"], 5000)
        self.assertEqual(r["totaux"]["nouveaux"], 2)
        self.assertNotIn("prieres", [c["code"] for c in r["colonnes"]])  # pas de droit pastoral
        csv = self.api.get(reverse("console:rapport-assemblees"), {"export": "csv"}).content.decode("utf-8-sig")
        self.assertIn("Total", csv)
        self.connecter("tresorier", self.a)
        r = self.api.get(reverse("console:rapport-assemblees")).json()
        self.assertEqual([c["code"] for c in r["colonnes"]], ["dons"])
        self.assertEqual([l["eglise"]["name"] for l in r["lignes"]], ["Cocody"])
        self.assertEqual(self.api.get(reverse("console:rapport-assemblees"), {"debut": "2026-01-01", "fin": "2025-01-01"})
                         .status_code, 400)


class ParametresMobileTests(TestCase):
    def test_config_publique_et_gestion(self):
        api = APIClient()
        r = api.get(reverse("console:app-config"))
        self.assertEqual(r.status_code, 200)  # sans authentification
        self.assertEqual(r.json()["android"]["build_minimum"], 0)
        self.assertIn("max-age=300", r["Cache-Control"])
        u = make_user("sa")
        RoleAssignment.objects.create(user=u, role=AccessRole.objects.get(code="super_admin"))
        api.force_login(u)
        url = reverse("console:parametres-mobile")
        self.assertEqual(api.patch(url, {"build_minimum_android": 20, "build_recommande_android": 19},
                                   format="json").status_code, 400)  # recommandé < minimum
        self.assertEqual(api.patch(url, {"build_minimum_android": 18, "build_recommande_android": 20,
                                         "message_mise_a_jour": "Nouvelle version"}, format="json").status_code, 200)
        self.assertEqual(APIClient().get(reverse("console:app-config")).json()["android"]["build_recommande"], 20)
        api.force_login(make_user("nat_lecture"))
        self.assertEqual(api.get(url).status_code, 403)

"""Lot 06 : rendez-vous pastoral — disponibilités, réservation, confirmation, annulation, rappels,
confidentialité (aucun accès sans rôle pastoral) et portail."""
import shutil
import tempfile
from datetime import timedelta
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from rbac.models import AccessRole, FeatureFlag, RoleAssignment

from .models import Creneau, RendezVous
from .tasks import envoyer_rappels

MEDIA = tempfile.mkdtemp(prefix="abmci-pastorale-media-")
PUSH = "abmci.services.notifications.push_inapp_notification"


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


@override_settings(MEDIA_ROOT=MEDIA)
class Base(TestCase):
    def setUp(self):
        FeatureFlag.objects.filter(code__in=["rendez_vous", "portail"]).update(enabled=True)
        self.cocody, self.yop = make_eglise("ABMCI Cocody"), make_eglise("ABMCI Yopougon")
        self.n = 0
        self.pasteur = self.user("Pasteur", role="pasteur")
        self.membre = self.user("Awa")

    def user(self, prenom, eglise="cocody", role=None, role_eglise="defaut"):
        self.n += 1
        u = make_user(f"p{self.n}")
        u.first_name, u.last_name = prenom, "Koné"
        u.save()
        f = fidele_of(u)
        f.eglise = {"cocody": self.cocody, "yop": self.yop, None: None}[eglise]
        f.save()
        if role:
            RoleAssignment.objects.create(user=u, role=AccessRole.objects.get(code=role),
                                          eglise=f.eglise if role_eglise == "defaut" else role_eglise)
        return u.__class__.objects.get(pk=u.pk)

    def jwt(self, u):
        c = APIClient()
        c.force_authenticate(u)
        return c

    def session(self, u):
        c = APIClient()
        c.force_login(u)
        return c

    def creneau(self, heures=48, modes=("sur_place", "telephone"), pasteur=None, eglise=None):
        debut = timezone.now() + timedelta(hours=heures)
        return Creneau.objects.create(eglise=eglise or self.cocody, pasteur=pasteur or self.pasteur, debut=debut,
                                      fin=debut + timedelta(minutes=30), modes=list(modes), lieu="Bureau pastoral")


class DisponibilitesTests(Base):
    def test_creation_repetee_sans_chevauchement(self):
        debut = (timezone.now() + timedelta(days=2)).replace(microsecond=0)
        corps = {"eglise": self.cocody.pk, "debut": debut.isoformat(), "fin": (debut + timedelta(hours=1)).isoformat(),
                 "modes": ["sur_place", "visio"], "lieu": "Salle 2", "repetition_semaines": 2}
        r = self.session(self.pasteur).post(reverse("console:creneaux"), corps, format="json")
        self.assertEqual(r.json(), {"crees": 3, "ignores": 0})
        r = self.session(self.pasteur).post(reverse("console:creneaux"), corps, format="json")
        self.assertEqual(r.json(), {"crees": 0, "ignores": 3})

    def test_pas_de_creneau_hors_de_son_assemblee(self):
        debut = timezone.now() + timedelta(days=2)
        r = self.session(self.pasteur).post(reverse("console:creneaux"), {
            "eglise": self.yop.pk, "debut": debut.isoformat(), "fin": (debut + timedelta(hours=1)).isoformat(),
            "modes": ["sur_place"]}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_suppression_refusee_si_reserve(self):
        c = self.creneau()
        RendezVous.objects.create(demandeur=self.membre, eglise=self.cocody, creneau=c, pasteur=self.pasteur,
                                  debut=c.debut, fin=c.fin, statut="confirme")
        self.assertEqual(self.session(self.pasteur).delete(reverse("console:creneau", args=[c.pk])).status_code, 409)


class ReservationTests(Base):
    def test_reserver_un_creneau_confirme_et_previent_le_pasteur(self):
        c = self.creneau()
        self.creneau(heures=1)  # trop proche : non proposé
        libres = self.jwt(self.membre).get(reverse("pastorale:creneaux")).json()
        self.assertEqual([x["id"] for x in libres], [c.pk])
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = self.jwt(self.membre).post(reverse("pastorale:mes-rendez-vous"),
                                           {"creneau": c.pk, "motif": "conseil", "mode": "sur_place",
                                            "message": "Question sur mon couple"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((r.json()["statut"], r.json()["pasteur"]), ("confirme", "Pasteur Koné"))
        self.assertEqual(push.call_args.args[0], {self.pasteur.pk})
        self.assertNotIn("couple", str(push.call_args))  # jamais le motif détaillé dans une notification
        self.assertEqual(self.jwt(self.membre).get(reverse("pastorale:creneaux")).json(), [])

    def test_creneau_deja_pris_et_mode_non_propose(self):
        c = self.creneau(modes=("sur_place",))
        autre = self.user("Jean")
        self.jwt(self.membre).post(reverse("pastorale:mes-rendez-vous"), {"creneau": c.pk, "motif": "priere"}, format="json")
        r = self.jwt(autre).post(reverse("pastorale:mes-rendez-vous"), {"creneau": c.pk, "motif": "priere"}, format="json")
        self.assertEqual(r.status_code, 409)
        c2 = self.creneau(heures=72, modes=("sur_place",))
        r = self.jwt(autre).post(reverse("pastorale:mes-rendez-vous"), {"creneau": c2.pk, "motif": "priere",
                                                                       "mode": "visio"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_telephone_exige_un_numero(self):
        r = self.jwt(self.membre).post(reverse("pastorale:mes-rendez-vous"), {"motif": "ecoute", "mode": "telephone"},
                                       format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("telephone", r.json())

    def test_demande_libre_puis_confirmation_par_le_pasteur(self):
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = self.jwt(self.membre).post(reverse("pastorale:mes-rendez-vous"),
                                           {"motif": "deuil", "message": "Mon père est décédé"}, format="json")
        self.assertEqual(r.json()["statut"], "demande")
        self.assertIn(self.pasteur.pk, push.call_args.args[0])
        rdv = r.json()["id"]
        debut = timezone.now() + timedelta(days=1)
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = self.session(self.pasteur).post(reverse("console:rendez-vous-detail", args=[rdv]), {
                "action": "confirmer", "debut": debut.isoformat(), "fin": (debut + timedelta(hours=1)).isoformat(),
                "mode": "visio", "lien_visio": "https://meet.example.org/abc", "note": "À demain"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(push.call_args.args[0], {self.membre.pk})
        vu = self.jwt(self.membre).get(reverse("pastorale:mes-rendez-vous")).json()[0]
        self.assertEqual((vu["statut"], vu["lien_visio"], vu["note_pasteur"]),
                         ("confirme", "https://meet.example.org/abc", "À demain"))

    def test_annulation_par_le_membre(self):
        c = self.creneau()
        rdv = self.jwt(self.membre).post(reverse("pastorale:mes-rendez-vous"), {"creneau": c.pk, "motif": "priere"},
                                         format="json").json()["id"]
        r = self.jwt(self.membre).post(reverse("pastorale:annuler", args=[rdv]))
        self.assertEqual(r.json()["statut"], "annule")
        self.assertEqual(len(self.jwt(self.membre).get(reverse("pastorale:creneaux")).json()), 1)  # créneau libéré
        self.assertEqual(self.jwt(self.user("Jean")).post(reverse("pastorale:annuler", args=[rdv])).status_code, 404)

    def test_flag_et_assemblee_requis(self):
        self.assertEqual(self.jwt(self.user("Sans", eglise=None)).get(reverse("pastorale:creneaux")).status_code, 403)
        FeatureFlag.objects.filter(code="rendez_vous").update(enabled=False)
        self.assertEqual(self.jwt(self.membre).get(reverse("pastorale:creneaux")).status_code, 403)

    def test_portail_en_session(self):
        self.creneau()
        r = self.session(self.membre).get(reverse("portail:rdv-creneaux"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()), 1)
        self.assertTrue(self.session(self.membre).get(reverse("portail:session")).json()["membre"]["espaces"]["rendez_vous"])


class ConfidentialiteTests(Base):
    def setUp(self):
        super().setUp()
        self.rdv = RendezVous.objects.create(demandeur=self.membre, eglise=self.cocody, motif="famille",
                                             message="Violence conjugale", statut="demande")

    def test_roles_sans_acces_pastoral(self):
        for role in ("admin_national", "super_admin", "secretaire"):
            u = self.user(role, role=role, role_eglise=None if role in ("admin_national", "super_admin") else "defaut")
            self.assertEqual(self.session(u).get(reverse("console:rendez-vous")).status_code, 403, role)
            self.assertIn(self.session(u).get(reverse("console:rendez-vous-detail", args=[self.rdv.pk])).status_code,
                          (403, 404), role)

    def test_liste_sans_message_fiche_avec_message_tracee(self):
        liste = self.session(self.pasteur).get(reverse("console:rendez-vous"), {"vue": "demandes"}).json()
        self.assertEqual(liste["demandes"], 1)
        self.assertNotIn("Violence", str(liste))
        with self.assertLogs("console.audit", level="INFO") as journal:
            fiche = self.session(self.pasteur).get(reverse("console:rendez-vous-detail", args=[self.rdv.pk])).json()
        self.assertEqual(fiche["message"], "Violence conjugale")
        self.assertIn("consultation_rendez_vous", journal.output[0])
        self.assertNotIn("Violence", journal.output[0])

    def test_pasteur_d_une_autre_assemblee(self):
        autre = self.user("Autre", eglise="yop", role="pasteur")
        self.assertEqual(self.session(autre).get(reverse("console:rendez-vous-detail", args=[self.rdv.pk])).status_code, 404)


class RappelsTests(Base):
    def test_rappel_veille_puis_heure_une_seule_fois(self):
        debut = timezone.now() + timedelta(hours=23, minutes=30)
        r = RendezVous.objects.create(demandeur=self.membre, eglise=self.cocody, pasteur=self.pasteur, debut=debut,
                                      fin=debut + timedelta(hours=1), statut="confirme")
        with mock.patch(PUSH, return_value=(2, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(envoyer_rappels(), 1)
            self.assertEqual(envoyer_rappels(), 0)
        self.assertEqual(push.call_args.args[0], {self.membre.pk, self.pasteur.pk})
        RendezVous.objects.filter(pk=r.pk).update(debut=timezone.now() + timedelta(minutes=60))
        with mock.patch(PUSH, return_value=(2, 0)), self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(envoyer_rappels(), 1)

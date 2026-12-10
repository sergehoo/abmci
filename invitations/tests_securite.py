"""Compatibilité 1.13.0 et sécurité du pointage web : anciens QR, rejeu, lien d'un autre événement, pass révoqué,
force brute sur le code, QR dynamique exigé, concurrence (double pointage, réponses simultanées)."""
import threading
import time as horloge
from datetime import timedelta
from unittest import mock

from django.contrib.gis.geos import Point
from django.core import mail
from django.core.cache import cache
from django.db import connection
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from event import presence
from event.models import Evenement, ParticipationEvenement, ZonePresence
from fidele.models import Device

from . import liens, pointage, services
from .models import InviteExterne, Invitation, PresenceExterne
from .tests import Base, evenement, membre


class CompatibiliteTests(Base):
    def test_ancien_qr_code_seul_valable_apres_regeneration(self):
        ev = evenement(self.a, debut_dans=timedelta(minutes=5))
        ev.generate_and_save_qr_code()  # nouveau PNG : adresse /q/<code>
        ev.save()
        api = APIClient()
        api.force_authenticate(self.m1.user)
        self.assertEqual(api.post(f"/api/scan-qr/{ev.code}/").status_code, 201)  # affiche déjà imprimée (code seul)
        api.force_authenticate(self.m2.user)
        self.assertEqual(api.post(f"/api/scan-qr/https:/administration.abmci.com/q/{ev.code}/").status_code, 201)

    def test_ancien_format_du_qr_dynamique_accepte(self):
        ev = evenement(self.a, debut_dans=timedelta(minutes=5))
        pas = int(horloge.time() // presence.QR_PAS_S)
        ancien = f"ABMCI1:{ev.code}:{pas}:{presence._signature(ev.code, pas)}"
        self.assertEqual(presence.verifier_qr(ancien), ev.code)
        self.assertEqual(presence.verifier_qr(presence.qr_dynamique(ev)["contenu"]), ev.code)

    def test_appareil_1_13_sans_version_et_version_conservee(self):
        api = APIClient()
        api.force_authenticate(self.m1.user)
        self.assertEqual(api.post("/api/devices/", {"token": "jeton-ancien", "platform": "android"},
                                  format="json").status_code, 201)
        self.assertEqual(Device.objects.get(token="jeton-ancien").app_version, "")
        api.post("/api/devices/", {"token": "jeton-ancien", "platform": "android", "app_version": "1.14.0+32"},
                 format="json")
        api.post("/api/devices/", {"token": "jeton-ancien", "platform": "android"}, format="json")  # réenregistrement
        self.assertEqual(Device.objects.get(token="jeton-ancien").app_version, "1.14.0+32")


class SecuritePointageTests(Base):
    def setUp(self):
        super().setUp()
        self.ev = evenement(self.a, debut_dans=timedelta(minutes=5))
        self.x = InviteExterne.objects.create(email="paul@exemple.org", prenom="Paul")
        c = services.CampagneInvitation.objects.create(evenement=self.ev, titre="T", message="M")
        self.inv = Invitation.objects.create(campagne=c, evenement=self.ev, externe=self.x,
                                             envoyee_le=timezone.now())
        self.web = APIClient()
        self.url = f"/api/v2/presence-web/{self.ev.code}/"

    def test_qr_dynamique_exige_pour_le_pointage_web(self):
        ZonePresence.objects.create(evenement=self.ev, position=Point(-4.0, 5.3, srid=4326), qr_dynamique=True)
        jeton = liens.jeton(self.inv)
        r = self.web.post(self.url + "confirmer/", {"jeton": jeton}, format="json")  # QR fixe photographié
        self.assertEqual(r.json()["code"], "qr_dynamique")
        perime = presence.qr_dynamique(self.ev, instant=horloge.time() - 10 * presence.QR_PAS_S)["contenu"]
        self.assertEqual(self.web.post(self.url + "confirmer/", {"jeton": jeton, "qr": perime},
                                       format="json").json()["code"], "qr_dynamique")  # rejeu d'un ancien QR
        frais = presence.qr_dynamique(self.ev)["contenu"]
        self.assertEqual(self.web.post(self.url + "confirmer/", {"jeton": jeton, "qr": frais},
                                       format="json").status_code, 200)

    def test_lien_d_un_autre_evenement_pass_revoque_et_force_brute(self):
        autre = evenement(self.a, debut_dans=timedelta(minutes=5), titre="Autre")
        r = self.web.post(f"/api/v2/presence-web/{autre.code}/confirmer/", {"jeton": liens.jeton(self.inv)},
                          format="json")
        self.assertEqual(r.json()["code"], "autre_evenement")
        ancien_pass = liens.url_pass(self.inv)
        liens.revoquer(self.inv)
        with self.assertRaises(pointage.PointageRefuse):
            pointage.pointer_pass(self.ev, ancien_pass, self.resp)
        self.web.post(self.url + "code/", {"email": "paul@exemple.org"}, format="json")
        code = mail.outbox[-1].subject.rsplit(" ", 1)[-1]
        faux = "000000" if code != "000000" else "111111"
        codes = [self.web.post(self.url + "confirmer/", {"email": "paul@exemple.org", "code": faux},
                               format="json").json()["code"] for _ in range(6)]
        self.assertEqual(codes[:5], ["code_faux"] * 5)
        self.assertEqual(codes[5], "code_bloque")  # 5 essais, puis code invalidé
        r = self.web.post(self.url + "confirmer/", {"email": "paul@exemple.org", "code": code}, format="json")
        self.assertEqual(r.json()["code"], "code_expire")  # le bon code ne sert plus après le blocage
        self.assertFalse(PresenceExterne.objects.exists())

    def test_hors_fenetre_et_evenement_inconnu(self):
        Evenement.objects.filter(pk=self.ev.pk).update(date_debut=timezone.now() + timedelta(hours=3),
                                                       date_fin=timezone.now() + timedelta(hours=5))
        r = self.web.post(self.url + "confirmer/", {"jeton": liens.jeton(self.inv)}, format="json")
        self.assertEqual(r.json()["code"], "pas_ouvert")  # pointage à distance la veille impossible
        self.assertEqual(self.web.get("/api/v2/presence-web/EV0000000/").status_code, 404)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class ConcurrenceTests(TransactionTestCase):
    """Deux pointages ou deux réponses au même instant (deux agents, double toucher) : un seul effet."""

    def setUp(self):
        from abmci.factories import make_eglise
        cache.clear()
        self.a = make_eglise("Plateau")
        self.m = membre("koffi", self.a)
        self.ev = evenement(self.a, debut_dans=timedelta(minutes=5))
        self.x = InviteExterne.objects.create(email="ama@exemple.org", prenom="Ama")
        c = services.CampagneInvitation.objects.create(evenement=self.ev, titre="T", message="M")
        self.inv_x = Invitation.objects.create(campagne=c, evenement=self.ev, externe=self.x, envoyee_le=timezone.now())
        self.inv_m = Invitation.objects.create(campagne=c, evenement=self.ev, fidele=self.m, envoyee_le=timezone.now())

    def _en_meme_temps(self, fonction, n=4):
        depart, erreurs = threading.Barrier(n), []

        def tache():
            try:
                depart.wait()
                fonction()
            except Exception as e:  # noqa: BLE001
                erreurs.append(e)
            finally:
                connection.close()
        fils = [threading.Thread(target=tache) for _ in range(n)]
        for f in fils:
            f.start()
        for f in fils:
            f.join()
        return erreurs

    def test_double_pointage_simultane(self):
        with mock.patch("event.presence._envoyer_donnees", return_value=0):
            erreurs = self._en_meme_temps(lambda: pointage.marquer_present(self.ev, externe=self.x, invitation=self.inv_x,
                                                                          methode="pass"))
            erreurs += self._en_meme_temps(lambda: pointage.marquer_present(self.ev, fidele=self.m, methode="pass"))
        self.assertEqual(erreurs, [])
        self.assertEqual(PresenceExterne.objects.filter(evenement=self.ev).count(), 1)
        self.assertEqual(ParticipationEvenement.objects.filter(evenement=self.ev, fidele=self.m,
                                                               qr_code_scanned=True).count(), 1)

    def test_reponses_simultanees(self):
        erreurs = self._en_meme_temps(lambda: services.repondre(self.inv_m.pk, self.m.user, "acceptee"))
        self.assertEqual(erreurs, [])
        self.inv_m.refresh_from_db()
        self.assertEqual((self.inv_m.statut, self.inv_m.reponses), ("acceptee", 1))  # une seule réponse comptée
        self.assertEqual(ParticipationEvenement.objects.filter(evenement=self.ev, fidele=self.m).count(), 1)

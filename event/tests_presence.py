"""Présence intelligente : zones (24 h, assemblée, séries), consignes du serveur (ouverture, zone, précision GPS,
sortie/retour, refus, fin), événements simultanés, annonce du prochain événement dédupliquée, QR dynamique signé,
scan qui confirme et arrête les rappels, aucune validation sans QR, console (configuration, droits, supervision)."""
import time
from datetime import timedelta
from unittest import mock

from django.contrib.gis.geos import Point
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from event import presence
from event.models import AnnoncePresence, DetectionPresence, Evenement, ParticipationEvenement, ZonePresence
from rbac.models import AccessRole, RoleAssignment

LAT, LON = 5.3364, -4.0267  # Plateau (Abidjan)
LOIN = (5.3600, -4.0083)    # ≈ 3,2 km


def evenement(eglise, debut_dans_min=10, duree_min=120, **kw):
    debut = timezone.now() + timedelta(minutes=debut_dans_min)
    return Evenement.objects.create(titre=kw.pop("titre", "Culte"), lieu="Temple", description="d", eglise=eglise,
                                    date_debut=debut, date_fin=debut + timedelta(minutes=duree_min), **kw)


def zone(ev, **kw):
    return ZonePresence.objects.create(evenement=ev, position=Point(LON, LAT, srid=4326), **kw)


@mock.patch("event.presence._envoyer_donnees", return_value=1)
class PresenceTests(TestCase):
    def setUp(self):
        self.eglise = make_eglise("Plateau")
        self.eglise.location = Point(LON, LAT, srid=4326)
        self.eglise.save()
        self.user = make_user("fidele")
        self.fidele = fidele_of(self.user)
        self.fidele.eglise = self.eglise
        self.fidele.save()
        self.ev = evenement(self.eglise)
        self.zone = zone(self.ev)
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def signal(self, transition="entree", lat=LAT, lon=LON, precision=20, zone_id=None):
        return self.api.post("/api/v2/presence/signal/", {"zone": zone_id or f"ev-{self.ev.pk}", "transition": transition,
                                                          "latitude": lat, "longitude": lon, "precision": precision},
                             format="json").json()

    def test_zones_de_l_evenement_et_de_l_assemblee(self, _fcm):
        lointain = evenement(self.eglise, debut_dans_min=60 * 30)  # dans 30 h : hors horizon
        zone(lointain)
        sans_zone = evenement(self.eglise, titre="Sans zone")
        z = self.api.get("/api/v2/presence/zones/").json()["zones"]
        self.assertEqual([x["id"] for x in z], [f"ev-{self.ev.pk}", f"as-{self.eglise.pk}"])
        self.assertEqual((z[0]["rayon_m"], z[0]["rappels"], z[0]["intervalle_min"]), (150, [5, 10, 20], 15))
        self.assertAlmostEqual(z[0]["latitude"], LAT)
        self.assertNotIn(f"ev-{sans_zone.pk}", [x["id"] for x in z])

    def test_parcours_entree_rappels_sortie_retour_scan(self, fcm):
        r = self.signal("entree")
        self.assertEqual(r["action"], "notifier")
        self.assertEqual(r["rappels"][:4], [5, 10, 20, 35])  # 5, 10, 20 puis toutes les 15 min
        self.assertTrue(all(b - a == 15 for a, b in zip(r["rappels"][2:], r["rappels"][3:])))
        self.assertEqual(self.signal("entree")["action"], "maintenir")  # idempotent : pas de nouvelle notification
        self.assertEqual(self.signal("sortie")["action"], "suspendre")
        self.assertEqual(DetectionPresence.objects.get().etat, "hors_zone")
        self.assertEqual(self.signal("entree")["action"], "notifier")  # retour : reprise
        self.assertEqual(DetectionPresence.objects.get().entrees, 2)
        self.assertFalse(ParticipationEvenement.objects.filter(qr_code_scanned=True).exists())  # jamais par GPS
        with self.captureOnCommitCallbacks(execute=True):
            scan = self.api.post(f"/api/scan-qr/{self.ev.code}/")
        self.assertEqual(scan.status_code, 201)
        self.assertEqual(DetectionPresence.objects.get().etat, "confirmee")
        self.assertEqual(self.signal("entree"), {"zone": f"ev-{self.ev.pk}", "action": "stop", "raison": "confirmee"})
        donnees = fcm.call_args.args[1]
        self.assertEqual((fcm.call_args.args[0], donnees["action"], donnees["raison"]),
                         ([f"user_{self.user.pk}"], "stop", "confirmee"))
        self.assertNotIn(f"ev-{self.ev.pk}", [x["id"] for x in self.api.get("/api/v2/presence/zones/").json()["zones"]])

    def test_ouverture_zone_precision_refus_fin(self, _fcm):
        tard = evenement(self.eglise, debut_dans_min=120)
        zone(tard, ouverture_min=30)
        self.assertEqual(self.signal(zone_id=f"ev-{tard.pk}")["raison"], "pas_encore_ouvert")
        self.assertEqual(self.signal(lat=LOIN[0], lon=LOIN[1])["raison"], "hors_zone")
        self.assertEqual(self.signal(precision=900)["raison"], "precision")
        # Imprécision modérée : tolérée (bord de zone, précision 80 m)
        bord = self.signal(lat=LAT + 0.0019, lon=LON, precision=80)  # ≈ 210 m du centre, rayon 150 + 80
        self.assertEqual(bord["action"], "notifier")
        refus = self.api.post(f"/api/v2/presence/evenements/{self.ev.pk}/refus/").json()
        self.assertEqual(refus["action"], "stop")
        self.assertEqual(self.signal()["raison"], "refusee")
        fini = evenement(self.eglise, debut_dans_min=-200, duree_min=60)
        zone(fini)
        self.assertEqual(self.signal(zone_id=f"ev-{fini.pk}")["raison"], "terminee")
        self.zone.actif = False
        self.zone.save()
        autre = evenement(self.eglise)
        zone(autre, actif=False)
        self.assertEqual(self.signal(zone_id=f"ev-{autre.pk}")["raison"], "inactive")

    def test_evenements_simultanes_independants(self, _fcm):
        second = evenement(self.eglise, titre="Réunion de prière")
        zone(second, rayon_m=300)
        self.assertEqual(self.signal()["action"], "notifier")
        self.assertEqual(self.signal(zone_id=f"ev-{second.pk}")["action"], "notifier")
        self.api.post(f"/api/scan-qr/{self.ev.code}/")
        self.assertEqual(self.signal()["action"], "stop")
        self.assertEqual(self.signal(zone_id=f"ev-{second.pk}")["action"], "maintenir")  # l'autre continue

    def test_assemblee_evenement_ouvert_sinon_prochain_annonce_une_fois(self, _fcm):
        r = self.signal(zone_id=f"as-{self.eglise.pk}")
        self.assertEqual((r["action"], r["evenement"]), ("notifier", self.ev.pk))  # pointage ouvert : l'événement
        self.ev.delete()
        prochain = evenement(self.eglise, debut_dans_min=60 * 48, titre="Convention")
        r = self.signal(zone_id=f"as-{self.eglise.pk}")
        self.assertEqual((r["action"], r["evenement"]), ("annoncer", prochain.pk))
        self.assertEqual(self.signal(zone_id=f"as-{self.eglise.pk}")["action"], "aucune")  # sans répétition
        self.assertEqual(AnnoncePresence.objects.count(), 1)
        autre = make_eglise("Ailleurs")
        self.assertEqual(self.signal(zone_id=f"as-{autre.pk}")["action"], "aucune")

    def test_serie_herite_de_la_zone_d_origine(self, _fcm):
        self.ev.is_recurrent = True
        self.ev.save()
        debut = timezone.now() + timedelta(minutes=5)
        enfant = Evenement.objects.create(titre="Culte", lieu="Temple", description="d", eglise=self.eglise,
                                          parent=self.ev, date_debut=debut, date_fin=debut + timedelta(hours=1))
        self.assertEqual(presence.zone_de(enfant), self.zone)
        self.assertEqual(self.signal(zone_id=f"ev-{enfant.pk}")["action"], "notifier")

    def test_qr_dynamique_signe(self, _fcm):
        contenu = presence.qr_dynamique(self.ev)["contenu"]
        self.assertEqual(presence.verifier_qr(contenu), self.ev.code)
        self.assertIsNone(presence.verifier_qr(contenu, instant=time.time() + 5 * presence.QR_PAS_S))  # expiré
        self.assertIsNone(presence.verifier_qr(contenu[:-1] + ("0" if contenu[-1] != "0" else "1")))  # falsifié
        self.zone.qr_dynamique = True
        self.zone.save()
        self.assertEqual(self.api.post(f"/api/scan-qr/{self.ev.code}/").status_code, 400)  # photo du code fixe
        r = self.api.post(f"/api/scan-qr/{self.ev.code}/", {"qr": contenu}, format="json")
        self.assertEqual(r.status_code, 201)

    def test_inscrit_puis_scan_et_inscription_sans_validation(self, _fcm):
        ParticipationEvenement.objects.create(fidele=self.fidele, evenement=self.ev)
        self.assertEqual(self.api.post(f"/api/scan-qr/{self.ev.code}/").status_code, 201)
        self.assertTrue(ParticipationEvenement.objects.get().qr_code_scanned)  # auparavant resté à False
        autre = evenement(self.eglise, debut_dans_min=-5)  # l'inscription n'est possible qu'une fois commencé
        r = self.api.post("/api/participations/", {"evenement": autre.pk, "fidele": self.fidele.pk}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertFalse(ParticipationEvenement.objects.get(evenement=autre).qr_code_scanned)

    def test_suivi_annule_les_rappels_des_pointages_fermes(self, fcm):
        self.signal()
        self.assertEqual(presence.suivre(), 0)
        self.assertEqual(presence.suivre(maintenant=timezone.now() + timedelta(hours=3)), 1)
        self.assertEqual(presence.suivre(maintenant=timezone.now() + timedelta(hours=4)), 0)  # une seule fois


@mock.patch("event.presence._envoyer_donnees", return_value=1)
class ConsolePresenceTests(TestCase):
    def setUp(self):
        self.a, self.b = make_eglise("A"), make_eglise("B")
        self.a.location = Point(LON, LAT, srid=4326)
        self.a.save()
        self.ev = evenement(self.a)
        role = AccessRole.objects.create(code="resp-a", name="Resp", portee="assemblee",
                                         permissions=["evenements.view", "evenements.update", "evenements.delete"])
        self.resp = make_user("resp", staff=True)
        RoleAssignment.objects.create(user=self.resp, role=role, eglise=self.a)
        self.api = APIClient()
        self.api.force_login(self.resp)

    def test_configuration_supervision_desactivation(self, fcm):
        url = f"/api/v2/console/evenements/{self.ev.pk}/presence/"
        defaut = self.api.get(url).json()
        self.assertEqual((defaut["existe"], defaut["source_position"]), (False, "assemblee"))
        self.assertAlmostEqual(defaut["latitude"], LAT)
        self.assertEqual(self.api.put(url, {"latitude": LAT, "longitude": LON, "rayon_m": 10}, format="json").status_code, 400)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.api.put(url, {"latitude": LAT, "longitude": LON, "rayon_m": 200, "rappels": [20, 5, 10, 5],
                                   "intervalle_min": 10, "libelle_lieu": "Stade"}, format="json").json()
        self.assertEqual((r["existe"], r["actif"], r["rayon_m"], r["rappels"]), (True, True, 200, [5, 10, 20]))
        self.assertEqual(fcm.call_args.args[1]["action"], "zones")  # téléphones invités à recharger leurs zones
        # Un fidèle détecté, un autre confirmé
        u1, u2 = make_user("f1"), make_user("f2")
        for u in (u1, u2):
            f = fidele_of(u)
            f.eglise = self.a
            f.save()
            presence.signal(f, self.ev, "entree", LAT, LON, 10)
        ParticipationEvenement.objects.create(fidele=fidele_of(u2), evenement=self.ev, qr_code_scanned=True)
        s = self.api.get(url + "supervision/").json()
        self.assertEqual(s["pointage"], "ouvert")
        self.assertEqual(s["compteurs"], {"detectes": 2, "en_attente": 1, "sortis": 0, "confirmes_apres_detection": 1,
                                          "confirmes_total": 1, "refus": 0, "taux_confirmation": 50})
        contenu = self.api.get(url + "qr/").json()["contenu"]  # adresse lisible par l'appareil photo
        self.assertIn(f"/q/{self.ev.code}?d=", contenu)
        self.assertEqual(presence.verifier_qr(contenu), self.ev.code)
        fcm.reset_mock()
        with self.captureOnCommitCallbacks(execute=True):
            self.api.put(url, {"latitude": LAT, "longitude": LON, "actif": False}, format="json")
        cibles = [c.args[0] for c in fcm.call_args_list]
        self.assertIn([f"user_{u1.pk}"], cibles)  # rappels annulés pour la personne en attente

    def test_droits_et_suppression_d_evenement(self, fcm):
        autre = evenement(self.b)
        self.assertEqual(self.api.get(f"/api/v2/console/evenements/{autre.pk}/presence/").status_code, 404)
        zone(self.ev)
        u = make_user("f3")
        f = fidele_of(u)
        f.eglise = self.a
        f.save()
        presence.signal(f, self.ev, "entree", LAT, LON, 10)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.api.delete(f"/api/v2/console/evenements/{self.ev.pk}/").status_code, 204)
        self.assertEqual(fcm.call_args.args[1]["raison"], "annulee")


class AffichePresenceTests(TestCase):
    def setUp(self):
        self.a, self.b = make_eglise("A"), make_eglise("B")
        self.ev = evenement(self.a, titre="Alliance de Bénédiction 2027")
        role = AccessRole.objects.create(code="lect-a", name="Lecteur", portee="assemblee", permissions=["evenements.view"])
        self.u = make_user("lecteur", staff=True)
        RoleAssignment.objects.create(user=self.u, role=role, eglise=self.a)
        self.api = APIClient()
        self.api.force_login(self.u)

    def test_pdf_a4_nom_perimetre_et_qr_existant(self):
        from event import affiche
        r = self.api.get(f"/api/v2/console/evenements/{self.ev.pk}/affiche-presence.pdf")
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "application/pdf"))
        self.assertEqual(r["Content-Disposition"], 'inline; filename="presence-alliance-de-benediction-2027-A4.pdf"')
        self.assertEqual(r["X-Frame-Options"], "SAMEORIGIN")  # aperçu dans la console (même origine)
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertIn(b"/MediaBox [ 0 0 595.2756 841.8898 ]", r.content)  # A4 portrait
        r = self.api.get(f"/api/v2/console/evenements/{self.ev.pk}/affiche-presence.pdf?telecharger=1")
        self.assertTrue(r["Content-Disposition"].startswith("attachment;"))
        autre = evenement(self.b)
        self.assertEqual(self.api.get(f"/api/v2/console/evenements/{autre.pk}/affiche-presence.pdf").status_code, 404)
        # Titre très long, sans visuel ni type : aucune erreur, deux lignes au plus
        taille, lignes = affiche._titre_ajuste("Grande convention nationale de prière, de jeûne et de réveil spirituel "
                                               "des jeunes et des familles ABMCI " * 3, 186 * 2.8346)
        self.assertLessEqual(len(lignes), 2)
        self.assertTrue(lignes[-1].endswith("…"))
        self.ev.titre = "x" * 200
        self.assertTrue(affiche.generer(self.ev, {"android": "", "ios": ""}).startswith(b"%PDF"))

    def test_redirection_de_telechargement(self):
        from rbac.models import ParametresMobile
        p = ParametresMobile.courant()
        self.assertEqual(self.client.get("/telecharger/")["Location"], p.url_android)
        p.url_ios = "https://apps.apple.com/app/id1"
        p.save()
        r = self.client.get("/telecharger/", HTTP_USER_AGENT="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)")
        self.assertEqual(r["Location"], "https://apps.apple.com/app/id1")

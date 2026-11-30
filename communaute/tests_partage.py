"""Partage universel : références structurées, carte recalculée selon les droits du lecteur, destinations internes
(fil, groupe, story, message, salon), compteurs réels, notifications, versets et droits de redistribution."""
from unittest import mock

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from abmci.factories import make_eglise, make_user
from rbac.models import FeatureFlag

from . import partage_universel as pu
from .models import Adhesion, Groupe, PartageContenu, Publication, Story

PUSH = "abmci.services.notifications.push_inapp_notification"
URL = "/api/v2/partage/"


class PartageUniverselTests(TestCase):
    def setUp(self):
        from fidele.models import BibleVerse, BibleVersion, Fidele
        FeatureFlag.objects.filter(code__in=["reseau_social", "messagerie", "stories", "salons_priere"]).update(enabled=True)
        for code in ("reseau_social", "messagerie", "stories", "salons_priere"):
            FeatureFlag.objects.get_or_create(code=code, defaults={"enabled": True})
        self.cocody, self.yop = make_eglise("Cocody"), make_eglise("Yopougon")
        self.awa, self.bob, self.carla = make_user("awa.univ"), make_user("bob.univ"), make_user("carla.univ")
        for u, prenom, e in ((self.awa, "Awa", self.cocody), (self.bob, "Bob", self.cocody), (self.carla, "Carla", self.yop)):
            u.first_name = prenom
            u.save()
            Fidele.objects.update_or_create(user=u, defaults={"eglise": e})
        self.c = {}
        for u in (self.awa, self.bob, self.carla):
            c = APIClient()
            c.force_authenticate(type(u).objects.get(pk=u.pk))
            self.c[u.pk] = c
        lsg, _ = BibleVersion.objects.update_or_create(code="LSG", defaults={
            "name": "Louis Segond 1910", "licence": "domaine_public", "publiee": True, "language": "fr"})
        for n, t in ((16, "Car Dieu a tant aimé le monde…"), (17, "Dieu, en effet, n'a pas envoyé son Fils…"),
                     (18, "Celui qui croit en lui n'est point jugé…")):
            BibleVerse.objects.update_or_create(version=lsg, book="Jean", chapter=3, verse=n,
                                                defaults={"text": t, "book_code": "JHN"})
        BibleVersion.objects.update_or_create(code="S21", defaults={
            "name": "Segond 21", "licence": "licence_requise", "publiee": False, "language": "fr"})

    def partager(self, user, contenu, destinations, commentaire=""):
        return self.c[user.pk].post(URL, {"contenu": contenu, "commentaire": commentaire, "destinations": destinations},
                                    format="json")

    # ------------------------------------------------------------------------------------------ versets
    def test_carte_biblique_texte_serveur_reference_et_lien(self):
        r = self.c[self.awa.pk].get("/api/v2/partage/carte/", {"type": "verset", "id": "lsg:jhn:3:18,16-17", "fond": "nuit"})
        self.assertEqual(r.status_code, 200, r.content)
        c = r.json()["carte"]
        self.assertEqual((c["titre"], c["sous_titre"], c["fond"], c["libelle"]), ("Jean 3:16-18", "Louis Segond 1910", "nuit", "Verset"))
        self.assertEqual([v["numero"] for v in c["versets"]], [16, 17, 18])
        self.assertTrue(c["texte"].startswith("Car Dieu a tant aimé"))
        self.assertEqual(c["app"], {"ecran": "bible", "version": "LSG", "livre": "JHN", "chapitre": 3, "verset": 16})
        self.assertTrue(c["lien"].endswith("/portail/bible/LSG/Jean/3#v16"))

    def test_edition_protegee_jamais_de_texte_et_licence_accordee_limitee(self):
        from fidele.models import BibleVerse, BibleVersion
        r = self.c[self.awa.pk].get("/api/v2/partage/carte/", {"type": "verset", "id": "S21:JHN:3:16"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.json()["carte"]["texte_disponible"], r.json()["carte"]["versets"]), (False, []))
        # Édition sous licence : texte seulement si le contrat autorise le partage, nombre limité, mention obligatoire
        v = BibleVersion.objects.create(code="LIC", name="Édition sous licence", licence="licence_accordee", publiee=True,
                                        language="fr", partage_max_versets=2, mention_partage="© Éditeur, avec autorisation")
        for n in (16, 17, 18):
            BibleVerse.objects.create(version=v, book="Jean", chapter=3, verse=n, text=f"Texte protégé {n}", book_code="JHN")
        carte = pu.carte(None, {"type": "verset", "id": "LIC:JHN:3:16-18"}, user=self.awa)
        self.assertEqual(carte["versets"], [])  # partage non autorisé par défaut
        v.partage_autorise = True
        v.save()
        carte = pu.carte(None, {"type": "verset", "id": "LIC:JHN:3:16-18"}, user=self.awa)
        self.assertEqual(([x["numero"] for x in carte["versets"]], carte["tronque"], carte["mention"]),
                         ([16, 17], True, "© Éditeur, avec autorisation"))

    def test_verset_au_fil_en_story_et_a_un_membre(self):
        ref = {"type": "verset", "id": "LSG:JHN:3:16-17", "fond": "olivier", "texte": "texte du client ignoré"}
        with mock.patch("messagerie.services.notifier") as push, self.captureOnCommitCallbacks(execute=True):
            r = self.partager(self.awa, ref, [{"canal": "fil", "visibilite": "public"}, {"canal": "story"},
                                              {"canal": "message", "user": self.bob.pk}, {"canal": "whatsapp"}],
                              "Méditation du jour")
        self.assertEqual(r.status_code, 201, r.content)
        d = r.json()
        self.assertTrue(all(x["ok"] for x in d["resultats"]), d)
        self.assertEqual(d["partages"], 4)  # trois partages internes effectifs + une ouverture de WhatsApp
        p = Publication.objects.get(pk=d["resultats"][0]["publication"])
        self.assertEqual((p.texte, p.visibilite, p.contenu), ("Méditation du jour", "public",
                                                              {"type": "verset", "id": "LSG:JHN:3:16-17", "fond": "olivier"}))
        s = Story.objects.get(pk=d["resultats"][1]["story"])
        self.assertEqual((s.couleur, s.contenu["id"]), ("#3F6212", "LSG:JHN:3:16-17"))
        # Le membre reçoit le message (notification de la messagerie) avec la carte interactive
        self.assertEqual(push.call_args.args[0], [self.bob.pk])
        conv = d["resultats"][2]["conversation"]
        msgs = self.c[self.bob.pk].get(f"/api/v2/messagerie/conversations/{conv}/messages/").json()["messages"]
        self.assertEqual((msgs[-1]["texte"], msgs[-1]["contenu"]["titre"]), ("Méditation du jour", "Jean 3:16-17"))
        # Fil : la carte est servie avec la publication ; story : idem
        fil = self.c[self.bob.pk].get("/api/v2/communaute/fil/").json()["results"]
        self.assertEqual(fil[0]["contenu"]["versets"][0]["numero"], 16)
        stories = self.c[self.bob.pk].get("/api/v2/communaute/stories/").json()
        self.assertIn("Jean 3:16-17", str(stories))

    # ------------------------------------------------------------------------------------------ permissions
    def test_carte_recalculee_selon_les_droits_du_lecteur(self):
        prive = Groupe.objects.create(nom="Intercesseurs", visibilite="prive")
        for u in (self.awa, self.bob):
            Adhesion.objects.create(groupe=prive, user=u, statut="actif")
        o = Publication.objects.create(auteur=self.awa, texte="Réservé au groupe", groupe=prive)
        r = self.partager(self.bob, {"type": "publication", "id": o.pk}, [{"canal": "message", "user": self.awa.pk}])
        self.assertEqual(r.status_code, 201, r.content)
        # Carla (hors groupe) ne peut pas partager ce contenu, ni le voir
        r = self.partager(self.carla, {"type": "publication", "id": o.pk}, [{"canal": "fil"}])
        self.assertEqual(r.status_code, 400)
        # Une référence visible par l'expéditeur mais pas par le lecteur : carte « indisponible », sans contenu
        Publication.objects.create(auteur=self.bob, texte="Regardez", contenu={"type": "publication", "id": str(o.pk)})
        fil = self.c[self.carla.pk].get("/api/v2/communaute/fil/").json()["results"]
        carte = next(p["contenu"] for p in fil if p["texte"] == "Regardez")
        self.assertEqual((carte["disponible"], "titre" in carte, "texte" in carte), (False, False, False))
        # Hors du groupe : pas de partage externe d'une publication de groupe restreint
        r = self.partager(self.bob, {"type": "publication", "id": o.pk}, [{"canal": "whatsapp"}])
        self.assertEqual(r.status_code, 400)

    def test_contenu_membre_jamais_rendu_public_et_flags(self):
        from fidele.models import PrayerRequest
        t = PrayerRequest.objects.create(user=self.bob, title="Guérison", content="…", exaucee=True,
                                         exaucee_le=timezone.now(), temoignage="Dieu a répondu !")
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = self.partager(self.awa, {"type": "temoignage", "id": t.pk}, [{"canal": "fil", "visibilite": "public"}])
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(Publication.objects.get(pk=r.json()["resultats"][0]["publication"]).visibilite, "tous")
        self.assertEqual(push.call_args.args[0], [self.bob.pk])  # l'auteur du témoignage est prévenu
        self.assertEqual(PartageContenu.objects.filter(type="temoignage", ident=str(t.pk)).count(), 1)
        FeatureFlag.objects.filter(code="stories").update(enabled=False)
        from django.core.cache import cache
        cache.clear()
        r = self.partager(self.awa, {"type": "verset", "id": "LSG:JHN:3:16"}, [{"canal": "story"}])
        self.assertEqual((r.status_code, r.json()["resultats"][0]["ok"]), (400, False))

    def test_publication_au_fil_reste_une_republication(self):
        o = Publication.objects.create(auteur=self.awa, texte="Témoignage", visibilite="tous", eglise=self.cocody)
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = self.partager(self.bob, {"type": "publication", "id": o.pk}, [{"canal": "fil"}], "À lire")
        self.assertEqual(r.status_code, 201, r.content)
        rep = Publication.objects.get(pk=r.json()["resultats"][0]["publication"])
        self.assertEqual((rep.origine_id, rep.republication, rep.texte), (o.pk, True, "À lire"))
        self.assertEqual(push.call_args.kwargs["data"]["type"], "REPUBLICATION")
        self.assertEqual(r.json()["partages"], 1)

    def test_salon_en_direct_diffuse_par_livekit(self):
        from spiritualite.models import SalonPriere
        s = SalonPriere.objects.create(titre="Veillée", eglise=self.cocody, visibilite="tous", debut=timezone.now(),
                                       mode="integre", organisateur=self.awa, statut="en_direct", discussion=True)
        d = self.c[self.bob.pk].get("/api/v2/partage/destinations/").json()
        self.assertEqual([x["id"] for x in d["salons"]], [s.pk])
        with mock.patch("spiritualite.livekit.service", return_value={}) as service:
            r = self.partager(self.bob, {"type": "verset", "id": "LSG:JHN:3:16"}, [{"canal": "salon", "salon": s.pk}], "Amen")
        self.assertEqual(r.status_code, 201, r.content)
        methode, salle, corps = service.call_args.args
        self.assertEqual((methode, salle, corps["topic"]), ("SendData", s.salle, "partage"))
        import base64, json
        charge = json.loads(base64.b64decode(corps["data"]))
        self.assertEqual((charge["de"], charge["commentaire"], charge["carte"]["titre"]), ("Bob", "Amen", "Jean 3:16"))
        # Publication de groupe : jamais diffusée dans un salon ouvert à toute la communauté
        g = Groupe.objects.create(nom="Jeunes", visibilite="public")
        Adhesion.objects.create(groupe=g, user=self.bob, statut="actif")
        o = Publication.objects.create(auteur=self.bob, texte="Groupe", groupe=g)
        with mock.patch("spiritualite.livekit.service", return_value={}):
            r = self.partager(self.bob, {"type": "publication", "id": o.pk}, [{"canal": "salon", "salon": s.pk}])
        self.assertEqual(r.status_code, 400)

    def test_references_invalides(self):
        for ref in ({"type": "verset", "id": "LSG:XXX:3:16"}, {"type": "verset", "id": "LSG:JHN:99:1"},
                    {"type": "inconnu", "id": "1"}, {"type": "evenement", "id": "abc"}, "texte"):
            r = self.partager(self.awa, ref, [{"canal": "fil"}])
            self.assertEqual(r.status_code, 400, ref)
        self.assertEqual(self.partager(self.awa, {"type": "verset", "id": "LSG:JHN:3:16"}, [{"canal": "pigeon"}]).status_code, 400)


class LicencePartageConsoleTests(TestCase):
    def test_partage_sous_licence_exige_la_mention_et_une_limite(self):
        from console.bible import EditionSerializer
        base = {"code": "LIC2", "name": "Édition sous licence", "language": "fr", "licence": "licence_accordee",
                "licence_detail": "Accord n° 2026-17 signé avec l'éditeur, usages : application et portail.",
                "versification": "fr", "ordre": 50}
        s = EditionSerializer(data={**base, "partage_autorise": True, "mention_partage": ""})
        self.assertFalse(s.is_valid())
        self.assertIn("mention_partage", s.errors)
        s = EditionSerializer(data={**base, "partage_autorise": True, "mention_partage": "© Éditeur", "partage_max_versets": 40})
        self.assertFalse(s.is_valid())
        self.assertIn("partage_max_versets", s.errors)
        s = EditionSerializer(data={**base, "partage_autorise": True, "mention_partage": "© Éditeur, avec autorisation"})
        self.assertTrue(s.is_valid(), s.errors)
        # Domaine public : sans objet (toujours permis), jamais enregistré comme « autorisé par licence »
        s = EditionSerializer(data={**base, "code": "DP2", "licence": "domaine_public", "partage_autorise": True})
        self.assertTrue(s.is_valid(), s.errors)
        self.assertFalse(s.validated_data["partage_autorise"])

"""Lot 06 : médiathèque — publication, portée, fichiers, podcast, import YouTube, SEO ; témoignages
d'exaucement (application et portail)."""
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from fidele.models import PrayerLike, PrayerRequest
from portail.models import ParametresPortail
from rbac.models import AccessRole, FeatureFlag, RoleAssignment

from .api import id_youtube
from .models import Media, Serie

MEDIA = tempfile.mkdtemp(prefix="abmci-mediatheque-")
DIST = Path(tempfile.mkdtemp(prefix="abmci-mediatheque-dist-"))
(DIST / "index.html").write_text("<html><head><!--portail:head--><title>x</title><!--/portail:head--></head>"
                                 '<body><div id="root"><!--portail:ssr--></div></body></html>')
PUSH = "abmci.services.notifications.push_inapp_notification"


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)
    shutil.rmtree(DIST, ignore_errors=True)


@override_settings(MEDIA_ROOT=MEDIA, PORTAIL_DIST_DIR=DIST)
class Base(TestCase):
    def setUp(self):
        cache.clear()
        FeatureFlag.objects.filter(code__in=["mediatheque", "portail"]).update(enabled=True)
        self.cocody = make_eglise("ABMCI Cocody")
        self.n = 0

    def user(self, role=None, eglise=None):
        self.n += 1
        u = make_user(f"m{self.n}")
        if role:
            RoleAssignment.objects.create(user=u, role=AccessRole.objects.get(code=role), eglise=eglise)
        return u

    def session(self, u):
        c = APIClient()
        c.force_login(u)
        return c

    def video(self, **champs):
        return Media.objects.create(**{"type": "video", "titre": "Culte du dimanche", "youtube_id": "abcDEF12345",
                                       "orateur": "Pst Alexandre Amazou", "publie": True, **champs})


class PubliqueTests(Base):
    def test_seuls_les_contenus_publies(self):
        self.video()
        self.video(titre="Brouillon", youtube_id="zzzzzzzzzzz", publie=False)
        d = self.client.get(reverse("mediatheque:liste")).json()
        self.assertEqual([x["titre"] for x in d["results"]], ["Culte du dimanche"])
        self.assertEqual(d["results"][0]["miniature"], "https://i.ytimg.com/vi/abcDEF12345/hqdefault.jpg")
        self.assertEqual(self.client.get(reverse("mediatheque:detail", args=["brouillon"])).status_code, 404)

    def test_jeton_mobile_expire_sans_effet(self):
        self.video()
        r = self.client.get(reverse("mediatheque:liste"), HTTP_AUTHORIZATION="Bearer jeton.expire.invalide")
        self.assertEqual(r.status_code, 200)

    def test_ferme_puis_apercu_des_responsables(self):
        FeatureFlag.objects.filter(code="mediatheque").update(enabled=False)
        self.assertEqual(self.client.get(reverse("mediatheque:liste")).status_code, 404)
        r = self.session(self.user("admin_national")).get(reverse("mediatheque:liste"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("no-cache", r["Cache-Control"])

    def test_serie_et_detail(self):
        s = Serie.objects.create(titre="Les fondements de la foi")
        m = self.video(serie=s, references="Jean 3:16", description="Enseignement")
        self.video(titre="Deuxième partie", youtube_id="bbbbbbbbbbb", serie=s)
        d = self.client.get(reverse("mediatheque:detail", args=[m.slug])).json()
        self.assertEqual((d["references"], d["serie"]["titre"]), ("Jean 3:16", "Les fondements de la foi"))
        self.assertEqual([x["titre"] for x in d["dans_la_serie"]], ["Deuxième partie"])
        self.assertEqual(self.client.get(reverse("mediatheque:series")).json()[0]["contenus"], 2)

    def test_podcast_et_seo(self):
        Media.objects.create(type="audio", titre="Méditation <du> matin", publie=True, orateur="Pst Datro",
                             fichier=SimpleUploadedFile("meditation.mp3", b"ID3" + b"0" * 100, content_type="audio/mpeg"))
        xml = self.client.get("/mediatheque/podcast.xml").content.decode()
        self.assertIn("<title>Méditation &lt;du&gt; matin</title>", xml)
        self.assertIn('type="audio/mpeg"', xml)
        m = self.video(references="Romains 8:28")
        html = self.client.get(f"/portail/mediatheque/{m.slug}").content.decode()
        self.assertIn('"@type": "VideoObject"', html)
        self.assertIn("https://www.youtube-nocookie.com/embed/abcDEF12345", html)
        self.assertIn(f"/portail/mediatheque/{m.slug}</loc>", self.client.get("/portail/sitemap.xml").content.decode())

    def test_identifiant_youtube(self):
        for v in ("abcDEF12345", "https://www.youtube.com/watch?v=abcDEF12345&t=3", "https://youtu.be/abcDEF12345",
                  "https://www.youtube.com/live/abcDEF12345?si=x", "https://www.youtube.com/shorts/abcDEF12345"):
            self.assertEqual(id_youtube(v), "abcDEF12345", v)
        self.assertEqual(id_youtube("https://exemple.com/abcDEF12345x"), "")


class ConsoleTests(Base):
    def test_admin_national_publie_une_video_depuis_une_adresse(self):
        r = self.session(self.user("admin_national")).post(reverse("console:medias"), {
            "type": "video", "titre": "Culte", "youtube_id": "https://youtu.be/abcDEF12345", "publie": True},
            format="json")
        self.assertEqual(r.status_code, 201, r.content)
        m = Media.objects.get()
        self.assertEqual((m.youtube_id, m.publie, m.publie_le is not None), ("abcDEF12345", True, True))

    def test_portee_locale(self):
        local = self.user("admin_local", eglise=self.cocody)
        r = self.session(local).post(reverse("console:medias"), {"type": "video", "titre": "National",
                                                                 "youtube_id": "abcDEF12345"}, format="json")
        self.assertEqual(r.status_code, 403)
        r = self.session(local).post(reverse("console:medias"), {"type": "video", "titre": "Local", "eglise": self.cocody.pk,
                                                                 "youtube_id": "abcDEF12345"}, format="json")
        self.assertEqual(r.status_code, 201)

    def test_fichiers_controles(self):
        c = self.session(self.user("admin_national"))
        mp3 = SimpleUploadedFile("enseignement.mp3", b"ID3" + b"0" * 50, content_type="audio/mpeg")
        r = c.post(reverse("console:medias"), {"type": "audio", "titre": "Podcast", "fichier": mp3}, format="multipart")
        self.assertEqual(r.status_code, 201, r.content)
        pdf_pour_audio = SimpleUploadedFile("notes.pdf", b"%PDF-1.4", content_type="application/pdf")
        r = c.post(reverse("console:medias"), {"type": "audio", "titre": "Faux", "fichier": pdf_pour_audio}, format="multipart")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(c.post(reverse("console:medias"), {"type": "video", "titre": "Sans vidéo"}, format="json").status_code, 400)

    def test_formulaire_multipart_de_la_console(self):
        """La console envoie tous les champs en multipart, vides compris (série, assemblée, date)."""
        c = self.session(self.user("admin_national"))
        champs = {"type": "video", "titre": "Culte", "orateur": "", "date": "", "serie": "", "description": "",
                  "references": "", "youtube_id": "https://youtu.be/abcDEF12345", "telechargeable": "false",
                  "eglise": "", "publie": "true"}
        r = c.post(reverse("console:medias"), champs, format="multipart")
        self.assertEqual(r.status_code, 201, r.content)
        m = Media.objects.get()
        self.assertEqual((m.date, m.serie_id, m.eglise_id, m.publie), (None, None, None, True))
        r = c.patch(reverse("console:media", args=[m.pk]), {**champs, "titre": "Culte du dimanche", "date": "2026-11-22"},
                    format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(str(Media.objects.get().date), "2026-11-22")

    def test_import_youtube_en_brouillon(self):
        ParametresPortail.objects.update_or_create(pk=1, defaults={"youtube_chaine": "UC" + "a" * 22})
        videos = [{"id": "abcDEF12345", "titre": "Culte", "publie": "2026-11-22T10:00:00+00:00", "miniature": "", "description": "d"},
                  {"id": "bbbbbbbbbbb", "titre": "Étude", "publie": None, "miniature": "", "description": ""}]
        c = self.session(self.user("admin_national"))
        with mock.patch("console.mediatheque.videos_chaine", return_value=videos):
            self.assertEqual(c.post(reverse("console:import-youtube")).json(), {"crees": 2, "deja": 0})
            self.assertEqual(c.post(reverse("console:import-youtube")).json(), {"crees": 0, "deja": 2})
        self.assertFalse(Media.objects.filter(publie=True).exists())
        self.assertEqual(str(Media.objects.get(youtube_id="abcDEF12345").date), "2026-11-22")


@mock.patch("fidele.signals.send_to_topic")
class TemoignagesTests(Base):
    def test_exaucement_par_l_auteur_previent_ceux_qui_ont_prie(self, _push_topic):
        auteur, priant = self.user(), self.user()
        fidele_of(auteur)
        demande = PrayerRequest.objects.create(user=auteur, title="Guérison de ma mère", content="…")
        PrayerLike.objects.create(prayer=demande, user=priant)
        mobile = APIClient()
        mobile.force_authenticate(priant)
        self.assertEqual(mobile.post(f"/api/prayer-requests/{demande.pk}/exaucee/", {"temoignage": "x"},
                                     format="json").status_code, 403)
        mobile.force_authenticate(auteur)
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = mobile.post(f"/api/prayer-requests/{demande.pk}/exaucee/", {"temoignage": "Elle est rentrée !"},
                            format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()["exaucee"], r.json()["temoignage"], r.json()["is_mine"]), (True, "Elle est rentrée !", True))
        self.assertEqual(push.call_args.args[0], {priant.pk})
        self.assertNotIn("rentrée", str(push.call_args))
        # Portail : filtre « Témoignages »
        FeatureFlag.objects.filter(code="prieres").update(enabled=True)
        vue = self.session(priant).get(reverse("portail:prieres"), {"temoignages": "1"}).json()["results"]
        self.assertEqual([(p["titre"], p["temoignage"]) for p in vue], [("Guérison de ma mère", "Elle est rentrée !")])

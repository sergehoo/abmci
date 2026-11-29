"""Fil d'actualité modernisé : aperçus de liens (détection, classement, SSRF, Open Graph, YouTube), pagination par
curseur (ordre stable, aucun doublon sur 230 publications), nouveautés, pièces jointes, publication seule."""
import socket
from datetime import timedelta
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from abmci.factories import make_user
from rbac.models import FeatureFlag

from . import apercus
from .models import ApercuLien, Publication

YT = "https://youtu.be/5pr_hXqxhcs?si=vq1IWXpMWj9iCAGO"


class DetectionTests(TestCase):
    def test_extraction_normalisation_et_classement(self):
        texte = ("Thème : La réalité du monde des esprits partie 7\nPrédicateur : Pasteur Alexandre Amazou\n" + YT
                 + "\nVoir aussi www.abmci.com/annonces, (https://fr.wikipedia.org/wiki/Prière_(religion)) et " + YT + ".")
        urls = apercus.extraire_urls(texte)
        self.assertEqual(urls, ["https://youtu.be/5pr_hXqxhcs", "https://www.abmci.com/annonces",
                                "https://fr.wikipedia.org/wiki/Prière_(religion)"])
        yt = apercus.classer(urls[0])
        self.assertEqual((yt["type"], yt["video_id"], yt["vertical"]), ("youtube", "5pr_hXqxhcs", False))
        self.assertEqual(yt["image"], "https://i.ytimg.com/vi/5pr_hXqxhcs/hqdefault.jpg")
        self.assertEqual(apercus.youtube("https://www.youtube.com/shorts/abcdefghijk"), ("abcdefghijk", True, 0))
        self.assertEqual(apercus.youtube("https://m.youtube.com/watch?v=abcdefghijk&t=1m30s"), ("abcdefghijk", False, 90))
        self.assertIsNone(apercus.youtube("https://www.youtube.com/watch?v=court"))
        self.assertEqual(apercus.classer("https://vm.tiktok.com/ZM123/")["type"], "tiktok")
        self.assertEqual(apercus.classer("https://fb.watch/abc/")["type"], "facebook")
        self.assertEqual(apercus.classer("https://www.instagram.com/p/xyz/")["type"], "instagram")
        self.assertEqual(apercus.classer("https://cdn.exemple.ci/culte.MP4")["type"], "video")
        self.assertEqual(apercus.classer("https://cdn.exemple.ci/bulletin.pdf")["type"], "pdf")
        self.assertEqual(apercus.normaliser("HTTPS://Exemple.CI/a?utm_source=x&id=3#haut"), "https://exemple.ci/a?id=3")
        for mauvais in ("javascript:alert(1)", "ftp://exemple.ci/x", "https://user:pw@exemple.ci/", "file:///etc/passwd"):
            with self.assertRaises(apercus.LienRefuse):
                apercus.normaliser(mauvais)

    def test_durees_et_open_graph(self):
        self.assertEqual(apercus.duree_iso("PT1H2M3S"), 3723)
        self.assertEqual(apercus.duree_iso("PT45S"), 45)
        self.assertIsNone(apercus.duree_iso("abc"))
        html = ('<html><head><title>Titre &amp; page</title><meta property="og:title" content="Culte de dimanche">'
                '<meta property="og:description" content="Louange et Parole">'
                '<meta property="og:image" content="/img/c.jpg"><meta property="og:site_name" content="ABMCI">'
                '</head><body><meta property="og:title" content="ignoré"></body></html>')
        m = apercus.analyser_html(html, "https://abmci.com/culte")
        self.assertEqual((m["titre"], m["description"], m["image"], m["site"]),
                         ("Culte de dimanche", "Louange et Parole", "https://abmci.com/img/c.jpg", "ABMCI"))
        self.assertEqual(apercus.analyser_html("<title>Seul titre</title>", "https://x.ci")["titre"], "Seul titre")


def _resolution(adresses):
    return lambda hote, port, type=0: [(socket.AF_INET6 if ":" in a else socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, port))
                                       for a in adresses]


class SsrfTests(TestCase):
    def test_adresses_non_publiques_refusees(self):
        for ip in ("127.0.0.1", "10.0.0.5", "172.22.0.11", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0",
                   "::1", "fe80::1", "fc00::1", "::ffff:127.0.0.1", "224.0.0.1", "240.0.0.1"):
            self.assertFalse(apercus.adresse_publique(ip), ip)
        self.assertTrue(apercus.adresse_publique("89.116.157.191"))
        self.assertTrue(apercus.adresse_publique("2a00:1450:4007:80c::200e"))

    def test_resolution_mixte_ou_privee_refusee_et_ports(self):
        with mock.patch("socket.getaddrinfo", _resolution(["89.116.157.191", "10.0.0.1"])):
            with self.assertRaises(apercus.LienRefuse):
                apercus.recuperer("https://piege.exemple/")
        with mock.patch("socket.getaddrinfo", _resolution(["127.0.0.1"])):
            with self.assertRaises(apercus.LienRefuse):
                apercus.recuperer("http://localhost/")
        with self.assertRaises(apercus.LienRefuse):
            apercus.recuperer("https://exemple.ci:8443/")
        with self.assertRaises(apercus.LienRefuse):
            apercus.recuperer("gopher://exemple.ci/")

    def test_redirection_vers_adresse_interne_refusee(self):
        class Conn:
            """Serveur public qui redirige vers les métadonnées du nuage (169.254.169.254)."""
            def __init__(self, *a):
                pass

            def request(self, *a, **k):
                pass

            def getresponse(self):
                r = mock.Mock(status=302)
                r.getheaders.return_value = [("Location", "http://169.254.169.254/latest/meta-data/")]
                return r

            def close(self):
                pass

        resolutions = {"public.exemple": ["89.116.157.191"], "169.254.169.254": ["169.254.169.254"]}
        with mock.patch("socket.getaddrinfo", lambda h, p, type=0: _resolution(resolutions[h])(h, p)):
            with self.assertRaisesMessage(apercus.LienRefuse, "Adresse non publique"):
                apercus.recuperer("http://public.exemple/", connecteur=lambda *a: Conn())


class FauxSite:
    """Connecteur de test : réponses par chemin (aucun réseau)."""

    def __init__(self, pages):
        self.pages = pages

    def __call__(self, ip, port, hote, securise):
        site = self

        class Conn:
            def request(self, methode, chemin, headers):
                self.cle = f"{hote}{chemin.split('?')[0]}"

            def getresponse(self):
                statut, mime, corps = site.pages.get(self.cle, (404, "text/html", b""))
                r = mock.Mock(status=statut)
                r.getheaders.return_value = [("Content-Type", mime), ("Content-Length", str(len(corps)))]
                r.read.side_effect = lambda n=None: corps[:n]
                return r

            def close(self):
                pass
        return Conn()


@override_settings(SITE_ORIGIN="https://administration.abmci.com")
class FilTests(TestCase):
    def setUp(self):
        FeatureFlag.objects.filter(code="reseau_social").update(enabled=True)
        self.moi, self.autre = make_user("lecteur.fil"), make_user("auteur.fil")
        self.c = APIClient()
        self.c.force_authenticate(self.moi)

    def test_curseur_ordre_stable_sans_doublon_sur_230_publications(self):
        meme_instant = timezone.now() - timedelta(hours=1)
        pubs = [Publication(auteur=self.autre, texte=f"Publication {i}") for i in range(230)]
        Publication.objects.bulk_create(pubs)
        # 40 publications au même instant : l'identifiant départage (ordre stable)
        Publication.objects.filter(pk__in=[p.pk for p in Publication.objects.order_by("pk")[:40]]).update(created_at=meme_instant)
        vus, url, pages = [], "/api/v2/communaute/fil/?pagination=curseur", 0
        while url:
            r = self.c.get(url)
            self.assertEqual(r.status_code, 200, r.content)
            d = r.json()
            vus += [p["id"] for p in d["results"]]
            url, pages = d["next"], pages + 1
            if pages == 3:  # une publication arrive pendant le défilement : ni doublon ni saut
                Publication.objects.create(auteur=self.autre, texte="Nouvelle pendant le défilement")
        self.assertEqual(len(vus), 230)
        self.assertEqual(len(set(vus)), 230)
        attendu = list(Publication.objects.exclude(texte__startswith="Nouvelle").order_by("-created_at", "-id").values_list("id", flat=True))
        self.assertEqual(vus, attendu)
        # Ancienne application : pagination par numéro de page inchangée
        d = self.c.get("/api/v2/communaute/fil/?page=2").json()
        self.assertEqual(d["count"], 231)
        self.assertEqual(len(d["results"]), 20)

    def test_nouveautes(self):
        a = Publication.objects.create(auteur=self.autre, texte="ancienne")
        for i in range(3):
            Publication.objects.create(auteur=self.autre, texte=f"neuve {i}")
        Publication.objects.create(auteur=self.moi, texte="la mienne")  # les miennes ne sont pas « nouvelles »
        self.assertEqual(self.c.get(f"/api/v2/communaute/fil/nouveautes/?apres={a.pk}").json(), {"nouvelles": 3})
        self.assertEqual(self.c.get("/api/v2/communaute/fil/nouveautes/?apres=x").status_code, 400)

    def test_liens_des_publications_existantes_et_recuperation_asynchrone(self):
        p = Publication.objects.create(auteur=self.autre, texte="Thème : la réalité du monde des esprits partie 7\n" + YT)
        with mock.patch("communaute.tasks.recuperer_apercu.delay") as tache, self.captureOnCommitCallbacks(execute=True):
            d = self.c.get("/api/v2/communaute/fil/?pagination=curseur").json()["results"][0]
        lien = d["liens"][0]
        self.assertEqual((lien["type"], lien["video_id"], lien["statut"]), ("youtube", "5pr_hXqxhcs", "en_attente"))
        self.assertEqual(lien["image"], "https://i.ytimg.com/vi/5pr_hXqxhcs/hqdefault.jpg")  # jouable tout de suite
        self.assertEqual(d["lien"], f"https://administration.abmci.com/portail/espace/fil/{p.pk}")
        cle = apercus.cle("https://youtu.be/5pr_hXqxhcs")
        tache.assert_called_once_with(cle)
        # Récupération (oEmbed + page de la vidéo), sans réseau
        site = FauxSite({
            "www.youtube.com/oembed": (200, "application/json", b'{"title": "La realite du monde des esprits 7", "author_name": "ABMCI TV",'
                                                                b' "thumbnail_url": "https://i.ytimg.com/vi/5pr_hXqxhcs/hqdefault.jpg"}'),
            "www.youtube.com/watch": (200, "text/html", b'<meta itemprop="duration" content="PT1H12M5S">'),
        })
        with mock.patch("socket.getaddrinfo", _resolution(["142.250.75.238"])):
            apercus.actualiser(cle, connecteur=site)
        d = self.c.get(f"/api/v2/communaute/publications/{p.pk}/").json()
        lien = d["liens"][0]
        self.assertEqual((lien["statut"], lien["titre"], lien["duree"], lien["integrable"], lien["auteur"]),
                         ("ok", "La realite du monde des esprits 7", 4325, True, "ABMCI TV"))
        # Pas de nouvelle planification pour un aperçu frais
        with mock.patch("communaute.tasks.recuperer_apercu.delay") as tache, self.captureOnCommitCallbacks(execute=True):
            self.c.get("/api/v2/communaute/fil/?pagination=curseur")
        tache.assert_not_called()

    def test_apercu_a_la_redaction_et_erreurs(self):
        site = FauxSite({"blog.exemple.ci/article": (200, "text/html; charset=utf-8",
                                                     '<meta property="og:title" content="Témoignage">'.encode())})
        orig = apercus.recuperer
        with mock.patch("socket.getaddrinfo", _resolution(["89.116.157.191"])), \
                mock.patch("communaute.apercus.recuperer", lambda url, **kw: orig(url, connecteur=site, **kw)):
            r = self.c.post("/api/v2/communaute/apercu/", {"url": "https://blog.exemple.ci/article?utm_source=wa"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()["type"], r.json()["titre"], r.json()["url"]), ("page", "Témoignage", "https://blog.exemple.ci/article"))
        self.assertEqual(self.c.post("/api/v2/communaute/apercu/", {"url": "file:///etc/passwd"}, format="json").status_code, 400)
        with mock.patch("socket.getaddrinfo", _resolution(["10.1.2.3"])):
            r = self.c.post("/api/v2/communaute/apercu/", {"url": "https://intranet.exemple.ci/"}, format="json")
        self.assertEqual((r.json()["statut"], r.json()["erreur"]), ("erreur", "Adresse non publique refusée."))
        self.assertEqual(ApercuLien.objects.get(cle=apercus.cle("https://intranet.exemple.ci/")).statut, "erreur")

    def test_pieces_jointes_video_audio_pdf_verifiees(self):
        mp4 = SimpleUploadedFile("culte.mp4", b"\x00\x00\x00\x18ftypmp42" + b"0" * 100, content_type="video/mp4")
        r = self.c.post("/api/v2/communaute/fil/", {"texte": "Extrait du culte", "medias": [mp4]}, format="multipart")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((r.json()["medias"][0]["type"], r.json()["medias"][0]["mime"]), ("video", "video/mp4"))
        faux = SimpleUploadedFile("virus.pdf", b"MZ\x90\x00" + b"0" * 50, content_type="application/pdf")
        r = self.c.post("/api/v2/communaute/fil/", {"texte": "x", "medias": [faux]}, format="multipart")
        self.assertEqual(r.status_code, 400)
        pdf = SimpleUploadedFile("bulletin.pdf", b"%PDF-1.7\n" + b"0" * 50, content_type="application/pdf")
        r = self.c.post("/api/v2/communaute/fil/", {"medias": [pdf]}, format="multipart")
        self.assertEqual((r.status_code, r.json()["medias"][0]["type"]), (201, "pdf"))
        exe = SimpleUploadedFile("outil.exe", b"MZ", content_type="application/octet-stream")
        self.assertEqual(self.c.post("/api/v2/communaute/fil/", {"medias": [exe]}, format="multipart").status_code, 400)

    def test_publication_seule_respecte_la_visibilite(self):
        from communaute.models import Blocage
        p = Publication.objects.create(auteur=self.autre, texte="Annonce")
        self.assertEqual(self.c.get(f"/api/v2/communaute/publications/{p.pk}/").json()["texte"], "Annonce")
        Blocage.objects.create(bloqueur=self.autre, bloque=self.moi)
        self.assertEqual(self.c.get(f"/api/v2/communaute/publications/{p.pk}/").status_code, 404)

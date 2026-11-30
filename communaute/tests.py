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
        self.assertEqual(d["lien"], f"https://administration.abmci.com/portail/p/{p.pk}")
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


@override_settings(SITE_ORIGIN="https://administration.abmci.com")
class PartageTests(TestCase):
    PUSH = "abmci.services.notifications.push_inapp_notification"

    def setUp(self):
        from abmci.factories import make_eglise
        FeatureFlag.objects.filter(code="reseau_social").update(enabled=True)
        self.cocody, self.yopougon = make_eglise("Cocody"), make_eglise("Yopougon")
        self.awa, self.bob, self.carla = make_user("awa.partage"), make_user("bob.partage"), make_user("carla.partage")
        self.awa.first_name, self.bob.first_name = "Awa", "Bob"
        for u, e in ((self.awa, self.cocody), (self.bob, self.cocody), (self.carla, self.yopougon)):
            u.save()
            from fidele.models import Fidele
            Fidele.objects.update_or_create(user=u, defaults={"eglise": e})
        # Utilisateurs relus : la fiche Fidèle en cache (créée sans assemblée) serait périmée
        self.c = {u.pk: self._client(type(u).objects.get(pk=u.pk)) for u in (self.awa, self.bob, self.carla)}

    @staticmethod
    def _client(u):
        c = APIClient()
        c.force_authenticate(u)
        return c

    def pub(self, **kw):
        return Publication.objects.create(auteur=self.awa, eglise=self.cocody, **{"texte": "Témoignage de guérison", **kw})

    def test_republication_auteur_conserve_compteurs_et_notification(self):
        o = self.pub(visibilite="public")
        with mock.patch(self.PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = self.c[self.bob.pk].post(f"/api/v2/communaute/publications/{o.pk}/republier/", {"texte": "Gloire à Dieu !"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        d = r.json()
        self.assertEqual((d["texte"], d["auteur"]["nom"], d["origine"]["auteur"]["nom"], d["origine"]["texte"]),
                         ("Gloire à Dieu !", "Bob", "Awa", "Témoignage de guérison"))
        self.assertEqual((push.call_args.args[0], push.call_args.kwargs["data"]), ([self.awa.pk], {"type": "REPUBLICATION", "publication": o.pk}))
        # Republier la republication : c'est l'original qui est republié (auteur d'origine conservé)
        r2 = self.c[self.carla.pk].post(f"/api/v2/communaute/publications/{d['id']}/republier/", {}, format="json").json()
        self.assertEqual(r2["origine"]["id"], o.pk)
        c = self.c[self.awa.pk].get(f"/api/v2/communaute/publications/{o.pk}/").json()["compteurs"]
        self.assertEqual((c["republications"], c["partages"]), (2, 2))
        # Préférence désactivée : plus de notification ; republier sa propre publication non plus
        self.c[self.awa.pk].patch("/api/v2/communaute/preferences/", {"notif_republications": False}, format="json")
        with mock.patch(self.PUSH) as push, self.captureOnCommitCallbacks(execute=True):
            self.c[self.bob.pk].post(f"/api/v2/communaute/publications/{o.pk}/republier/", {}, format="json")
            self.c[self.awa.pk].post(f"/api/v2/communaute/publications/{o.pk}/republier/", {}, format="json")
        push.assert_not_called()

    def test_visibilite_jamais_elargie(self):
        url = lambda o: f"/api/v2/communaute/publications/{o.pk}/republier/"  # noqa: E731
        assemblee = self.pub(visibilite="assemblee")
        self.assertEqual(self.c[self.carla.pk].post(url(assemblee), {}, format="json").status_code, 404)  # autre assemblée : invisible
        r = self.c[self.bob.pk].post(url(assemblee), {"visibilite": "public"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        r = r.json()
        self.assertEqual(r["visibilite"], "assemblee")
        membres = self.pub(visibilite="tous")
        self.assertEqual(self.c[self.bob.pk].post(url(membres), {"visibilite": "public"}, format="json").json()["visibilite"], "tous")
        from communaute.models import Adhesion, Groupe
        prive = Groupe.objects.create(nom="Intercesseurs", visibilite="prive")
        public = Groupe.objects.create(nom="Jeunesse", visibilite="public")
        for g in (prive, public):
            for u in (self.awa, self.bob):
                Adhesion.objects.create(groupe=g, user=u, statut="actif")
        dans_prive = self.pub(groupe=prive)
        self.assertEqual(self.c[self.bob.pk].post(url(dans_prive), {}, format="json").status_code, 403)
        self.assertEqual(self.c[self.bob.pk].post(url(dans_prive), {"groupe": public.pk}, format="json").status_code, 403)
        self.assertEqual(self.c[self.bob.pk].post(url(dans_prive), {"groupe": prive.pk}, format="json").status_code, 201)
        self.assertEqual(self.c[self.bob.pk].post(f"/api/v2/communaute/publications/{dans_prive.pk}/partage/", {"canal": "whatsapp"},
                                                  format="json").status_code, 403)  # pas de partage externe
        self.assertEqual(self.c[self.carla.pk].post(url(membres), {"groupe": prive.pk}, format="json").status_code, 403)  # non membre

    def test_republier_une_republication_exige_de_voir_l_original(self):
        from communaute.models import Blocage
        o = self.pub(visibilite="tous")
        r = self.c[self.bob.pk].post(f"/api/v2/communaute/publications/{o.pk}/republier/", {}, format="json").json()
        Blocage.objects.create(bloqueur=self.awa, bloque=self.carla)  # Carla ne voit plus les publications d'Awa
        rep = self.c[self.carla.pk].post(f"/api/v2/communaute/publications/{r['id']}/republier/", {}, format="json")
        self.assertEqual(rep.status_code, 403, rep.content)
        self.assertFalse(Publication.objects.filter(auteur=self.carla, origine=o).exists())

    def test_lien_public_sans_identifiant_d_auteur(self):
        from rbac.models import FeatureFlag
        FeatureFlag.objects.update_or_create(code="reseau_social", defaults={"enabled": True})
        o = self.pub(visibilite="public")
        r = self.c[self.bob.pk].post(f"/api/v2/communaute/publications/{o.pk}/republier/", {"visibilite": "public"}, format="json").json()
        d = APIClient().get(f"/api/v2/portail/publications/{r['id']}/").json()
        self.assertEqual((set(d["auteur"]), set(d["origine"]["auteur"])), ({"nom", "photo", "eglise"}, {"nom", "photo", "eglise"}))

    def test_vues_liste_attendue(self):
        o = self.pub(visibilite="tous")
        r = self.c[self.bob.pk].post("/api/v2/communaute/vues/", {"ids": str(o.pk)}, format="json")
        self.assertEqual(r.json()["enregistrees"], 0)  # chaîne refusée (jamais lue caractère par caractère)
        self.assertEqual(self.c[self.bob.pk].post("/api/v2/communaute/vues/", {"ids": [o.pk]}, format="json").json()["enregistrees"], 1)

    def test_origine_masquee_ou_supprimee(self):
        o = self.pub(visibilite="tous")
        r = self.c[self.bob.pk].post(f"/api/v2/communaute/publications/{o.pk}/republier/", {"texte": "À lire"}, format="json").json()
        Publication.objects.filter(pk=o.pk).update(masque=True)
        d = self.c[self.carla.pk].get(f"/api/v2/communaute/publications/{r['id']}/").json()
        self.assertEqual((d["origine"]["indisponible"], "texte" in d["origine"]), (True, False))
        o.delete()
        d = self.c[self.carla.pk].get(f"/api/v2/communaute/publications/{r['id']}/").json()
        self.assertEqual(d["origine"], {"indisponible": True, "motif": "La publication d'origine a été supprimée."})

    def test_partages_vues_et_canaux(self):
        o = self.pub(visibilite="tous")
        for canal, attendu in (("whatsapp", 201), ("copie", 201), ("messagerie", 201), ("pigeon", 400)):
            self.assertEqual(self.c[self.bob.pk].post(f"/api/v2/communaute/publications/{o.pk}/partage/", {"canal": canal},
                                                      format="json").status_code, attendu, canal)
        for client in (self.c[self.bob.pk], self.c[self.bob.pk], self.c[self.carla.pk], self.c[self.awa.pk]):
            client.post("/api/v2/communaute/vues/", {"ids": [o.pk, 999999]}, format="json")
        c = self.c[self.awa.pk].get("/api/v2/communaute/fil/?pagination=curseur").json()["results"][0]["compteurs"]
        self.assertEqual(c, {"vues": 2, "republications": 0, "partages": 3})  # l'auteur ne compte pas ses vues

    def test_lecture_sans_compte_seulement_si_publique(self):
        public = self.pub(visibilite="public", texte="Annonce : culte de louange samedi")
        anonyme = APIClient()
        r = anonyme.get(f"/api/v2/portail/publications/{public.pk}/", HTTP_X_VISITEUR="v" * 32)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(set(r.json()["auteur"]), {"nom", "photo", "eglise"})
        self.assertNotIn("est_auteur", r.json())
        anonyme.get(f"/api/v2/portail/publications/{public.pk}/", HTTP_X_VISITEUR="v" * 32)  # même visiteur : une vue
        self.assertEqual(anonyme.get(f"/api/v2/portail/publications/{public.pk}/").json()["compteurs"]["vues"], 1)
        from communaute.models import Groupe
        for o in (self.pub(visibilite="tous"), self.pub(visibilite="assemblee"), self.pub(visibilite="public", masque=True),
                  self.pub(visibilite="public", groupe=Groupe.objects.create(nom="G", visibilite="public"))):
            self.assertEqual(anonyme.get(f"/api/v2/portail/publications/{o.pk}/").status_code, 404, o.visibilite)
        FeatureFlag.objects.filter(code="reseau_social").update(enabled=False)
        self.assertEqual(anonyme.get(f"/api/v2/portail/publications/{public.pk}/").status_code, 404)

    def test_open_graph_du_lien_permanent(self):
        from django.test import RequestFactory

        from portail.seo import meta_pour
        public = self.pub(visibilite="public", texte="Louange : https://youtu.be/5pr_hXqxhcs")
        reservee = self.pub(visibilite="tous", texte="Sujet très personnel")
        req = RequestFactory().get("/")
        with mock.patch("communaute.tasks.recuperer_apercu.delay"):
            m = meta_pour(req, f"p/{public.pk}")
        self.assertEqual((m.titre, m.indexable, m.type_og), ("Awa sur Alliance Connect", False, "article"))
        self.assertIn("Louange", m.description)
        self.assertEqual(m.image, "https://i.ytimg.com/vi/5pr_hXqxhcs/hqdefault.jpg")
        m = meta_pour(req, f"p/{reservee.pk}")
        self.assertNotIn("personnel", m.description + m.corps)
        self.assertNotIn("Awa", m.titre + m.corps)
        self.assertEqual(m.titre, "Publication de la communauté")

    def test_commentaire_respecte_les_preferences(self):
        o = self.pub(visibilite="tous")
        self.c[self.awa.pk].patch("/api/v2/communaute/preferences/", {"notif_commentaires": False}, format="json")
        self.assertEqual(self.c[self.awa.pk].get("/api/v2/communaute/preferences/").json(),
                         {"notif_republications": True, "notif_commentaires": False})
        with mock.patch(self.PUSH) as push, self.captureOnCommitCallbacks(execute=True):
            self.c[self.bob.pk].post(f"/api/v2/communaute/publications/{o.pk}/commentaires/", {"texte": "Amen"}, format="json")
        push.assert_not_called()


class ReactionsTests(TestCase):
    """Quatre réactions (Amen, J'aime, Je prie, Acclamer = CLAP) sur publications, commentaires et stories ; les
    anciennes réactions restent valides."""

    def setUp(self):
        FeatureFlag.objects.filter(code__in=["reseau_social", "stories"]).update(enabled=True)
        self.awa, self.bob = make_user("awa.reac"), make_user("bob.reac")
        self.c = APIClient()
        self.c.force_authenticate(self.bob)

    def test_acclamer_et_anciennes_reactions(self):
        from communaute.models import Commentaire, Reaction
        p = Publication.objects.create(auteur=self.awa, texte="Victoire !")
        Reaction.objects.create(publication=p, user=self.awa, type="amen")  # ancienne réaction conservée
        r = self.c.post(f"/api/v2/communaute/publications/{p.pk}/reaction/", {"type": "clap"}, format="json")
        self.assertEqual(r.json(), {"ma_reaction": "clap"})
        d = self.c.get(f"/api/v2/communaute/publications/{p.pk}/").json()
        self.assertEqual((d["reactions"], d["ma_reaction"]), ({"amen": 1, "clap": 1}, "clap"))
        self.assertEqual(self.c.post(f"/api/v2/communaute/publications/{p.pk}/reaction/", {"type": "feu"}, format="json").status_code, 400)
        com = Commentaire.objects.create(publication=p, auteur=self.awa, texte="Amen")
        url = f"/api/v2/communaute/commentaires/{com.pk}/reaction/"
        self.assertEqual(self.c.post(url, {"type": "priere"}, format="json").json(), {"reactions": {"priere": 1}, "ma_reaction": "priere"})
        self.assertEqual(self.c.post(url, {"type": "clap"}, format="json").json(), {"reactions": {"clap": 1}, "ma_reaction": "clap"})
        liste = self.c.get(f"/api/v2/communaute/publications/{p.pk}/commentaires/").json()
        self.assertEqual((liste[0]["reactions"], liste[0]["ma_reaction"]), ({"clap": 1}, "clap"))
        self.assertEqual(self.c.delete(url).json(), {"reactions": {}, "ma_reaction": None})

"""« Connais ton Église » (INN-31) : texte enrichi sûr, références bibliques, import idempotent, flux éditorial,
API publique (versions publiées seulement), administration RBAC."""
import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from abmci.factories import make_eglise, make_user
from rbac.models import AccessRole, FeatureFlag, RoleAssignment

from . import balisage
from .models import Article, Dirigeant, Media, Ministere, Rubrique, Statut
from .references import trouver

MEDIA = tempfile.mkdtemp(prefix="abmci-inn31-")


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


def role(user, *perms, portee="national", eglise=None):
    r, _ = AccessRole.objects.get_or_create(code=f"test-{'-'.join(p.split('.')[1] for p in perms)}-{portee}",
                                            defaults={"name": "Test", "portee": portee, "permissions": list(perms)})
    RoleAssignment.objects.create(user=user, role=r, eglise=eglise)
    return user


def png(exif=False):
    buf = io.BytesIO()
    img = Image.new("RGB", (40, 30), "navy")
    if exif:
        e = Image.Exif()
        e[0x010F] = "Fabricant secret"
        img.save(buf, "JPEG", exif=e)
        return SimpleUploadedFile("photo.jpg", buf.getvalue(), content_type="image/jpeg")
    img.save(buf, "PNG")
    return SimpleUploadedFile("photo.png", buf.getvalue(), content_type="image/png")


class BalisageTests(TestCase):
    def test_nettoyage_html_scripts_liens_et_publicites(self):
        sale = ("Bienvenue <script>alert(1)</script><b>ABMCI</b>\n"
                "https://www.high-endrolex.com/27\n"
                "je replica watches les nuages\n"
                "[Notre chaîne](https://youtube.com/c/EGLISEABMCI) et [promo](https://evil.example/x)\n"
                "&lt;img src=x onerror=alert(1)&gt;‮attaque\n"
                "Voir https://abmci.com/don")
        propre = balisage.nettoyer(sale)
        self.assertNotIn("<", propre)
        self.assertNotIn("script", propre.lower().replace("alert(1)", ""))
        self.assertNotIn("rolex", propre)
        self.assertNotIn("replica", propre)
        self.assertNotIn("evil.example", propre)
        self.assertIn("promo", propre)  # texte du lien conservé, lien retiré
        self.assertIn("[Notre chaîne](https://youtube.com/c/EGLISEABMCI)", propre)
        self.assertIn("https://abmci.com/don", propre)
        self.assertNotIn("‮", propre)

    def test_html_importe_vers_balisage(self):
        html_source = ("<h2>Qui sommes nous?</h2><p>Les <strong>Églises</strong> ABMCI <a href='https://abmci.com/'>"
                       "site</a> <a href='https://www.watchesbuy.to/'>replica watches</a></p><iframe src='x'></iframe>"
                       "<ul><li>Un</li><li>Deux</li></ul><style>p{}</style><script>vol()</script>")
        texte = balisage.html_vers_balisage(html_source)
        self.assertIn("## Qui sommes nous?", texte)
        self.assertIn("**Églises**", texte)
        self.assertIn("[site](https://abmci.com/)", texte)
        self.assertIn("- Un", texte)
        for interdit in ("watches", "iframe", "vol()", "p{}"):
            self.assertNotIn(interdit, texte)

    def test_blocs_et_references_cliquables(self):
        blocs = balisage.en_blocs("## Doctrine\nNous croyons. Jean 3 :16 ; 15 :26.\n\n- **Psaumes 23:1**\n"
                                  "> citation\n\n[Lien](https://evil.example/)")
        self.assertEqual([b["type"] for b in blocs], ["titre", "paragraphe", "liste", "citation", "paragraphe"])
        refs = [n["ref"] for n in blocs[1]["contenu"] if n["t"] == "ref"]
        self.assertEqual(refs, [{"livre": "Jean", "chapitre": 3, "verset": 16, "fin": None},
                                {"livre": "Jean", "chapitre": 15, "verset": 26, "fin": None}])
        self.assertEqual(blocs[2]["elements"][0][0]["t"], "ref")
        self.assertEqual(blocs[4]["contenu"], [{"t": "texte", "v": "Lien"}])  # lien hors liste blanche : texte seul

    def test_references_de_la_confession_de_foi(self):
        texte = ("Psaumes 119 :160 – Proverbes 30:5a – 2 Timothée 3 :16-17 ; Mathieu 28 :19 ; Jean 10 :30 ; 15 :26 ; "
                 "1Corinthiens 15 :3-7 ; Hébreux 2 :9, 14-16 ; Esaïe 14 :12-15 ; Jude 14 :15 ; Apocalypse 20 : 4-7")
        libelles = [f"{r['livre']} {r['chapitre']}:{r['verset']}{'-' + str(r['fin']) if r['fin'] else ''}"
                    for _, _, _, r in trouver(texte)]
        self.assertEqual(libelles, ["Psaumes 119:160", "Proverbes 30:5", "2 Timothée 3:16-17", "Matthieu 28:19",
                                    "Jean 10:30", "Jean 15:26", "1 Corinthiens 15:3-7", "Hébreux 2:9",
                                    "Ésaïe 14:12-15", "Jude 1:14-15", "Apocalypse 20:4-7"])

    def test_youtube_seulement(self):
        self.assertEqual(balisage.identifiant_youtube("https://youtu.be/UcBDOBt47Mc"), "UcBDOBt47Mc")
        self.assertEqual(balisage.identifiant_youtube("https://www.youtube.com/watch?v=AsvVp4y5BZc&t=3"), "AsvVp4y5BZc")
        self.assertIsNone(balisage.identifiant_youtube("https://vimeo.com/123"))
        self.assertIsNone(balisage.identifiant_youtube("http://youtube.com/watch?v=AsvVp4y5BZc"))


@override_settings(MEDIA_ROOT=MEDIA)
class ImportTests(TestCase):
    def test_import_idempotent_non_publie_images_propres(self):
        call_command("importer_connais_ton_eglise", verbosity=0, stdout=io.StringIO())
        compte = {m.__name__: m.objects.count() for m in (Rubrique, Article, Dirigeant, Ministere, Media)}
        self.assertEqual(compte, {"Rubrique": 15, "Article": 11, "Dirigeant": 2, "Ministere": 5, "Media": 6})
        self.assertFalse(Rubrique.objects.exclude(version_publiee=None).exists())
        self.assertEqual(set(Rubrique.objects.values_list("statut", flat=True)), {Statut.EN_VALIDATION})
        doctrine = Rubrique.objects.get(code="doctrine")
        self.assertEqual(doctrine.articles.count(), 8)
        self.assertTrue(all(a.source_url.startswith("https://abmci.com") for a in doctrine.articles.all()))
        photo = Dirigeant.objects.get(cle_import="dirigeant/alexandre-amazou").photo
        self.assertFalse(Image.open(photo.path).getexif())
        # Les médias cités par clé dans les textes sont résolus en identifiants
        self.assertRegex(Rubrique.objects.get(code="dirigeants").introduction, r"\(media:\d+\)")

        sortie = io.StringIO()
        call_command("importer_connais_ton_eglise", stdout=sortie)
        self.assertIn("créés : 0 · mis à jour : 0 · inchangés : 39", sortie.getvalue())
        self.assertEqual(Article.objects.count(), 11)

        # Un contenu retouché par la rédaction n'est pas écrasé par une ré-importation
        a = doctrine.articles.get(slug="saint-esprit")
        a.resume = "Résumé revu par la communication"
        a.save()
        sortie = io.StringIO()
        call_command("importer_connais_ton_eglise", stdout=sortie)
        a.refresh_from_db()
        self.assertEqual(a.resume, "Résumé revu par la communication")
        self.assertIn("conservés (modifiés par la rédaction) : 1", sortie.getvalue())


@override_settings(MEDIA_ROOT=MEDIA)
class FluxEtApiTests(TestCase):
    def setUp(self):
        self.redacteur = role(make_user("redac"), "communication.view", "communication.create", "communication.update")
        self.validateur = role(make_user("valid"), "communication.view", "communication.manage", "communication.update")
        self.local = role(make_user("local"), "communication.view", "communication.create", "communication.update",
                          "communication.manage", portee="assemblee", eglise=make_eglise("Cocody"))
        self.fidele = make_user("fidele")

    def api(self, user=None):
        c = APIClient()
        if user:
            c.force_authenticate(user)
        return c

    def activer(self, actif=True):
        FeatureFlag.objects.filter(code="connais_eglise").update(enabled=actif)

    def creer_rubrique(self):
        r = self.api(self.redacteur).post("/api/v2/console/eglise/rubriques/", {
            "code": "doctrine", "titre": "Notre doctrine", "introduction": "Nous croyons. Jean 3 :16 <script>x</script>",
            "icone": "menu_book"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["id"]

    def test_droits_de_l_administration(self):
        self.assertEqual(self.api(self.fidele).get("/api/v2/console/eglise/").status_code, 403)
        lecteur = role(make_user("lecteur"), "communication.view")
        self.assertEqual(self.api(lecteur).get("/api/v2/console/eglise/").status_code, 200)
        self.assertEqual(self.api(lecteur).post("/api/v2/console/eglise/rubriques/", {"code": "x", "titre": "X"},
                                                format="json").status_code, 403)
        # Portée par assemblée : contenus nationaux non modifiables
        self.assertEqual(self.api(self.local).post("/api/v2/console/eglise/rubriques/", {"code": "x", "titre": "X"},
                                                   format="json").status_code, 403)

    def test_flux_redaction_validation_publication(self):
        pk = self.creer_rubrique()
        self.activer()
        public = lambda: self.api().get("/api/v2/eglise/").json()["rubriques"]  # noqa: E731
        self.assertEqual(public(), [])  # brouillon : invisible
        url = f"/api/v2/console/eglise/rubriques/{pk}/"
        self.assertEqual(self.api(self.redacteur).post(url + "publier/").status_code, 403)  # pas de droit de validation
        self.assertEqual(self.api(self.redacteur).post(url + "soumettre/").status_code, 200)
        # L'auteur de la soumission ne peut pas valider lui-même
        auto = role(make_user("auto"), "communication.view", "communication.update", "communication.manage")
        self.api(auto).post(url + "renvoyer/", {"commentaire": "À revoir"}, format="json")
        self.api(auto).post(url + "soumettre/")
        r = self.api(auto).post(url + "publier/")
        self.assertEqual(r.status_code, 400)
        self.assertIn("autre personne", r.json()["detail"])
        self.assertEqual(self.api(self.validateur).post(url + "publier/").status_code, 200)
        rubriques = public()
        self.assertEqual(len(rubriques), 1)
        self.assertNotIn("script", str(rubriques[0]))
        self.assertTrue(any(n["t"] == "ref" for b in rubriques[0]["introduction"] for n in b.get("contenu", [])))

        # Modifier la version de travail ne change pas le public avant une nouvelle validation
        self.api(self.redacteur).patch(url, {"titre": "Ce que nous croyons"}, format="json")
        self.assertEqual(Rubrique.objects.get(pk=pk).statut, Statut.BROUILLON)
        self.assertEqual(public()[0]["titre"], "Notre doctrine")
        self.api(self.redacteur).post(url + "soumettre/")
        self.api(self.validateur).post(url + "publier/")
        self.assertEqual(public()[0]["titre"], "Ce que nous croyons")

        # Historique (création, modifications, publication) et archivage
        historique = self.api(self.redacteur).get(url + "historique/").json()
        self.assertGreaterEqual(len(historique), 4)
        self.assertEqual(historique[-1]["type"], "Création")
        self.api(self.validateur).post(url + "archiver/")
        self.assertEqual(public(), [])

    def test_article_publie_seulement_dans_une_rubrique_publiee(self):
        rpk = self.creer_rubrique()
        r = self.api(self.redacteur).post("/api/v2/console/eglise/articles/", {
            "rubrique": rpk, "titre": "Le Saint-Esprit", "slug": "saint-esprit",
            "contenu": "Jean 3 :5 ; 14 :16-17", "video_url": "https://vimeo.com/1"}, format="json")
        self.assertEqual(r.status_code, 400)  # vidéo non YouTube refusée
        apk = self.api(self.redacteur).post("/api/v2/console/eglise/articles/", {
            "rubrique": rpk, "titre": "Le Saint-Esprit", "slug": "saint-esprit",
            "contenu": "Jean 3 :5 ; 14 :16-17"}, format="json").json()["id"]
        self.api(self.redacteur).post(f"/api/v2/console/eglise/articles/{apk}/soumettre/")
        r = self.api(self.validateur).post(f"/api/v2/console/eglise/articles/{apk}/publier/")
        self.assertEqual(r.status_code, 400)
        self.api(self.redacteur).post(f"/api/v2/console/eglise/rubriques/{rpk}/soumettre/")
        self.api(self.validateur).post(f"/api/v2/console/eglise/rubriques/{rpk}/publier/")
        self.assertEqual(self.api(self.validateur).post(f"/api/v2/console/eglise/articles/{apk}/publier/").status_code,
                         200)
        self.activer()
        article = self.api().get("/api/v2/eglise/rubriques/doctrine/").json()["articles"][0]
        self.assertEqual([r["livre"] for r in article["references"]], ["Jean", "Jean"])

    def test_api_publique_drapeau_apercu_etag_recherche(self):
        call_command("importer_connais_ton_eglise", verbosity=0, stdout=io.StringIO())
        for m in (Rubrique, Article, Dirigeant, Ministere, Media):
            for o in m.objects.all():
                o.publier(self.validateur)
        # Drapeau désactivé : public refusé, aperçu pour la communication (session de la console)
        self.assertEqual(self.api().get("/api/v2/eglise/").status_code, 404)
        c = APIClient()
        c.force_login(self.redacteur)
        self.assertEqual(c.get("/api/v2/eglise/").status_code, 200)
        self.activer()
        r = self.api().get("/api/v2/eglise/")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(len(d["rubriques"]), 15)
        self.assertEqual([x["nom"] for x in d["dirigeants"]], ["Bishop Alexandre AMAZOU", "Pasteure Laurette AMAZOU"])
        self.assertTrue(d["dirigeants"][0]["photo"].startswith("http"))
        abmci_tv = next(x for x in d["rubriques"] if x["code"] == "abmci-tv")
        self.assertEqual([b["genre"] for b in abmci_tv["introduction"] if b["type"] == "media"], ["video", "video"])
        self.assertEqual(self.api().get("/api/v2/eglise/", HTTP_IF_NONE_MATCH=r["ETag"]).status_code, 304)
        res = self.api().get("/api/v2/eglise/recherche/", {"q": "saint esprit"}).json()["resultats"]
        self.assertEqual(res[0]["ancre"], "saint-esprit")
        self.assertEqual(self.api().get("/api/v2/eglise/rubriques/inconnue/").status_code, 404)
        # Seule la version publiée est exposée
        a = Article.objects.get(slug="saint-esprit")
        a.titre = "Brouillon non validé"
        a.save()
        self.assertNotIn("Brouillon non validé", str(self.api().get("/api/v2/eglise/").json()))

    def test_images_televersees_reencodees_et_validees(self):
        r = self.api(self.redacteur).post("/api/v2/console/eglise/dirigeants/", {
            "nom": "Test", "fonction": "Pasteur", "photo": SimpleUploadedFile("x.png", b"pas une image")},
            format="multipart")
        self.assertEqual(r.status_code, 400)
        r = self.api(self.redacteur).post("/api/v2/console/eglise/dirigeants/", {
            "nom": "Test", "fonction": "Pasteur", "photo": png(exif=True)}, format="multipart")
        self.assertEqual(r.status_code, 201, r.content)
        d = Dirigeant.objects.get(pk=r.json()["id"])
        self.assertFalse(Image.open(d.photo.path).getexif())
        self.assertRegex(d.photo.name, r"^connais-eglise/dirigeants/[0-9a-f]{32}\.jpg$")

    def test_reorganisation_et_apercu(self):
        ids = [self.api(self.redacteur).post("/api/v2/console/eglise/ministeres/", {
            "nom": n, "slug": n.lower()}, format="json").json()["id"] for n in ("Yalduph", "Beriyth", "Yakhol")]
        r = self.api(self.redacteur).post("/api/v2/console/eglise/ministeres/ordre/", {"ids": ids[::-1]}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(list(Ministere.objects.order_by("ordre").values_list("pk", flat=True)), ids[::-1])
        r = self.api(self.redacteur).post("/api/v2/console/eglise/apercu/", {
            "texte": "## Titre\nVoir Jean 3:16 <script>x</script> [pub](https://evil.example)"}, format="json").json()
        self.assertTrue(r["nettoye"])
        self.assertEqual(r["references"], [{"livre": "Jean", "chapitre": 3, "verset": 16, "fin": None}])
        self.assertEqual(r["blocs"][0]["type"], "titre")


@override_settings(MEDIA_ROOT=MEDIA)
class PortailSeoTests(TestCase):
    def test_pages_portail_referencees_seulement_si_actif_et_publie(self):
        FeatureFlag.objects.filter(code="portail").update(enabled=True)
        call_command("importer_connais_ton_eglise", verbosity=0, stdout=io.StringIO())
        validateur = make_user("seo-valid")
        r = Rubrique.objects.get(code="doctrine")
        r.publier(validateur)
        for a in r.articles.all():
            a.publier(validateur)
        self.assertEqual(self.client.get("/portail/eglise/doctrine").status_code, 404)
        FeatureFlag.objects.filter(code="connais_eglise").update(enabled=True)
        page = self.client.get("/portail/eglise/doctrine").content.decode()
        self.assertIn("<title>Notre doctrine", page)
        self.assertIn("Le Saint-Esprit", page)
        self.assertEqual(self.client.get("/portail/eglise/histoire").status_code, 404)  # non publiée
        self.assertIn("/portail/eglise/doctrine", self.client.get("/portail/sitemap.xml").content.decode())
        self.assertTrue(self.client.get("/api/v2/public/accueil/").json()["modules"]["eglise"])

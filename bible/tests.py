"""Bible 2.0 (INN-32) : lecteurs de formats, import idempotent, licences, correspondances de versification,
intégrité, API publiques, synchronisation privée, administration, verset du jour programmé."""
import io
import json
import shutil
import sqlite3
import tempfile
import uuid
import zipfile
from datetime import timedelta
from unittest import mock

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from fidele.models import BibleVerse, BibleVersion
from rbac.models import AccessRole, RoleAssignment

from .correspondances import convertir, deriver
from .importeurs import ErreurImport, importer, lire, lire_usfm, lire_usx, verifier_integrite
from .models import FavoriBible, ImportBible, NoteBible, ReferenceCroisee, StatistiqueBible, SurlignageBible

PRIVE = tempfile.mkdtemp(prefix="abmci-bible-prive-")

USFM = r"""\id JHN Test
\h Jean
\mt1 Évangile selon Jean
\c 1
\s1 La Parole
\p
\v 1 Au commencement était la \w Parole|strong="G3056"\w*\f + \fr 1.1 \ft note\f*, et la Parole était avec \nd Dieu\nd*.
\v 2 Elle était au commencement avec Dieu.\x - \xo 1.2 \xt Gn 1.1\x*
\q1
\v 3 Toutes choses ont été faites par elle,
\q2 et rien n'a été fait sans elle.
\c 3
\v 16 Car Dieu a tant aimé le monde \add qu'il\add* a donné son Fils unique.
"""
USX = b"""<?xml version="1.0" encoding="utf-8"?><usx version="3.0"><book code="PSA" style="id"/>
<chapter number="23" style="c" sid="PSA 23"/><para style="d">Psaume de David.</para>
<para style="q1"><verse number="1" style="v" sid="PSA 23:1"/>L'Eternel est mon <char style="w">berger</char>
<note caller="+" style="f">note</note>: je ne manquerai de rien.<verse eid="PSA 23:1"/></para>
<para style="q1"><verse number="2" style="v" sid="PSA 23:2"/>Il me fait reposer.<verse eid="PSA 23:2"/></para></usx>"""


def edition(code="TST", langue="fr", licence="domaine_public", publiee=True, **extra):
    """Fiche d'édition (le catalogue créé par migration contient déjà LSG, KJV, NIV…)."""
    v, _ = BibleVersion.objects.update_or_create(code=code, defaults={
        "name": f"Édition {code}", "language": langue, "licence": licence, "publiee": publiee,
        "api_historique": False, "telechargeable": False, **extra})
    return v


def role(user, *perms):
    r = AccessRole.objects.create(code=f"bible-{user.username}", name="Test", portee="national", permissions=list(perms))
    RoleAssignment.objects.create(user=user, role=r)
    return user


def tearDownModule():
    shutil.rmtree(PRIVE, ignore_errors=True)


class LecteursTests(TestCase):
    def test_usfm_texte_propre_sans_notes_ni_balises(self):
        v = {(c, ch, n): t for c, ch, n, t in lire_usfm(USFM)}
        self.assertEqual(v[("JHN", 1, 1)], "Au commencement était la Parole, et la Parole était avec Dieu.")
        self.assertEqual(v[("JHN", 1, 2)], "Elle était au commencement avec Dieu.")
        self.assertEqual(v[("JHN", 1, 3)], "Toutes choses ont été faites par elle, et rien n'a été fait sans elle.")
        self.assertEqual(v[("JHN", 3, 16)], "Car Dieu a tant aimé le monde qu'il a donné son Fils unique.")
        self.assertEqual(lire_usfm("\\id GLO glossaire\n\\c 1\n\\v 1 x"), [])  # hors canon : ignoré

    def test_usx_json_sqlite_vpl_et_archive_zip(self):
        self.assertEqual(lire_usx(USX), [("PSA", 23, 1, "L'Eternel est mon berger : je ne manquerai de rien."),
                                         ("PSA", 23, 2, "Il me fait reposer.")])
        plat = json.dumps([{"book": "Jean", "chapter": 3, "verse": 16, "text": "Car Dieu…"}])
        imbrique = json.dumps({"books": [{"name": "John", "chapters": [{"chapter": 1, "verses": [{"verse": 1, "text": "In the beginning"}]}]}]})
        self.assertEqual(lire("json", "a.json", plat.encode()), [("JHN", 3, 16, "Car Dieu…")])
        self.assertEqual(lire("json", "b.json", imbrique.encode()), [("JHN", 1, 1, "In the beginning")])
        with tempfile.NamedTemporaryFile(suffix=".sqlite") as f:
            base = sqlite3.connect(f.name)
            base.execute("CREATE TABLE verses (verseID TEXT, canon_order TEXT, book TEXT, chapter TEXT, startVerse TEXT, endVerse TEXT, verseText TEXT)")
            base.execute("INSERT INTO verses VALUES ('GN1_1','002_1_1','GEN','1','1','1','Au commencement, Dieu créa.')")
            base.commit()
            base.close()
            self.assertEqual(lire("sqlite", "b.sqlite", open(f.name, "rb").read()), [("GEN", 1, 1, "Au commencement, Dieu créa.")])
        vpl = 'INSERT INTO verses VALUES ("GN1_1","002_1_1","GEN","1","1","1","Au commencement. ");'
        self.assertEqual(lire("vpl", "x.sql", vpl.encode()), [("GEN", 1, 1, "Au commencement.")])
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("44JHN.usfm", USFM)
            z.writestr("../evil.usfm", "\\id GEN\n\\c 1\n\\v 1 piège")
            z.writestr("copr.htm", "<html>")
        lignes = lire("usfm", "bible.zip", archive.getvalue())
        self.assertEqual({c for c, *_ in lignes}, {"JHN"})  # chemin relatif « ../ » ignoré


@override_settings(PRIVATE_MEDIA_ROOT=PRIVE)
class ImportEtIntegriteTests(TestCase):
    def test_import_idempotent_mise_a_jour_retrait_et_licence(self):
        v = edition()
        bilan = importer(v, lire_usfm(USFM))
        self.assertEqual((bilan["ajoutes"], bilan["total"]), (4, 4))
        etag = v.etag
        self.assertEqual(importer(v, lire_usfm(USFM))["inchanges"], 4)  # rejouer : aucun changement
        v.refresh_from_db()
        self.assertEqual(v.etag, etag)
        modifie = [l if l[2] != 2 else (*l[:3], "Elle était avec Dieu.") for l in lire_usfm(USFM) if l[2] != 3]
        bilan = importer(v, modifie)
        self.assertEqual((bilan["modifies"], bilan["retires"], bilan["total"]), (1, 1, 3))
        x = BibleVerse.objects.get(version=v, book_code="JHN", chapter=3, verse=16)
        self.assertEqual(x.book, "Jean")  # nom Louis Segond pour les API historiques
        with self.assertRaises(ErreurImport):
            importer(edition("NIV", "en", licence="licence_requise", publiee=False), [("JHN", 3, 16, "For God…")])

    def test_correspondances_et_integrite(self):
        # Édition à numérotation hébraïque pour Joël (4 chapitres) et titres de psaumes numérotés
        v = edition("HEB")
        lignes = [("JOL", c, n, "x") for c, nb in enumerate([20, 27, 5, 21], 1) for n in range(1, nb + 1)]
        lignes += [("PSA", 51, n, "y") for n in range(1, 22)]
        importer(v, lignes)
        deriver(v)
        self.assertEqual(convertir("KJV", "HEB", "JOL", 2, 28), (3, 1))
        self.assertEqual(convertir("KJV", "HEB", "JOL", 3, 21), (4, 21))
        self.assertEqual(convertir("HEB", "KJV", "JOL", 3, 5), (2, 32))
        self.assertEqual(convertir("KJV", "HEB", "PSA", 51, 1), (51, 3))
        self.assertIsNone(convertir("HEB", "KJV", "PSA", 51, 1))  # titre numéroté : sans équivalent
        r = verifier_integrite(v)
        self.assertFalse(v.integrite_ok)
        self.assertIn("64 livre(s) manquant(s)", r["erreurs"])
        self.assertEqual(r["correspondances"]["JOL"], "renumérotation")


@override_settings(PRIVATE_MEDIA_ROOT=PRIVE)
class ApiPubliqueTests(TestCase):
    def setUp(self):
        self.lsg = edition("LSG", telechargeable=True, api_historique=True)
        importer(self.lsg, lire_usfm(USFM) + lire_usx(USX))
        self.kjv = edition("KJV", "en", telechargeable=False)
        importer(self.kjv, [("JHN", 1, 1, "In the beginning was the Word"), ("JHN", 3, 16, "For God so loved the world"),
                            ("PSA", 23, 1, "The LORD is my shepherd; I shall not want."),
                            ("1JN", 4, 8, "He that loveth not knoweth not God; for God is love."),
                            ("1JN", 4, 19, "We love him, because he first loved us.")])
        edition("NIV", "en", licence="licence_requise", publiee=False)
        self.c = APIClient()

    def test_editions_lecture_comparaison(self):
        editions = {e["code"]: e for e in self.c.get("/api/v2/bible/versions/").json()}
        self.assertTrue(editions["LSG"]["disponible"] and editions["LSG"]["telechargeable"])
        self.assertFalse(editions["NIV"]["disponible"])
        self.assertIn("licence", editions["NIV"]["mention"])
        livres = self.c.get("/api/v2/bible/KJV/livres/").json()
        self.assertEqual([(l["code"], l["nom"]) for l in livres], [("PSA", "Psalms"), ("JHN", "John"), ("1JN", "1 John")])
        ch = self.c.get("/api/v2/bible/LSG/Jean/3/").json()
        self.assertEqual((ch["livre"], ch["versets"][0]["numero"]), ("JHN", 16))
        self.assertEqual(ch["precedent"], {"livre": "JHN", "nom": "Jean", "nom_fr": "Jean", "chapitre": 1})
        self.assertEqual(self.c.get("/api/v2/bible/NIV/JHN/3/").status_code, 404)
        cmp = self.c.get("/api/v2/bible/comparer/", {"versions": "LSG,KJV", "livre": "JHN", "chapitre": 3}).json()
        self.assertEqual(cmp["lignes"][0]["textes"]["KJV"]["texte"], "For God so loved the world")
        self.assertEqual(StatistiqueBible.objects.get(version="LSG", metrique="lecture").compte, 1)
        # API historique : seule l'édition marquée (synchronisée en entier par l'application publiée)
        historique = self.c.get("/api/versions/").json()
        codes = [v["code"] for v in (historique["results"] if isinstance(historique, dict) else historique)]
        self.assertEqual(codes, ["LSG"])

    def test_recherche_sans_accents_apostrophes_et_references(self):
        r = self.c.get("/api/v2/bible/recherche/", {"q": "eternel berger", "version": "LSG"}).json()
        self.assertEqual((r["total"], r["resultats"][0]["chapitre"]), (1, 23))
        self.assertIn("[[berger]]", r["resultats"][0]["extrait"])
        self.assertEqual(self.c.get("/api/v2/bible/recherche/", {"q": "shepherd", "version": "KJV"}).json()["total"], 1)
        # Classement : texte littéral d'abord, puis expression, puis pertinence
        r = self.c.get("/api/v2/bible/recherche/", {"q": "God so loved", "version": "KJV"}).json()
        self.assertEqual([(x["livre"], x["verset"]) for x in r["resultats"]][:2], [("JHN", 16), ("1JN", 8)])
        ReferenceCroisee.objects.create(livre="JHN", chapitre=3, verset=16, vers_livre="JHN", vers_chapitre=1,
                                        vers_verset=1, votes=50)
        refs = self.c.get("/api/v2/bible/references/", {"version": "LSG", "livre": "JHN", "chapitre": 3, "verset": 16}).json()
        self.assertEqual(refs["references"][0]["texte"][:16], "Au commencement ")
        self.assertIn("CC BY", refs["source"])

    def test_telechargement_hors_ligne(self):
        r = self.c.get("/api/v2/bible/LSG/telecharger/")
        self.assertEqual(r.status_code, 200)
        contenu = b"".join(r.streaming_content)
        with tempfile.NamedTemporaryFile(suffix=".sqlite") as f:
            f.write(contenu)
            f.flush()
            base = sqlite3.connect(f.name)
            self.assertEqual(base.execute("SELECT count(*) FROM verses").fetchone()[0], 6)
            self.assertEqual(base.execute("SELECT valeur FROM meta WHERE cle='version'").fetchone()[0], "LSG")
        self.assertEqual(self.c.get("/api/v2/bible/LSG/telecharger/", HTTP_IF_NONE_MATCH=r["ETag"]).status_code, 304)
        self.assertEqual(self.c.get("/api/v2/bible/KJV/telecharger/").status_code, 404)  # non téléchargeable


class SynchronisationTests(TestCase):
    def test_synchronisation_idempotente_privee_et_supprimee_avec_le_compte(self):
        u, autre = make_user("lecteur"), make_user("autre")
        c = APIClient()
        self.assertEqual(c.post("/api/v2/bible/moi/synchroniser/", {}, format="json").status_code, 401)
        c.force_authenticate(u)
        maintenant = timezone.now()
        note = {"uuid": str(uuid.uuid4()), "modifie_le": maintenant.isoformat(), "livre": "JHN", "chapitre": 3,
                "verset": 16, "texte": "Dieu m'aime", "version": "LSG"}
        surl = {"uuid": str(uuid.uuid4()), "modifie_le": maintenant.isoformat(), "livre": "PSA", "chapitre": 23,
                "verset": 1, "couleur": "vert", "version": "LSG"}
        r = c.post("/api/v2/bible/moi/synchroniser/", {"notes": [note, note], "surlignages": [surl],
                                                        "lectures": [{**surl, "uuid": str(uuid.uuid4())}],
                                                        "preferences": {"donnees": {"taille": 20}, "modifie_le": maintenant.isoformat()}},
                   format="json").json()
        self.assertEqual(r["appliques"]["notes"], 1)  # doublon dans le même envoi : appliqué une fois
        self.assertEqual(r["reprise"]["livre"], "PSA")
        # Version plus ancienne : ignorée ; plus récente : appliquée ; suppression propagée
        vieux = {**note, "texte": "ancien", "modifie_le": (maintenant - timedelta(hours=1)).isoformat()}
        c.post("/api/v2/bible/moi/synchroniser/", {"notes": [vieux]}, format="json")
        self.assertEqual(NoteBible.objects.get().texte, "Dieu m'aime")
        c.post("/api/v2/bible/moi/synchroniser/", {"surlignages": [{**surl, "supprime": True,
                                                                     "modifie_le": (maintenant + timedelta(seconds=5)).isoformat()}]},
               format="json")
        self.assertTrue(SurlignageBible.objects.get().supprime)
        etat = c.get("/api/v2/bible/moi/").json()
        self.assertEqual((len(etat["notes"]), len(etat["surlignages"]), etat["preferences"]["donnees"]),
                         (1, 0, {"taille": 20}))
        # L'identifiant d'un autre compte n'écrase rien (pas d'accès aux données d'autrui)
        c2 = APIClient()
        c2.force_authenticate(autre)
        c2.post("/api/v2/bible/moi/synchroniser/", {"notes": [{**note, "texte": "piratage",
                                                                "modifie_le": (maintenant + timedelta(minutes=1)).isoformat()}]},
                format="json")
        self.assertEqual(NoteBible.objects.get().texte, "Dieu m'aime")
        self.assertEqual(c2.get("/api/v2/bible/moi/").json()["notes"], [])
        # Suppression du compte : données personnelles supprimées en cascade
        from abmci.services.suppression_compte import supprimer_compte
        fidele_of(u)
        supprimer_compte(u)
        self.assertFalse(NoteBible.objects.exists())


@override_settings(PRIVATE_MEDIA_ROOT=PRIVE)
class ConsoleBibleTests(TestCase):
    def setUp(self):
        self.editeur = role(make_user("editeur"), "mediatheque.view", "mediatheque.update")
        self.responsable = role(make_user("resp"), "mediatheque.view", "mediatheque.update", "mediatheque.manage")
        self.lsg = edition("LSG", publiee=False)
        importer(self.lsg, lire_usfm(USFM))

    def api(self, u):
        c = APIClient()
        c.force_authenticate(u)
        return c

    def test_licence_import_integrite_publication(self):
        self.assertEqual(self.api(make_user("fidele")).get("/api/v2/console/bible/editions/").status_code, 403)
        r = self.api(self.editeur).post("/api/v2/console/bible/editions/", {
            "code": "nbs", "name": "Nouvelle Bible Segond", "language": "fr", "licence": "licence_accordee",
            "licence_detail": "court"}, format="json")
        self.assertEqual(r.status_code, 400)  # accord de licence documenté obligatoire
        niv = edition("NIV", "en", licence="licence_requise", publiee=False)
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("44JHN.usfm", USFM)
        from django.core.files.uploadedfile import SimpleUploadedFile
        refus = self.api(self.editeur).post("/api/v2/console/bible/imports/", {
            "version": niv.pk, "format": "usfm", "fichier": SimpleUploadedFile("niv.zip", archive.getvalue())},
            format="multipart")
        self.assertEqual(refus.status_code, 400)
        with mock.patch("console.bible.importer_fichier.delay") as delay, self.captureOnCommitCallbacks(execute=True):
            r = self.api(self.editeur).post("/api/v2/console/bible/imports/", {
                "version": self.lsg.pk, "format": "usfm", "fichier": SimpleUploadedFile("lsg.zip", archive.getvalue())},
                format="multipart")
        self.assertEqual(r.status_code, 202)
        delay.assert_called_once()
        from .tasks import importer_fichier
        importer_fichier(r.json()["id"])
        imp = ImportBible.objects.get(pk=r.json()["id"])
        self.assertEqual((imp.statut, imp.rapport["inchanges"]), ("termine", 4))
        self.assertTrue(imp.fichier.storage.location.startswith(PRIVE))  # jamais servi par /media/
        # Publication : réservée au responsable et refusée tant que l'intégrité n'est pas concluante
        url = f"/api/v2/console/bible/editions/{self.lsg.pk}/publier/"
        self.assertEqual(self.api(self.editeur).post(url).status_code, 403)
        r = self.api(self.responsable).post(url)
        self.assertEqual(r.status_code, 400)
        self.assertIn("intégrité", r.json()["detail"])
        BibleVersion.objects.filter(pk=self.lsg.pk).update(integrite_ok=True)
        self.assertEqual(self.api(self.responsable).post(url).status_code, 200)
        # Aucune donnée personnelle dans les statistiques : seulement des compteurs
        stats = self.api(self.editeur).get("/api/v2/console/bible/statistiques/").json()
        self.assertEqual(set(stats["fonctions"]), {"surlignages", "notes", "favoris", "lecteurs_actifs_30j"})

    def test_verset_du_jour_programme(self):
        BibleVersion.objects.filter(pk=self.lsg.pk).update(publiee=True)
        demain = timezone.localdate()
        self.assertEqual(self.api(self.editeur).post("/api/v2/console/bible/versets-du-jour/", {
            "date": str(demain), "livre": "JHN", "chapitre": 3, "verset": 16}, format="json").status_code, 403)
        r = self.api(self.responsable).post("/api/v2/console/bible/versets-du-jour/", {
            "date": str(demain), "livre": "Jean", "chapitre": 3, "verset": 16}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.api(self.responsable).post("/api/v2/console/bible/versets-du-jour/", {
            "date": str(demain), "livre": "JHN", "chapitre": 99, "verset": 1}, format="json").status_code, 400)
        from portail.public import verset_du_jour
        self.assertEqual(verset_du_jour()["reference"], "Jean 3:16")
        from fidele.vod_service import get_or_create_vod_cache
        vod = get_or_create_vod_cache(eglise=make_eglise("Cocody"))
        self.assertEqual(vod.reference, "Jean 3:16")
        self.assertTrue(vod.text.startswith("Car Dieu a tant aimé"))
        FavoriBible  # noqa: B018 — import utilisé par d'autres scénarios


class CommandeImportTests(TestCase):
    """`importer_bible … --integrite` affiche le bilan sans planter (clé `versets_en_trop` disparue du rapport)."""

    def test_import_json_avec_integrite(self):
        from django.core.management import call_command
        v = edition("MAR", publiee=False)
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as f:
            json.dump([{"book": "John", "chapter": 3, "verse": 16, "text": "Car Dieu a tant aimé le monde…"},
                       {"book": "Gen", "chapter": 1, "verse": 1, "text": "Au commencement DIEU créa les cieux et la terre."}],
                      f, ensure_ascii=False)
        sortie = io.StringIO()
        call_command("importer_bible", "MAR", "json", f.name, "--integrite", stdout=sortie)
        texte = sortie.getvalue()
        self.assertIn("MAR : ajoutes 2", texte)
        self.assertIn("Intégrité À CORRIGER", texte)  # 2 versets : livres manquants signalés, pas d'exception
        self.assertEqual(BibleVerse.objects.filter(version=v).count(), 2)

"""Imports idempotents des éditions bibliques (USFM, USX, JSON, SQLite, VPL) et contrôle d'intégrité.

Chaque lecteur produit des tuples (code USFM du livre, chapitre, verset, texte). L'import met à jour l'édition en
place : versets ajoutés, modifiés ou retirés selon la source, sans doublon (rejouer le même fichier ne change rien).
Seules les éditions du domaine public ou sous licence accordée acceptent un texte."""
import hashlib
import io
import json
import re
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from django.core.files.base import ContentFile
from django.db import connection, transaction
from django.utils import timezone

from fidele.models import BibleVerse, BibleVersion

from .livres import CODES, PAR_CODE, code_de

TAILLE_MAX_ARCHIVE = 60 * 1024 * 1024
TAILLE_MAX_FICHIER = 25 * 1024 * 1024


class ErreurImport(Exception):
    pass


# --------------------------------------------------------------------------------------------- USFM
_NOTE = re.compile(r"\\(f|fe|x|ef|ex)\s.*?\\\1\*", re.DOTALL)
_MOT = re.compile(r"\\\+?w\s+([^|\\]*?)(?:\|[^\\]*?)?\\\+?w\*")
_FIGURE = re.compile(r"\\fig\s.*?\\fig\*", re.DOTALL)
_STYLE_CAR = re.compile(r"\\\+?[a-z]+\d?\*")  # fermetures (\nd*, \add*…)
_MARQUEUR = re.compile(r"\\\+?[a-z]+\d?\s?")  # ouvertures (\nd, \q1, \p…) : retirées, le texte reste
_ENTETES = ("\\s", "\\ms", "\\mr", "\\r ", "\\d ", "\\sp", "\\cl", "\\cd", "\\mt", "\\h ", "\\toc", "\\ide", "\\rem",
            "\\is", "\\ip", "\\io", "\\iot", "\\imt", "\\sts", "\\usfm", "\\periph")


def _nettoyer_usfm(texte):
    texte = _NOTE.sub("", texte)
    texte = _FIGURE.sub("", texte)
    texte = _MOT.sub(r"\1", texte)
    texte = _STYLE_CAR.sub("", texte)
    texte = _MARQUEUR.sub("", texte)
    return re.sub(r"\s+", " ", texte.replace("¶", "")).strip()


def lire_usfm(contenu):
    """Un livre USFM → [(code, chapitre, verset, texte)]. Les intertitres et titres de psaumes (\\d) sont ignorés."""
    m = re.search(r"\\id\s+([A-Z0-9]{3})", contenu)
    if not m:
        return []
    code = m.group(1).upper()
    if code not in PAR_CODE:
        return []  # apocryphes, glossaire, préfaces
    versets, chapitre, courant, morceaux = [], 0, None, []

    def fermer():
        if courant is not None:
            texte = _nettoyer_usfm(" ".join(morceaux))
            if texte:
                versets.append((code, chapitre, courant, texte))

    for ligne in contenu.splitlines():
        brute = ligne.strip()
        if brute.startswith("\\c "):
            fermer()
            courant, morceaux = None, []
            chapitre = int(re.match(r"\\c\s+(\d+)", brute).group(1))
            continue
        if any(brute.startswith(e) for e in _ENTETES):
            continue
        for morceau in re.split(r"(?=\\v\s+\d)", brute):
            v = re.match(r"\\v\s+(\d+)(?:[-–]\d+)?[a-z]?\s*(.*)", morceau, re.DOTALL)
            if v:
                fermer()
                courant, morceaux = int(v.group(1)), [v.group(2)]
            elif courant is not None:
                morceaux.append(morceau)
    fermer()
    return versets


# --------------------------------------------------------------------------------------------- USX
def lire_usx(contenu):
    racine = ET.fromstring(contenu)
    livre = racine.find("book")
    code = (livre.get("code") if livre is not None else "") or ""
    code = code.upper()
    if code not in PAR_CODE:
        return []
    versets, chapitre, courant, morceaux = [], 0, None, []

    def fermer():
        if courant is not None:
            texte = re.sub(r"\s+", " ", "".join(morceaux)).strip()
            if texte:
                versets.append((code, chapitre, courant, texte))

    def parcourir(el, dans_note=False):
        nonlocal chapitre, courant, morceaux
        tag = el.tag
        if tag == "chapter" and el.get("number"):
            fermer()
            chapitre, courant, morceaux = int(el.get("number")), None, []
        elif tag == "verse":
            if el.get("eid"):
                fermer()
                courant, morceaux = None, []
            elif el.get("number"):
                fermer()
                courant, morceaux = int(re.match(r"\d+", el.get("number")).group()), []
        elif tag == "para" and el.get("style", "").startswith(("s", "ms", "mr", "r", "d", "h", "toc", "mt", "cl")):
            return  # intertitres, titres
        elif tag in ("note", "figure"):
            return
        if el.text and courant is not None and tag not in ("chapter", "verse"):
            morceaux.append(el.text)
        for enfant in el:
            parcourir(enfant)
            if enfant.tail and courant is not None:
                morceaux.append(enfant.tail)

    parcourir(racine)
    fermer()
    return versets


# --------------------------------------------------------------------------------------------- JSON
def lire_json(contenu):
    """Formats acceptés : [{book|livre, chapter|chapitre, verse|verset, text|texte}] ou
    {books|livres: [{code|name|nom, chapters|chapitres: [{chapter, verses: [{verse, text}]}]}]}."""
    donnees = json.loads(contenu)
    sortie = []
    if isinstance(donnees, dict) and ("books" in donnees or "livres" in donnees):
        for livre in donnees.get("books") or donnees.get("livres") or []:
            code = code_de(livre.get("code") or livre.get("name") or livre.get("nom") or livre.get("book"))
            for ch in livre.get("chapters") or livre.get("chapitres") or []:
                n = int(ch.get("chapter") or ch.get("chapitre") or ch.get("number"))
                for v in ch.get("verses") or ch.get("versets") or []:
                    sortie.append((code, n, int(v.get("verse") or v.get("verset") or v.get("number")),
                                   str(v.get("text") or v.get("texte") or "")))
    else:
        lignes = donnees.get("verses") if isinstance(donnees, dict) else donnees
        for v in lignes or []:
            sortie.append((code_de(v.get("book") or v.get("livre") or v.get("book_code")),
                           int(v.get("chapter") or v.get("chapitre")), int(v.get("verse") or v.get("verset")),
                           str(v.get("text") or v.get("texte") or "")))
    return [(c, ch, v, re.sub(r"\s+", " ", t).strip()) for c, ch, v, t in sortie if c and t.strip()]


# --------------------------------------------------------------------------------------------- SQLite / VPL
def lire_sqlite(octets):
    """Tables reconnues : verses(book|book_code, chapter, verse|startVerse, text|verseText) — format de l'export
    Alliance Connect, d'ebible.org (VPL) et de la base de l'application."""
    with tempfile.NamedTemporaryFile(suffix=".sqlite") as f:
        f.write(octets)
        f.flush()
        base = sqlite3.connect(f"file:{f.name}?mode=ro", uri=True)
        try:
            colonnes = {r[1] for r in base.execute("PRAGMA table_info(verses)")}
            if not colonnes:
                raise ErreurImport("Table « verses » introuvable dans la base SQLite.")
            livre = "book_code" if "book_code" in colonnes else "book"
            verset = "verse" if "verse" in colonnes else "startVerse"
            texte = "text" if "text" in colonnes else "verseText"
            lignes = base.execute(f"SELECT {livre}, chapter, {verset}, {texte} FROM verses").fetchall()  # noqa: S608
        finally:
            base.close()
    return [(code_de(b), int(c), int(v), re.sub(r"\s+", " ", str(t)).strip()) for b, c, v, t in lignes
            if code_de(b) and str(t).strip()]


_VPL = re.compile(r'INSERT INTO \w+ VALUES \("[^"]*","[^"]*","([A-Z0-9]{3})","(\d+)","(\d+)","\d+","((?:[^"\\]|\\.)*)"\);')


def lire_vpl(contenu):
    return [(code, int(ch), int(v), re.sub(r"\s+", " ", t).strip()) for code, ch, v, t in _VPL.findall(contenu)
            if code in PAR_CODE and t.strip()]


# --------------------------------------------------------------------------------------------- lecture d'un fichier
def lire(format_, nom, octets):
    if len(octets) > TAILLE_MAX_ARCHIVE:
        raise ErreurImport("Fichier trop volumineux (60 Mo au plus).")
    if format_ in ("usfm", "usx") and (nom.lower().endswith(".zip") or octets[:2] == b"PK"):
        lignes = []
        with zipfile.ZipFile(io.BytesIO(octets)) as z:
            for info in z.infolist():
                n = info.filename.lower()
                if info.is_dir() or info.file_size > TAILLE_MAX_FICHIER or "/." in n or n.startswith((".", "/")):
                    continue  # pas de chemins absolus / cachés, pas de fichiers démesurés (bombe zip)
                if format_ == "usfm" and n.endswith((".usfm", ".sfm", ".ptx")):
                    lignes += lire_usfm(z.read(info).decode("utf-8-sig", errors="replace"))
                elif format_ == "usx" and n.endswith((".usx", ".xml")):
                    lignes += lire_usx(z.read(info))
        return lignes
    texte = octets.decode("utf-8-sig", errors="replace") if format_ != "sqlite" else None
    return {"usfm": lambda: lire_usfm(texte), "usx": lambda: lire_usx(octets), "json": lambda: lire_json(texte),
            "sqlite": lambda: lire_sqlite(octets), "vpl": lambda: lire_vpl(texte)}[format_]()


# --------------------------------------------------------------------------------------------- import en base
# « L’Éternel » : l'apostrophe typographique colle l'article au mot pour l'analyseur de PostgreSQL ; elle est
# remplacée par une espace dans le texte indexé (le texte affiché est inchangé) comme dans les requêtes.
TEXTE_INDEXE = "translate(text, '’‘ʼ''', '    ')"


def normaliser_requete(q):
    return re.sub(r"[’‘ʼ']", " ", q)


def config_recherche(version):
    return "en_sans_accents" if (version.language or "").startswith("en") else "fr_sans_accents"


def importer(version, lignes):
    """Met l'édition à jour selon `lignes` ; renvoie {ajoutes, modifies, retires, inchanges, total}."""
    if not version.texte_autorise:
        raise ErreurImport("Édition sous droits sans licence accordée : aucun texte ne peut être importé.")
    source = {}
    for code, ch, v, t in lignes:
        if code in PAR_CODE and ch > 0 and v > 0:
            source[(code, ch, v)] = t
    if not source:
        raise ErreurImport("Aucun verset reconnu dans le fichier.")
    existants = {(x.book_code or code_de(x.book), x.chapter, x.verse): x
                 for x in BibleVerse.objects.filter(version=version).only("id", "book", "book_code", "chapter", "verse", "text")}
    maintenant = timezone.now()
    a_creer, a_modifier = [], []
    for cle, texte in source.items():
        code, ch, v = cle
        x = existants.get(cle)
        if x is None:
            a_creer.append(BibleVerse(version=version, book=PAR_CODE[code]["nom_fr"], book_code=code, chapter=ch,
                                      verse=v, text=texte, updated_at=maintenant))
        elif x.text != texte or x.book_code != code:
            x.text, x.book_code, x.book, x.updated_at = texte, code, PAR_CODE[code]["nom_fr"], maintenant
            a_modifier.append(x)
    a_retirer = [x.pk for cle, x in existants.items() if cle not in source]
    with transaction.atomic():
        BibleVerse.objects.filter(pk__in=a_retirer).delete()
        BibleVerse.objects.bulk_update(a_modifier, ["text", "book_code", "book", "updated_at"], batch_size=2000)
        BibleVerse.objects.bulk_create(a_creer, batch_size=2000)
        if a_creer or a_modifier:
            with connection.cursor() as c:
                c.execute(f"UPDATE fidele_bibleverse SET recherche = to_tsvector(%s::regconfig, {TEXTE_INDEXE}) "
                          "WHERE version_id = %s AND (recherche IS NULL OR updated_at = %s)",
                          [config_recherche(version), version.pk, maintenant])
        version.total_verses = BibleVerse.objects.filter(version=version).count()
        if a_creer or a_modifier or a_retirer:
            version.etag = hashlib.sha256(f"{version.code}:{maintenant.isoformat()}:{version.total_verses}".encode()).hexdigest()[:32]
            version.fichier_sqlite = ""  # l'export hors ligne sera régénéré
        version.save()
    return {"ajoutes": len(a_creer), "modifies": len(a_modifier), "retires": len(a_retirer),
            "inchanges": len(source) - len(a_creer) - len(a_modifier), "total": version.total_verses}


# --------------------------------------------------------------------------------------------- intégrité
def verifier_integrite(version):
    """Contrôle d'intégrité : livres et chapitres présents, numérotation continue, textes non vides et couverture de
    la numérotation de référence (King James) à travers les correspondances de l'édition — un verset de référence
    sans équivalent est « manquant » (les éditions critiques en omettent quelques-uns, ex. Matthieu 17:21 : signalés
    sans bloquer tant qu'ils restent marginaux). Les correspondances sont recalculées au passage."""
    from .correspondances import comptes_reference, depuis_reference, deriver
    strategies = deriver(version)
    presents, vides = {}, 0
    for code, ch, v, t in BibleVerse.objects.filter(version=version).values_list("book_code", "chapter", "verse", "text"):
        presents.setdefault(code, {}).setdefault(ch, set()).add(v)
        vides += not (t or "").strip()
    livres_manquants = [c for c in CODES if c not in presents]
    manquants, discontinuites = [], []
    reference = comptes_reference()
    attendus = 0
    for code in CODES:
        if code not in presents:
            continue
        for ch, n in enumerate(reference.get(code, []), start=1):
            for v in range(1, n + 1):
                attendus += 1
                cible = depuis_reference(version.code, code, ch, v)
                if cible is None or cible[1] not in presents[code].get(cible[0], ()):
                    manquants.append(f"{code} {ch}:{v}")
        for ch, versets in presents[code].items():
            trous = [v for v in range(1, max(versets) + 1) if v not in versets]
            if trous:
                discontinuites.append(f"{code} {ch}:{trous[0]}")
    total = sum(len(vs) for chs in presents.values() for vs in chs.values())
    taux = len(manquants) / attendus if attendus else 0
    erreurs = []
    if livres_manquants:
        erreurs.append(f"{len(livres_manquants)} livre(s) manquant(s)")
    if taux > 0.005:
        erreurs.append(f"{len(manquants)} verset(s) de référence sans équivalent")
    if vides:
        erreurs.append(f"{vides} verset(s) vide(s)")
    rapport = {
        "date": timezone.now().isoformat(), "versets": total, "livres_manquants": livres_manquants,
        "versets_manquants": len(manquants), "exemples_manquants": manquants[:30],
        "discontinuites": discontinuites[:30], "vides": vides, "erreurs": erreurs,
        "correspondances": {k: v for k, v in strategies.items()},
        "livres_approches": [k for k, v in strategies.items() if v == "approchée"],
    }
    version.integrite, version.integrite_ok = rapport, not erreurs and total > 0
    version.save(update_fields=["integrite", "integrite_ok", "updated_at"])
    return rapport


# --------------------------------------------------------------------------------------------- export hors ligne
def generer_sqlite(version):
    """Base SQLite de l'édition (lecture hors ligne de l'application) : verses + meta. Gardée en stockage privé,
    servie uniquement si l'édition est publiée et téléchargeable."""
    with tempfile.NamedTemporaryFile(suffix=".sqlite") as f:
        base = sqlite3.connect(f.name)
        base.execute("CREATE TABLE meta (cle TEXT PRIMARY KEY, valeur TEXT)")
        base.execute("CREATE TABLE verses (book TEXT NOT NULL, book_code TEXT NOT NULL, chapter INTEGER NOT NULL, "
                     "verse INTEGER NOT NULL, text TEXT NOT NULL, PRIMARY KEY (book_code, chapter, verse))")
        base.executemany("INSERT INTO meta VALUES (?, ?)", [
            ("version", version.code), ("nom", version.name), ("langue", version.language),
            ("licence", version.get_licence_display()), ("etag", version.etag), ("genere_le", timezone.now().isoformat())])
        base.executemany("INSERT OR REPLACE INTO verses VALUES (?, ?, ?, ?, ?)",
                         BibleVerse.objects.filter(version=version).order_by("id")
                         .values_list("book", "book_code", "chapter", "verse", "text").iterator(chunk_size=5000))
        base.commit()
        base.execute("VACUUM")
        base.close()
        octets = Path(f.name).read_bytes()
    from abmci.services.stockage_prive import stockage_prive as stockage
    nom = stockage.save(f"bible/{version.code}-{version.etag[:12] or 'v'}.sqlite", ContentFile(octets))
    ancien = version.fichier_sqlite
    version.fichier_sqlite, version.fichier_sqlite_taille = nom, len(octets)
    version.fichier_sqlite_empreinte = hashlib.sha256(octets).hexdigest()
    version.save(update_fields=["fichier_sqlite", "fichier_sqlite_taille", "fichier_sqlite_empreinte", "updated_at"])
    if ancien and ancien != nom:
        stockage.delete(ancien)
    return nom

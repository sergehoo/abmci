"""Références bibliques saisies (« Ésaïe 60:20-22 ») : analyse, clé stable, texte lu dans l'édition enregistrée."""
import re

from bible.livres import code_de
from bible.services import libelle, nom_livre, texte_passage

MOTIF = re.compile(r"^\s*(.+?)\s*(\d{1,3})\s*[:.,]\s*(\d{1,3})(?:\s*[-–]\s*(\d{1,3}))?\s*$")
MAX_VERSETS = 20


def analyser(saisie):
    """{livre, chapitre, verset, verset_fin} ou None (livre inconnu, plage invalide ou trop longue)."""
    m = MOTIF.match(str(saisie or ""))
    if not m:
        return None
    livre = code_de(m.group(1).strip())
    if not livre:
        return None
    chapitre, verset = int(m.group(2)), int(m.group(3))
    fin = int(m.group(4)) if m.group(4) else None
    if fin is not None and (fin < verset or fin - verset >= MAX_VERSETS):
        return None
    if fin == verset:
        fin = None
    if chapitre < 1 or verset < 1:
        return None
    return {"livre": livre, "chapitre": chapitre, "verset": verset, "verset_fin": fin}


def cle(r):
    return f"{r['livre']}.{r['chapitre']}.{r['verset']}" + (f"-{r['verset_fin']}" if r.get("verset_fin") else "")


def depuis_cle(c):
    livre, chapitre, reste = c.split(".")
    verset, _, fin = reste.partition("-")
    return {"livre": livre, "chapitre": int(chapitre), "verset": int(verset), "verset_fin": int(fin) if fin else None}


def identifiant_partage(version, r):
    """Identifiant du partage universel : « LSG:ISA:60:20-22 »."""
    plage = f"{r['verset']}-{r['verset_fin']}" if r.get("verset_fin") else str(r["verset"])
    return f"{version}:{r['livre']}:{r['chapitre']}:{plage}"


def passage(version, r, langue="fr"):
    """Passage complet (texte de l'édition) ou None si absent de l'édition."""
    texte = texte_passage(version, r["livre"], r["chapitre"], r["verset"], r.get("verset_fin"))
    if not texte:
        return None
    return {"reference": libelle(r["livre"], r["chapitre"], r["verset"], r.get("verset_fin"), langue),
            "texte": texte, "version": version, "livre": r["livre"], "nom_livre": nom_livre(r["livre"], langue),
            "chapitre": r["chapitre"], "verset": r["verset"], "verset_fin": r.get("verset_fin"),
            "partage": {"type": "verset", "id": identifiant_partage(version, r)}}


def passages(version, saisies, langue="fr"):
    sortie = []
    for s in saisies or []:
        r = analyser(s)
        p = passage(version, r, langue) if r else None
        sortie.append(p or {"reference": str(s), "texte": "", "introuvable": True})
    return sortie


def valider(version, saisies):
    """Références normalisées, ou ValueError avec la liste des références introuvables."""
    propres, erreurs = [], []
    for s in saisies or []:
        s = str(s).strip()
        if not s:
            continue
        r = analyser(s)
        if not r or not texte_passage(version, r["livre"], r["chapitre"], r["verset"], r.get("verset_fin")):
            erreurs.append(s)
        else:
            propres.append(libelle(r["livre"], r["chapitre"], r["verset"], r.get("verset_fin")))
    if erreurs:
        raise ValueError(f"Passage introuvable dans l'édition {version} : {', '.join(erreurs)}.")
    return propres

"""Correspondance des versets entre éditions : chaque édition est rattachée à la numérotation de référence (King James),
ce qui permet de comparer n'importe quelles éditions (A → référence → B).

Dérivation automatique, livre par livre, à partir du nombre de versets par chapitre de l'édition et de la référence :
- numérotation identique → aucune règle ;
- même nombre total de versets, découpage en chapitres différent (numérotation hébraïque : Joël 3 = 2:28-32,
  Malachie 3:19-24 = 4:1-6, Genèse 32:1 = 31:55…) → correspondance par position ;
- Psaumes dont le titre est numéroté (Louis Segond : Ps 51:3 = 51:1) → décalage du chapitre ; le titre n'a pas
  d'équivalent ;
- autres écarts (versets absents d'éditions critiques, Romains 16:25-27…) → même numéro, signalé « approché »."""
import json
from functools import lru_cache
from pathlib import Path

from django.db import transaction
from django.db.models import Max

from fidele.models import BibleVerse

from .livres import CODES
from .models import CorrespondanceVerset

REFERENCE = "KJV"
_KJV = Path(__file__).resolve().parent / "donnees" / "versification_kjv.json"


@lru_cache(maxsize=1)
def comptes_reference():
    return json.loads(_KJV.read_text())


def comptes_edition(version):
    d = {}
    for b, c, m in (BibleVerse.objects.filter(version=version).values_list("book_code", "chapter")
                    .annotate(m=Max("verse")).values_list("book_code", "chapter", "m")):
        d.setdefault(b, {})[c] = m
    return {b: [d[b].get(i, 0) for i in range(1, max(d[b]) + 1)] for b in CODES if b in d}


def _regles_positionnelles(livre, e, k):
    seq_e = [(c, v) for c, n in enumerate(e, start=1) for v in range(1, n + 1)]
    seq_k = [(c, v) for c, n in enumerate(k, start=1) for v in range(1, n + 1)]
    regles, courante = [], None
    for (ce, ve), (ck, vk) in zip(seq_e, seq_k):
        if (courante and courante["chapitre"] == ce and courante["chapitre_cible"] == ck
                and courante["decalage"] == vk - ve and courante["verset_fin"] == ve - 1):
            courante["verset_fin"] = ve
            continue
        courante = {"livre": livre, "chapitre": ce, "verset_debut": ve, "verset_fin": ve, "chapitre_cible": ck,
                    "decalage": vk - ve}
        regles.append(courante)
    return [r for r in regles if not (r["chapitre"] == r["chapitre_cible"] and r["decalage"] == 0)]


def _par_segments(livre, e, k):
    """Découpe le livre en segments de chapitres dont les totaux de versets concordent (frontières communes) ;
    correspondance par position dans chaque segment. Ex. 1 Rois 4:21-34 = 5:1-14 même si un autre chapitre du livre
    compte un verset de plus. Un segment final sans concordance reste en numérotation identique (« approchée »)."""
    regles, approche = [], False
    i = j = 0
    while i < len(e) and j < len(k):
        i0, j0, se, sk = i, j, e[i], k[j]
        i, j = i + 1, j + 1
        while se != sk:
            if se < sk and i < len(e):
                se += e[i]
                i += 1
            elif sk < se and j < len(k):
                sk += k[j]
                j += 1
            else:
                break
        if se != sk:
            approche = True
            break
        if e[i0:i] == k[j0:j] and i0 == j0:
            continue
        se_, sk_ = e[i0:i], k[j0:j]
        if len(se_) == len(sk_) > 2 and any(a == b for a, b in zip(se_[1:-1], sk_[1:-1])):
            # Un chapitre intermédiaire identique dans un segment plus long : contenu déplacé (ex. doxologie de
            # Romains 16:25-27 placée après 14:23), pas une renumérotation — numérotation identique, « approchée »
            approche = True
            continue
        # positions absolues : chapitres i0+1.. et j0+1..
        regles += _regles_positionnelles(livre, [0] * i0 + se_, [0] * j0 + sk_)
    if (i < len(e)) != (j < len(k)):
        approche = True
    return regles, approche


def deriver(version):
    """Calcule et enregistre les règles de l'édition ; renvoie {strategie par livre}."""
    if version.code == REFERENCE:
        CorrespondanceVerset.objects.filter(source=version.code).delete()
        return {}
    k_tout, e_tout = comptes_reference(), comptes_edition(version)
    regles, strategies = [], {}
    for livre in CODES:
        e, k = e_tout.get(livre), k_tout.get(livre)
        if not e or not k or e == k:
            continue
        if livre != "PSA":
            nouvelles, approche = _par_segments(livre, e, k)
            regles += nouvelles
            strategies[livre] = "approchée" if approche else "renumérotation"
        else:
            for c, (ne, nk) in enumerate(zip(e, k), start=1):
                d = ne - nk
                if d in (1, 2):
                    regles.append({"livre": livre, "chapitre": c, "verset_debut": d + 1, "verset_fin": ne,
                                   "chapitre_cible": c, "decalage": -d})
            strategies[livre] = "titres des psaumes"
    with transaction.atomic():
        CorrespondanceVerset.objects.filter(source=version.code).delete()
        CorrespondanceVerset.objects.bulk_create(
            [CorrespondanceVerset(source=version.code, cible=REFERENCE, **r) for r in regles], batch_size=2000)
    regles_de.cache_clear()
    return strategies


@lru_cache(maxsize=64)
def regles_de(code):
    par_livre = {}
    for r in CorrespondanceVerset.objects.filter(source=code).values(
            "livre", "chapitre", "verset_debut", "verset_fin", "chapitre_cible", "decalage"):
        par_livre.setdefault(r["livre"], []).append(r)
    return par_livre


def vers_reference(code, livre, chapitre, verset):
    """(chapitre, verset) de l'édition → numérotation de référence ; None pour un titre de psaume numéroté."""
    regles = regles_de(code).get(livre)
    if not regles:
        return chapitre, verset
    for r in regles:
        if r["chapitre"] == chapitre and r["verset_debut"] <= verset <= r["verset_fin"]:
            return r["chapitre_cible"], verset + r["decalage"]
    if livre == "PSA" and any(r["chapitre"] == chapitre and verset < r["verset_debut"] for r in regles):
        return None  # titre numéroté (Louis Segond)
    return chapitre, verset


def depuis_reference(code, livre, chapitre, verset):
    """Numérotation de référence → (chapitre, verset) de l'édition."""
    regles = regles_de(code).get(livre)
    if not regles:
        return chapitre, verset
    for r in regles:
        if r["chapitre_cible"] == chapitre and r["verset_debut"] + r["decalage"] <= verset <= r["verset_fin"] + r["decalage"]:
            return r["chapitre"], verset - r["decalage"]
    # Pas de règle pour ce verset : même numéro, sauf si ce verset de l'édition correspond déjà à un autre passage
    if any(r["chapitre"] == chapitre and r["verset_debut"] <= verset <= r["verset_fin"] for r in regles):
        return None
    return chapitre, verset


def _titre_numerote(code, livre, chapitre, verset):
    return livre == "PSA" and any(r["chapitre"] == chapitre and verset < r["verset_debut"]
                                  for r in regles_de(code).get(livre, []))


def convertir(source, cible, livre, chapitre, verset):
    """Passage d'une édition à l'autre (None si le verset n'a pas d'équivalent). Un titre de psaume numéroté
    correspond au même numéro dans une édition qui numérote aussi ses titres (Louis Segond ↔ Darby)."""
    ref = vers_reference(source, livre, chapitre, verset)
    if ref is None:
        return (chapitre, verset) if _titre_numerote(cible, livre, chapitre, verset) else None
    return depuis_reference(cible, livre, *ref)

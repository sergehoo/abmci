"""Détection des références bibliques dans un texte français, telles qu'on les écrit dans une confession de foi :

  « Psaumes 119 :160 – Proverbes 30:5a – 2 Timothée 3 :16-17 »
  « Psaumes 83 :18 ; 139 :7-9 ; Mathieu 28 :19 »      (« 139 :7-9 » reprend le livre précédent)
  « Hébreux 2 :9, 14-16 »                             (versets supplémentaires du même chapitre)
  « 1Corinthiens 15 :3-7 », « Esaïe 14 :12-15 »       (espace et accents facultatifs, variantes d'orthographe)
  « Jude 14 :15 »                                     (livre d'un seul chapitre : versets 14 à 15)

Chaque référence est rendue avec sa position dans le texte d'origine pour devenir un lien vers la Bible intégrée."""
import re
import unicodedata

from quiz.livres import LIVRES

LIVRES_UN_CHAPITRE = {"Abdias", "Philémon", "2 Jean", "3 Jean", "Jude"}


def _cle(nom):
    sans = unicodedata.normalize("NFD", nom).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", "", sans).lower()


VARIANTES = {
    "psaume": "Psaumes", "ps": "Psaumes", "proverbe": "Proverbes", "pr": "Proverbes", "mathieu": "Matthieu",
    "mt": "Matthieu", "mc": "Marc", "lc": "Luc", "jn": "Jean", "ac": "Actes", "actesdesapotres": "Actes",
    "rm": "Romains", "isaie": "Ésaïe", "es": "Ésaïe", "cantique": "Cantique des cantiques", "ep": "Éphésiens",
    "eph": "Éphésiens", "he": "Hébreux", "heb": "Hébreux", "ap": "Apocalypse", "apoc": "Apocalypse",
    "gn": "Genèse", "gen": "Genèse", "ex": "Exode", "dt": "Deutéronome", "jc": "Jacques", "ph": "Philippiens",
    "phil": "Philippiens", "col": "Colossiens", "ga": "Galates", "gal": "Galates",
}
LIVRES_PAR_CLE = {**{_cle(l): l for l in LIVRES}, **VARIANTES}
# Noms complets d'abord (les plus longs), puis les variantes : « 1 Jean » avant « Jean »
_NOMS = sorted({*LIVRES, *VARIANTES}, key=lambda n: len(_cle(n)), reverse=True)


def _motif_nom(nom):
    cle = _cle(nom)
    if cle[:1].isdigit():  # « 1 Corinthiens », « 1Corinthiens », « 1 corinthiens »
        return re.escape(cle[0]) + r"\s*" + re.escape(cle[1:])
    return re.escape(cle)


_LIVRE = "|".join(_motif_nom(n) for n in _NOMS)
# Plage : « 16-17 », « 16 - 17 », « 16–17 » ; un « – » entouré d'espaces sépare deux références
_VERSETS = r"\d{1,3}[a-c]?(?:\s*-\s*\d{1,3}[a-c]?|–\d{1,3}[a-c]?)?"
_PAS_LETTRE = r"(?![a-z])"
# Livre + chapitre : versets (+ « , versets » du même chapitre)
DEBUT = re.compile(rf"(?<![a-z0-9])({_LIVRE}){_PAS_LETTRE}\.?\s*(\d{{1,3}})\s*[:.]\s*({_VERSETS}(?:\s*,\s*{_VERSETS})*)",
                   re.IGNORECASE)
# Suite après « ; » : « 139 :7-9 » (même livre), ou un nouveau livre
SUITE = re.compile(rf"\s*;\s*(\d{{1,3}})\s*:\s*({_VERSETS}(?:\s*,\s*{_VERSETS})*)")


def _sans_accents(texte):
    """Texte sans diacritiques, en minuscules, de même longueur que l'original (positions conservées)."""
    sortie = []
    for c in texte:
        base = unicodedata.normalize("NFD", c)[0]
        sortie.append(base.lower() if len(base.lower()) == 1 else c)
    return "".join(sortie)


def _plages(chaine):
    """« 9, 14-16 » → [(9, 9), (14, 16)] ; « 5a » → [(5, 5)]."""
    plages = []
    for morceau in chaine.split(","):
        nombres = [int(re.sub(r"[a-c]", "", n)) for n in re.split(r"[-–]", morceau.strip()) if n.strip()]
        if nombres:
            debut, fin = nombres[0], nombres[-1]
            plages.append((debut, max(debut, fin)))
    return plages


def _reference(livre, chapitre, debut, fin):
    if livre in LIVRES_UN_CHAPITRE and chapitre > 1:  # « Jude 14 :15 » = Jude 1.14-15
        chapitre, debut, fin = 1, chapitre, max(chapitre, fin if fin != debut else debut)
    return {"livre": livre, "chapitre": chapitre, "verset": debut, "fin": fin if fin != debut else None}


def trouver(texte):
    """[(début, fin, texte cité, référence)] : positions dans `texte`, référence = {livre, chapitre, verset, fin}."""
    base = _sans_accents(texte or "")
    resultats = []
    pos = 0
    while True:
        m = DEBUT.search(base, pos)
        if not m:
            break
        livre = LIVRES_PAR_CLE.get(_cle(m.group(1)))
        if not livre:
            pos = m.end()
            continue
        chapitre = int(m.group(2))
        plages = _plages(m.group(3))
        debut_ref = m.start()
        # Premier segment : « Livre ch:v » (+ « , v » rattachés au même lien pour rester lisible)
        d, f = plages[0]
        ref = _reference(livre, chapitre, d, f)
        if len(plages) > 1:
            ref["autres"] = [{"verset": a, "fin": b if b != a else None} for a, b in plages[1:]]
        resultats.append((debut_ref, m.end(), texte[debut_ref:m.end()], ref))
        pos = m.end()
        # Suites « ; 139 :7-9 » du même livre
        while True:
            s = SUITE.match(base, pos)
            if not s:
                break
            ch2, plages2 = int(s.group(1)), _plages(s.group(2))
            d2, f2 = plages2[0]
            ref2 = _reference(livre, ch2, d2, f2)
            if len(plages2) > 1:
                ref2["autres"] = [{"verset": a, "fin": b if b != a else None} for a, b in plages2[1:]]
            debut_suite = s.start(1)
            resultats.append((debut_suite, s.end(), texte[debut_suite:s.end()], ref2))
            pos = s.end()
    return resultats


def libelle(ref):
    """{livre: Jean, chapitre: 3, verset: 16, fin: 18} → « Jean 3:16-18 »."""
    s = f"{ref['livre']} {ref['chapitre']}:{ref['verset']}"
    return s + (f"-{ref['fin']}" if ref.get("fin") else "")

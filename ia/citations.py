"""Vérification des références bibliques citées par l'IA : chaque « Livre chapitre:verset » trouvé dans une réponse
est recherché dans la Bible de l'application ; une référence introuvable est signalée au lecteur."""
import re
import unicodedata

from fidele.models import BibleVerse
from quiz.livres import LIVRES


def _cle(nom):
    sans_accents = unicodedata.normalize("NFD", nom).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sans_accents).strip().lower()


VARIANTES = {"psaume": "Psaumes", "proverbe": "Proverbes", "actes des apotres": "Actes", "cantique": "Cantique des cantiques",
             "esaie": "Ésaïe", "isaie": "Ésaïe", "ecclesiaste": "Ecclésiaste", "apocalypse de jean": "Apocalypse"}
LIVRES_PAR_CLE = {**{_cle(l): l for l in LIVRES}, **VARIANTES}
NOMS = sorted({*LIVRES, *(k for k in VARIANTES)}, key=len, reverse=True)
_ALTERNATIVES = "|".join(re.escape(_cle(n)).replace(r"\ ", r"\s+") for n in NOMS)
# Recherche sur un texte sans accents (mêmes positions) : « Esaie 53:5 », « 1 Corinthiens 13:4-7 », « Jean 3.16 »
REFERENCE = re.compile(rf"(?<![\w])({_ALTERNATIVES})\s+(\d{{1,3}})\s*[:.,]\s*(\d{{1,3}})(?:\s*[-–]\s*(\d{{1,3}}))?",
                       re.IGNORECASE)


def references(texte):
    """[(livre canonique, chapitre, verset_debut, verset_fin, texte cité)] dans l'ordre d'apparition, sans doublons."""
    plat = unicodedata.normalize("NFD", texte or "")
    # Retire les diacritiques en conservant une correspondance caractère à caractère avec le texte d'origine.
    base, positions = [], []
    for i, c in enumerate(plat):
        if unicodedata.category(c) != "Mn":
            base.append(c)
            positions.append(i)
    sans = "".join(base)
    vus, resultat = set(), []
    for m in REFERENCE.finditer(sans):
        livre = LIVRES_PAR_CLE.get(_cle(m.group(1)))
        if not livre:
            continue
        ch, debut = int(m.group(2)), int(m.group(3))
        fin = max(int(m.group(4) or debut), debut)
        cite = unicodedata.normalize("NFC", plat[positions[m.start()]:positions[m.end() - 1] + 1])
        if (livre, ch, debut, fin) not in vus:
            vus.add((livre, ch, debut, fin))
            resultat.append((livre, ch, debut, fin, cite))
    return resultat


def verifier(texte):
    """Renvoie (vérifiées, introuvables) : listes de références telles que citées. Sans Bible chargée, rien n'est
    vérifiable : toutes les références sont rendues introuvables pour être signalées."""
    ok, ko = [], []
    for livre, ch, debut, fin, cite in references(texte):
        trouves = BibleVerse.objects.filter(book__iexact=livre, chapter=ch, verse__in=[debut, fin]) \
            .values("verse").distinct().count()
        (ok if trouves == len({debut, fin}) else ko).append(cite)
    return ok, ko


def avertissement(introuvables):
    if not introuvables:
        return ""
    return ("\n\nÀ vérifier : " + ", ".join(introuvables[:5]) +
            (" n'a pas été trouvé" if len(introuvables) == 1 else " n'ont pas été trouvés") +
            " dans la Bible de l'application. Reportez-vous à votre Bible.")

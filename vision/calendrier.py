"""Calendrier chrétien calculé (aucune saisie annuelle) : fêtes fixes, fêtes mobiles (comput de Pâques) et temps
liturgiques, avec le fond de carte associé à chaque circonstance. Codes partagés avec le référentiel de versets."""
from datetime import date, timedelta

# Fonds des cartes (mêmes codes que les cartes bibliques du partage universel)
FONDS = ("aube", "nuit", "olivier", "pourpre", "sable", "ocean")

# code : (libellé, fond)
FETES = {
    "nouvel_an": ("Nouvel An", "aube"),
    "epiphanie": ("Épiphanie", "sable"),
    "cendres": ("Mercredi des Cendres", "sable"),
    "rameaux": ("Dimanche des Rameaux", "olivier"),
    "jeudi_saint": ("Jeudi saint", "pourpre"),
    "vendredi_saint": ("Vendredi saint", "pourpre"),
    "samedi_saint": ("Samedi saint", "nuit"),
    "paques": ("Pâques", "aube"),
    "lundi_paques": ("Lundi de Pâques", "aube"),
    "ascension": ("Ascension", "ocean"),
    "pentecote": ("Pentecôte", "pourpre"),
    "lundi_pentecote": ("Lundi de Pentecôte", "pourpre"),
    "veille_noel": ("Veille de Noël", "nuit"),
    "noel": ("Noël", "nuit"),
    "veillee_nouvel_an": ("Veillée de fin d'année", "nuit"),
}
SAISONS = {
    "avent": ("Temps de l'Avent", "nuit"),
    "temps_noel": ("Temps de Noël", "sable"),
    "careme": ("Temps du Carême", "pourpre"),
    "semaine_sainte": ("Semaine sainte", "pourpre"),
    "temps_pascal": ("Temps pascal", "aube"),
}
# Thèmes associés quand le référentiel n'a pas (ou plus) de verset propre à la circonstance
THEMES_LIES = {
    "nouvel_an": ["nouveau_depart", "fidelite"], "veillee_nouvel_an": ["reconnaissance", "fidelite"],
    "epiphanie": ["lumiere"], "cendres": ["saintete", "pardon"], "rameaux": ["louange"],
    "jeudi_saint": ["amour"], "vendredi_saint": ["croix"], "samedi_saint": ["esperance"],
    "paques": ["resurrection"], "lundi_paques": ["resurrection"], "ascension": ["esperance"],
    "pentecote": ["esprit"], "lundi_pentecote": ["esprit"], "veille_noel": ["incarnation"], "noel": ["incarnation"],
    "avent": ["esperance"], "temps_noel": ["incarnation", "joie"], "careme": ["saintete", "priere"],
    "semaine_sainte": ["croix"], "temps_pascal": ["resurrection", "esprit"],
}

# Thèmes du référentiel (codes stables, libellés affichés)
THEMES = {
    "foi": "Foi", "esperance": "Espérance", "amour": "Amour", "priere": "Prière", "paix": "Paix", "force": "Force",
    "consolation": "Consolation", "louange": "Louange", "grace": "Grâce", "salut": "Salut", "sagesse": "Sagesse",
    "temoignage": "Témoignage", "mission": "Mission", "lumiere": "Lumière", "famille": "Famille",
    "saintete": "Sainteté", "fidelite": "Fidélité de Dieu", "pardon": "Pardon", "reconnaissance": "Reconnaissance",
    "unite": "Unité", "perseverance": "Persévérance", "joie": "Joie", "protection": "Protection",
    "direction": "Direction", "parole": "Parole de Dieu", "esprit": "Saint-Esprit", "jeune": "Jeûne",
    "nouveau_depart": "Nouveau départ", "croix": "La croix", "resurrection": "Résurrection",
    "incarnation": "Incarnation",
}
CIRCONSTANCES = {**{c: l for c, (l, _f) in FETES.items()}, **{c: l for c, (l, _f) in SAISONS.items()},
                 "jeune": "Jeûne", "priere": "Temps de prière", "convention": "Convention"}


def paques(annee):
    """Dimanche de Pâques (calendrier grégorien, algorithme de Meeus/Jones/Butcher)."""
    a = annee % 19
    b, c = divmod(annee, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mois, jour = divmod(h + l - 7 * m + 114, 31)
    return date(annee, mois, jour + 1)


def debut_avent(annee):
    """Premier dimanche de l'Avent : quatre dimanches avant Noël (le 4e est le dernier dimanche avant le 25)."""
    noel = date(annee, 12, 25)
    quatrieme = noel - timedelta(days=(noel.weekday() + 1) % 7 or 7)
    return quatrieme - timedelta(weeks=3)


def fetes(annee):
    """{date: code} des fêtes de l'année."""
    p = paques(annee)
    jours = {
        date(annee, 1, 1): "nouvel_an", date(annee, 1, 6): "epiphanie",
        p - timedelta(days=46): "cendres", p - timedelta(days=7): "rameaux", p - timedelta(days=3): "jeudi_saint",
        p - timedelta(days=2): "vendredi_saint", p - timedelta(days=1): "samedi_saint", p: "paques",
        p + timedelta(days=1): "lundi_paques", p + timedelta(days=39): "ascension", p + timedelta(days=49): "pentecote",
        p + timedelta(days=50): "lundi_pentecote",
        date(annee, 12, 24): "veille_noel", date(annee, 12, 25): "noel", date(annee, 12, 31): "veillee_nouvel_an",
    }
    return jours


def fete(jour):
    """Code de la fête du jour, ou None."""
    return fetes(jour.year).get(jour)


def saison(jour):
    """Temps liturgique du jour (hors jours de fête), ou None."""
    p = paques(jour.year)
    if debut_avent(jour.year) <= jour <= date(jour.year, 12, 23):
        return "avent"
    if date(jour.year, 12, 26) <= jour <= date(jour.year, 12, 30) or date(jour.year, 1, 2) <= jour <= date(jour.year, 1, 5):
        return "temps_noel"
    if p - timedelta(days=45) <= jour <= p - timedelta(days=8):
        return "careme"
    if p - timedelta(days=6) <= jour <= p - timedelta(days=4):
        return "semaine_sainte"
    if p + timedelta(days=2) <= jour <= p + timedelta(days=48):
        return "temps_pascal"
    return None


def libelle(code):
    return CIRCONSTANCES.get(code) or THEMES.get(code) or code


def fond(code, defaut="aube"):
    if code in FETES:
        return FETES[code][1]
    if code in SAISONS:
        return SAISONS[code][1]
    return defaut


def calendrier(annee):
    """Fêtes de l'année, triées : [{date, code, libelle}]."""
    return [{"date": d, "code": c, "libelle": FETES[c][0]} for d, c in sorted(fetes(annee).items())]

"""Catalogue officiel des plans de lecture biblique (complément INN-32, sur le parcours INN-07).

Tout est construit à partir de la structure de la Bible (66 livres, chapitres et nombre de versets de la
versification de référence) : aucune journée vide, aucun texte inventé. Les plans de lecture continue
(Bible en 365 / 90 jours, chronologique, Nouveau Testament, Psaumes, Proverbes, Évangile de Jean) couvrent
chaque chapitre exactement une fois ; les plans thématiques sont des suites de passages bibliques choisis
(référence + intitulé descriptif). Les méditations, prières, questions et applications ne sont **pas**
fournies : elles sont rédigées par l'équipe puis validées pastoralement dans la console avant d'être exposées.

Les passages thématiques évitent les chapitres dont la numérotation diffère entre éditions (titres des
psaumes, Joël 2-3, Malachie 4, Néhémie 4, Ecclésiaste 5…) : un psaume est toujours cité en entier."""
import json
from functools import lru_cache
from pathlib import Path

from bible.livres import LIVRES

PAR_CODE = {code: {"nom": fr, "chapitres": ch} for code, fr, _en, ch in LIVRES}
ORDRE = [code for code, *_ in LIVRES]
NT = ORDRE[ORDRE.index("MAT"):]


@lru_cache(maxsize=1)
def versets_par_chapitre():
    chemin = Path(__file__).resolve().parent.parent / "bible" / "donnees" / "versification_kjv.json"
    return json.loads(chemin.read_text(encoding="utf-8"))


def lecture(code, debut, fin=None, verset_debut=None, verset_fin=None):
    l = {"livre": PAR_CODE[code]["nom"], "code": code, "debut": debut, "fin": fin or debut}
    if verset_debut:
        l["verset_debut"], l["verset_fin"] = verset_debut, verset_fin
    return l


def chapitres(segments):
    """[(code, debut, fin)] → [(code, chapitre, poids en versets)]."""
    v = versets_par_chapitre()
    return [(code, c, v[code][c - 1]) for code, debut, fin in segments for c in range(debut, fin + 1)]


def regrouper(suite):
    """Chapitres consécutifs d'un même livre → une lecture « Livre a-b »."""
    lectures = []
    for code, c, _poids in suite:
        if lectures and lectures[-1]["code"] == code and lectures[-1]["fin"] == c - 1:
            lectures[-1]["fin"] = c
        else:
            lectures.append(lecture(code, c))
    return lectures


def repartir(suite, jours):
    """Répartit une suite de chapitres (dans l'ordre) en `jours` journées de longueur équilibrée (en versets),
    sans couper un chapitre ; chaque journée reçoit au moins un chapitre."""
    if len(suite) < jours:
        raise ValueError("Moins de chapitres que de jours")
    resultat, i, reste = [], 0, sum(p for *_, p in suite)
    for j in range(jours):
        jours_restants = jours - j
        cible = reste / jours_restants
        journee, poids = [suite[i]], suite[i][2]
        i += 1
        # on ajoute tant que cela rapproche de la cible et qu'il reste au moins un chapitre par journée suivante
        while i < len(suite) and len(suite) - i > jours_restants - 1:
            if abs(poids + suite[i][2] - cible) <= abs(poids - cible):
                journee.append(suite[i])
                poids += suite[i][2]
                i += 1
            else:
                break
        if j == jours - 1:  # dernière journée : tout le reste
            journee += suite[i:]
            i = len(suite)
        reste -= sum(p for *_, p in journee)
        resultat.append(regrouper(journee))
    return resultat


TOUT = [(code, 1, PAR_CODE[code]["chapitres"]) for code in ORDRE]

# Ordre chronologique approximatif des événements et de la rédaction (chaque chapitre une seule fois)
CHRONOLOGIQUE = [
    ("GEN", 1, 11), ("JOB", 1, 42), ("GEN", 12, 50), ("EXO", 1, 40), ("LEV", 1, 27), ("NUM", 1, 36),
    ("DEU", 1, 34), ("PSA", 90, 90), ("JOS", 1, 24), ("JDG", 1, 21), ("RUT", 1, 4), ("1SA", 1, 31),
    ("1CH", 1, 10), ("PSA", 1, 41), ("2SA", 1, 24), ("1CH", 11, 29), ("PSA", 42, 72), ("1KI", 1, 11),
    ("2CH", 1, 9), ("PRO", 1, 31), ("SNG", 1, 8), ("ECC", 1, 12), ("PSA", 73, 89), ("1KI", 12, 22),
    ("2CH", 10, 20), ("OBA", 1, 1), ("2KI", 1, 14), ("2CH", 21, 25), ("JON", 1, 4), ("JOL", 1, 3),
    ("AMO", 1, 9), ("HOS", 1, 14), ("2KI", 15, 17), ("2CH", 26, 28), ("ISA", 1, 39), ("MIC", 1, 7),
    ("2KI", 18, 20), ("2CH", 29, 32), ("ISA", 40, 66), ("NAM", 1, 3), ("2KI", 21, 23), ("2CH", 33, 35),
    ("ZEP", 1, 3), ("HAB", 1, 3), ("JER", 1, 52), ("2KI", 24, 25), ("2CH", 36, 36), ("LAM", 1, 5),
    ("EZK", 1, 48), ("DAN", 1, 12), ("PSA", 91, 106), ("EZR", 1, 6), ("HAG", 1, 2), ("ZEC", 1, 14),
    ("EST", 1, 10), ("EZR", 7, 10), ("NEH", 1, 13), ("PSA", 107, 150), ("MAL", 1, 4),
    ("MAT", 1, 28), ("MRK", 1, 16), ("LUK", 1, 24), ("JHN", 1, 21), ("ACT", 1, 12), ("JAS", 1, 5),
    ("ACT", 13, 14), ("GAL", 1, 6), ("ACT", 15, 18), ("1TH", 1, 5), ("2TH", 1, 3), ("ACT", 19, 20),
    ("1CO", 1, 16), ("2CO", 1, 13), ("ROM", 1, 16), ("ACT", 21, 28), ("EPH", 1, 6), ("PHP", 1, 4),
    ("COL", 1, 4), ("PHM", 1, 1), ("1TI", 1, 6), ("TIT", 1, 3), ("2TI", 1, 4), ("HEB", 1, 13),
    ("1PE", 1, 5), ("2PE", 1, 3), ("JUD", 1, 1), ("1JN", 1, 5), ("2JN", 1, 1), ("3JN", 1, 1),
    ("REV", 1, 22),
]


def un_chapitre_par_jour(segments):
    return [[lecture(code, c)] for code, c, _ in chapitres(segments)]


def psaumes_30():
    """Les 150 psaumes en 30 jours : le jour n, psaumes n, n+30, n+60, n+90 et n+120."""
    return [[lecture("PSA", n + 30 * k) for k in range(5)] for n in range(1, 31)]


def P(code, chapitre, verset_debut=None, verset_fin=None, fin=None):
    return lecture(code, chapitre, fin, verset_debut, verset_fin)


# Plans thématiques : (intitulé descriptif, [passages])
THEMES = {
    "nouveaux-convertis": [
        ("La nouvelle naissance", [P("JHN", 3, 1, 21)]),
        ("La paix avec Dieu", [P("ROM", 5, 1, 11)]),
        ("Sauvés par grâce", [P("EPH", 2, 1, 10)]),
        ("Une nouvelle créature", [P("2CO", 5, 11, 21)]),
        ("Marcher dans la lumière", [P("1JN", 1, 1, 10)]),
        ("L'assurance du salut", [P("1JN", 5, 1, 13)]),
        ("Le bon berger", [P("JHN", 10, 1, 30)]),
        ("L'Écriture inspirée de Dieu", [P("2TI", 3, 10, 17)]),
        ("Méditer la Parole", [P("PSA", 1), P("PSA", 19)]),
        ("Apprendre à prier", [P("MAT", 6, 5, 15)]),
        ("Prière et paix", [P("PHP", 4, 4, 9)]),
        ("La vie de l'Église", [P("ACT", 2, 37, 47)]),
        ("Ne pas abandonner les assemblées", [P("HEB", 10, 19, 25)]),
        ("Le baptême et la vie nouvelle", [P("ROM", 6, 1, 14)]),
        ("Faire des disciples", [P("MAT", 28, 16, 20)]),
        ("Le Saint-Esprit promis", [P("JHN", 14, 15, 27)]),
        ("Marcher selon l'Esprit", [P("GAL", 5, 16, 26)]),
        ("Face à la tentation", [P("1CO", 10, 1, 13)]),
        ("Dans les épreuves", [P("JAS", 1, 2, 18)]),
        ("Jésus tenté au désert", [P("MAT", 4, 1, 11)]),
        ("Grandir dans le salut", [P("1PE", 2, 1, 12)]),
        ("Un sacrifice vivant", [P("ROM", 12, 1, 21)]),
        ("Revêtir l'homme nouveau", [P("COL", 3, 1, 17)]),
        ("Sel de la terre et lumière du monde", [P("MAT", 5, 1, 16)]),
        ("Pardonner", [P("MAT", 18, 21, 35)]),
        ("La joie du pardon de Dieu", [P("LUK", 15, 1, 32)]),
        ("La sainte cène", [P("1CO", 11, 23, 34)]),
        ("Donner avec joie", [P("2CO", 9, 6, 15)]),
        ("Témoins de Jésus-Christ", [P("ACT", 1, 1, 11)]),
        ("Celui qui a commencé l'œuvre l'achèvera", [P("PHP", 1, 3, 11)]),
    ],
    "priere": [
        ("Le Notre Père", [P("MAT", 6, 5, 15)]),
        ("Demandez, cherchez, frappez", [P("LUK", 11, 1, 13)]),
        ("Persévérer et s'humilier", [P("LUK", 18, 1, 14)]),
        ("Gethsémané", [P("MAT", 26, 36, 46)]),
        ("La prière de Jésus pour les siens", [P("JHN", 17, 1, 26)]),
        ("Ne vous inquiétez de rien", [P("PHP", 4, 4, 9)]),
        ("Priez sans cesse", [P("1TH", 5, 12, 24)]),
        ("La prière fervente du juste", [P("JAS", 5, 13, 18)]),
        ("Prier en tout temps", [P("EPH", 6, 10, 20)]),
        ("La prière de Paul pour l'Église", [P("EPH", 3, 14, 21)]),
        ("Prier pour les autres", [P("COL", 1, 9, 14)]),
        ("Prier pour tous les hommes", [P("1TI", 2, 1, 8)]),
        ("L'Esprit intercède", [P("ROM", 8, 26, 39)]),
        ("Le trône de la grâce", [P("HEB", 4, 14, 16)]),
        ("L'assurance d'être exaucé", [P("1JN", 5, 13, 15)]),
        ("Prière de repentance", [P("PSA", 51)]),
        ("Soif de Dieu", [P("PSA", 63)]),
        ("Intercéder pour son peuple", [P("NEH", 1, 1, 11)]),
        ("Confession et supplication", [P("DAN", 9, 1, 19)]),
        ("Élie au Carmel", [P("1KI", 18, 20, 46)]),
        ("La prière de l'Église", [P("ACT", 4, 23, 31)]),
    ],
    "jeune": [
        ("Jeûner devant le Père", [P("MAT", 6, 16, 18)]),
        ("Le jeûne qui plaît à Dieu", [P("ISA", 58, 1, 14)]),
        ("Revenez à moi de tout votre cœur", [P("JOL", 2, 12, 17)]),
        ("Esther et le peuple jeûnent", [P("EST", 4, 1, 17)]),
        ("S'humilier devant Dieu", [P("EZR", 8, 21, 23)]),
        ("Josaphat cherche l'Éternel", [P("2CH", 20, 1, 30)]),
        ("Confession du peuple", [P("NEH", 9, 1, 21)]),
        ("Daniel s'humilie", [P("DAN", 10, 1, 21)]),
        ("Le jeûne de Ninive", [P("JON", 3, 1, 10)]),
        ("Jésus au désert", [P("MAT", 4, 1, 11)]),
        ("Quand l'époux leur sera enlevé", [P("MAT", 9, 14, 17)]),
        ("Jeûne et envoi en mission", [P("ACT", 13, 1, 3)]),
        ("Jeûne et prière pour les anciens", [P("ACT", 14, 21, 28)]),
        ("David jeûne et prie", [P("2SA", 12, 15, 23)]),
    ],
    "foi": [
        ("La foi des anciens", [P("HEB", 11, 1, 16)]),
        ("Par la foi", [P("HEB", 11, 17, 40)]),
        ("Abraham, père des croyants", [P("ROM", 4, 1, 25)]),
        ("Abram crut à l'Éternel", [P("GEN", 15, 1, 21)]),
        ("La foi éprouvée", [P("GEN", 22, 1, 19)]),
        ("La foi vient de ce qu'on entend", [P("ROM", 10, 1, 17)]),
        ("Ayez foi en Dieu", [P("MRK", 11, 12, 26)]),
        ("La foi du centenier", [P("MAT", 8, 5, 13)]),
        ("Ta foi t'a sauvée", [P("MRK", 5, 21, 43)]),
        ("Marcher sur les eaux", [P("MAT", 14, 22, 33)]),
        ("Viens au secours de mon incrédulité", [P("MRK", 9, 14, 29)]),
        ("Augmente-nous la foi", [P("LUK", 17, 1, 10)]),
        ("La foi et les œuvres", [P("JAS", 2, 14, 26)]),
        ("Vivre dans la foi au Fils de Dieu", [P("GAL", 2, 15, 21)]),
        ("Sauvés par le moyen de la foi", [P("EPH", 2, 1, 10)]),
        ("Une foi plus précieuse que l'or", [P("1PE", 1, 3, 12)]),
        ("La fournaise ardente", [P("DAN", 3, 1, 30)]),
        ("Les murailles de Jéricho", [P("JOS", 6, 1, 27)]),
        ("David et Goliath", [P("1SA", 17, 32, 54)]),
        ("Je me réjouirai en l'Éternel", [P("HAB", 3, 16, 19)]),
        ("J'ai gardé la foi", [P("2TI", 4, 1, 8)]),
    ],
    "saint-esprit": [
        ("Un autre consolateur", [P("JHN", 14, 15, 31)]),
        ("L'Esprit de vérité", [P("JHN", 16, 4, 15)]),
        ("Vous recevrez une puissance", [P("ACT", 1, 1, 11)]),
        ("La Pentecôte", [P("ACT", 2, 1, 21)]),
        ("Remplis du Saint-Esprit", [P("ACT", 4, 23, 37)]),
        ("Samarie reçoit l'Esprit", [P("ACT", 8, 4, 25)]),
        ("L'Esprit descend sur les païens", [P("ACT", 10, 34, 48)]),
        ("Les disciples d'Éphèse", [P("ACT", 19, 1, 10)]),
        ("Conduits par l'Esprit", [P("ROM", 8, 1, 17)]),
        ("L'Esprit nous aide dans notre faiblesse", [P("ROM", 8, 18, 30)]),
        ("L'Esprit révèle les choses de Dieu", [P("1CO", 2, 1, 16)]),
        ("Les dons de l'Esprit", [P("1CO", 12, 1, 31)]),
        ("Édifier l'Église", [P("1CO", 14, 1, 25)]),
        ("Le fruit de l'Esprit", [P("GAL", 5, 13, 26)]),
        ("Scellés du Saint-Esprit", [P("EPH", 1, 3, 14)]),
        ("N'attristez pas le Saint-Esprit", [P("EPH", 4, 25, 32)]),
        ("Soyez remplis de l'Esprit", [P("EPH", 5, 15, 21)]),
        ("Un esprit nouveau", [P("EZK", 36, 22, 32)]),
        ("Les ossements desséchés", [P("EZK", 37, 1, 14)]),
        ("Le Père donne le Saint-Esprit", [P("LUK", 11, 9, 13)]),
        ("Des fleuves d'eau vive", [P("JHN", 7, 37, 39)]),
    ],
    "famille": [
        ("Le mariage voulu par Dieu", [P("GEN", 2, 18, 25)]),
        ("Maris et femmes", [P("EPH", 5, 21, 33)]),
        ("Parents et enfants", [P("EPH", 6, 1, 4)]),
        ("La vie de famille", [P("COL", 3, 12, 21)]),
        ("Vivre ensemble avec sagesse", [P("1PE", 3, 1, 12)]),
        ("Enseigner ses enfants", [P("DEU", 6, 1, 25)]),
        ("Si l'Éternel ne bâtit la maison", [P("PSA", 127), P("PSA", 128)]),
        ("La femme vertueuse", [P("PRO", 31, 10, 31)]),
        ("La fidélité de Ruth", [P("RUT", 1, 1, 22)]),
        ("L'amour", [P("1CO", 13, 1, 13)]),
        ("Les instructions d'un père", [P("PRO", 4, 1, 27)]),
        ("Moi et ma maison", [P("JOS", 24, 14, 28)]),
        ("Jésus grandissait en sagesse", [P("LUK", 2, 39, 52)]),
        ("Prendre soin des siens", [P("1TI", 5, 1, 8)]),
    ],
    "pardon": [
        ("Pardonne-nous nos offenses", [P("MAT", 6, 9, 15)]),
        ("Soixante-dix fois sept fois", [P("MAT", 18, 15, 35)]),
        ("Le fils prodigue", [P("LUK", 15, 11, 32)]),
        ("Heureux celui à qui la transgression est remise", [P("PSA", 32)]),
        ("Il pardonne toutes tes iniquités", [P("PSA", 103)]),
        ("Si nous confessons nos péchés", [P("1JN", 1, 5, 2, fin=2)]),
        ("Joseph pardonne à ses frères", [P("GEN", 45, 1, 15)]),
        ("Dieu l'a changé en bien", [P("GEN", 50, 15, 21)]),
        ("Père, pardonne-leur", [P("LUK", 23, 32, 43)]),
        ("Pardonnez-vous réciproquement", [P("EPH", 4, 25, 32)]),
        ("Comme Christ vous a pardonné", [P("COL", 3, 12, 17)]),
        ("Ses nombreux péchés sont pardonnés", [P("LUK", 7, 36, 50)]),
        ("Je ne te condamne pas", [P("JHN", 8, 1, 11)]),
        ("Surmonte le mal par le bien", [P("ROM", 12, 14, 21)]),
    ],
    "bapteme": [
        ("Le baptême de Jésus", [P("MAT", 3, 1, 17)]),
        ("Baptisez-les", [P("MAT", 28, 16, 20)]),
        ("Repentez-vous et soyez baptisés", [P("ACT", 2, 36, 41)]),
        ("L'eunuque éthiopien", [P("ACT", 8, 26, 40)]),
        ("Le geôlier de Philippes", [P("ACT", 16, 25, 34)]),
        ("Ensevelis avec lui par le baptême", [P("ROM", 6, 1, 14)]),
        ("Ensevelis et ressuscités avec Christ", [P("COL", 2, 6, 15)]),
    ],
    "leadership": [
        ("Le conseil de Jéthro", [P("EXO", 18, 13, 27)]),
        ("Josué établi à la suite de Moïse", [P("NUM", 27, 12, 23)]),
        ("Fortifie-toi et prends courage", [P("JOS", 1, 1, 18)]),
        ("L'Éternel regarde au cœur", [P("1SA", 16, 1, 13)]),
        ("Celui qui gouverne avec justice", [P("2SA", 23, 1, 7)]),
        ("La sagesse demandée par Salomon", [P("1KI", 3, 1, 15)]),
        ("Néhémie entreprend", [P("NEH", 2, 1, 20)]),
        ("Persévérer malgré l'opposition", [P("NEH", 6, 1, 16)]),
        ("Le plus grand sera serviteur", [P("MAT", 20, 20, 28)]),
        ("Le lavement des pieds", [P("JHN", 13, 1, 17)]),
        ("Servir et donner sa vie", [P("MRK", 10, 35, 45)]),
        ("Des hommes de bon témoignage", [P("ACT", 6, 1, 7)]),
        ("Paul aux anciens d'Éphèse", [P("ACT", 20, 17, 38)]),
        ("Les qualités des responsables", [P("1TI", 3, 1, 13)]),
        ("L'ancien irréprochable", [P("TIT", 1, 5, 9)]),
        ("Paissez le troupeau", [P("1PE", 5, 1, 11)]),
        ("Un ouvrier approuvé", [P("2TI", 2, 1, 15)]),
        ("Les sentiments de Jésus-Christ", [P("PHP", 2, 1, 11)]),
        ("Faute de direction le peuple tombe", [P("PRO", 11, 1, 14)]),
        ("Les bergers d'Israël", [P("EZK", 34, 1, 16)]),
        ("Pais mes brebis", [P("JHN", 21, 15, 19)]),
    ],
    "evangelisation": [
        ("Faites de toutes les nations des disciples", [P("MAT", 28, 16, 20)]),
        ("Prêchez la bonne nouvelle", [P("MRK", 16, 14, 20)]),
        ("Vous êtes témoins de ces choses", [P("LUK", 24, 36, 53)]),
        ("Jusqu'aux extrémités de la terre", [P("ACT", 1, 1, 11)]),
        ("La prédication de Pierre", [P("ACT", 2, 14, 41)]),
        ("Au nom de Jésus", [P("ACT", 3, 1, 26)]),
        ("Philippe et l'eunuque", [P("ACT", 8, 26, 40)]),
        ("Paul à Athènes", [P("ACT", 17, 16, 34)]),
        ("Je n'ai point honte de l'Évangile", [P("ROM", 1, 8, 17)]),
        ("Comment croiront-ils ?", [P("ROM", 10, 8, 17)]),
        ("Tout à tous", [P("1CO", 9, 16, 27)]),
        ("L'Évangile annoncé", [P("1CO", 15, 1, 11)]),
        ("Ambassadeurs pour Christ", [P("2CO", 5, 11, 21)]),
        ("La Samaritaine", [P("JHN", 4, 1, 42)]),
        ("Venez et voyez", [P("JHN", 1, 35, 51)]),
        ("La brebis perdue", [P("LUK", 15, 1, 10)]),
        ("Zachée", [P("LUK", 19, 1, 10)]),
        ("La moisson est grande", [P("MAT", 9, 35, 38)]),
        ("Une parole accompagnée de grâce", [P("COL", 4, 2, 6)]),
        ("Rendre compte de l'espérance", [P("1PE", 3, 13, 18)]),
        ("Les pieds de celui qui annonce la paix", [P("ISA", 52, 7, 10)]),
    ],
    "finances": [
        ("C'est lui qui te donne de la force", [P("DEU", 8, 1, 20)]),
        ("Honore l'Éternel avec tes biens", [P("PRO", 3, 1, 12)]),
        ("Apportez toutes les dîmes", [P("MAL", 3, 6, 12)]),
        ("Des trésors dans le ciel", [P("MAT", 6, 19, 34)]),
        ("Gardez-vous de l'avarice", [P("LUK", 12, 13, 34)]),
        ("Fidèle dans les moindres choses", [P("LUK", 16, 1, 13)]),
        ("La piété avec le contentement", [P("1TI", 6, 6, 19)]),
        ("La grâce de la libéralité", [P("2CO", 8, 1, 15)]),
        ("Dieu aime celui qui donne avec joie", [P("2CO", 9, 6, 15)]),
        ("J'ai appris à être content", [P("PHP", 4, 10, 20)]),
        ("La fourmi et le paresseux", [P("PRO", 6, 1, 11)]),
        ("Le riche et le pauvre", [P("PRO", 22, 1, 9)]),
        ("Ne me donne ni pauvreté ni richesse", [P("PRO", 30, 7, 9)]),
        ("L'offrande de la veuve", [P("LUK", 21, 1, 4)]),
        ("Le jeune homme riche", [P("MRK", 10, 17, 31)]),
        ("La parabole des mines", [P("LUK", 19, 11, 27)]),
        ("La parabole des talents", [P("MAT", 25, 14, 30)]),
        ("Tout était commun entre eux", [P("ACT", 4, 32, 37)]),
        ("Ne vous livrez pas à l'amour de l'argent", [P("HEB", 13, 1, 8)]),
        ("Avertissement aux riches", [P("JAS", 5, 1, 6)]),
        ("Abram donne la dîme", [P("GEN", 14, 17, 24)]),
    ],
}


def _theme(code):
    return [(titre, passages) for titre, passages in THEMES[code]]


def _continu(journees):
    return [("", j) for j in journees]


# Définition des plans : code → métadonnées et constructeur des journées [(titre, [lectures])]
PLANS = {
    "bible-365": dict(
        titre="La Bible en un an", categorie="bible", public="tous",
        description="Toute la Bible en 365 jours, dans l'ordre des livres, en portions équilibrées.",
        jours=lambda: _continu(repartir(chapitres(TOUT), 365))),
    "bible-90": dict(
        titre="La Bible en 90 jours", categorie="bible", public="tous",
        description="Lecture intensive de toute la Bible en trois mois (environ 13 chapitres par jour).",
        jours=lambda: _continu(repartir(chapitres(TOUT), 90))),
    "bible-chronologique": dict(
        titre="La Bible chronologique", categorie="chronologique", public="tous",
        description="Toute la Bible en 365 jours dans l'ordre approximatif des événements : livres historiques, "
                    "prophètes et psaumes à leur place, épîtres insérées dans le récit des Actes.",
        jours=lambda: _continu(repartir(chapitres(CHRONOLOGIQUE), 365))),
    "nouveau-testament": dict(
        titre="Le Nouveau Testament en 260 jours", categorie="nouveau_testament", public="tous",
        description="Un chapitre par jour : du lundi au vendredi pendant un an, ou chaque jour pendant neuf mois.",
        jours=lambda: _continu(un_chapitre_par_jour([(c, 1, PAR_CODE[c]["chapitres"]) for c in NT]))),
    "psaumes-30": dict(
        titre="Les Psaumes en 30 jours", categorie="livre", theme="Psaumes", public="tous",
        description="Les 150 psaumes en un mois : cinq psaumes par jour.",
        jours=lambda: _continu(psaumes_30())),
    "proverbes-31": dict(
        titre="Les Proverbes en 31 jours", categorie="livre", theme="Proverbes", public="tous",
        description="Un chapitre des Proverbes par jour : la sagesse pour chaque jour du mois.",
        jours=lambda: _continu(un_chapitre_par_jour([("PRO", 1, 31)]))),
    "decouvrir-christ": dict(
        titre="Découvrir Jésus-Christ", categorie="livre", theme="Évangile de Jean", public="tous",
        description="L'Évangile selon Jean en 21 jours, un chapitre par jour, pour rencontrer Jésus-Christ.",
        jours=lambda: _continu(un_chapitre_par_jour([("JHN", 1, 21)]))),
    "nouveaux-convertis": dict(
        titre="Les premiers pas avec Christ", categorie="thematique", theme="Nouveaux convertis",
        public="nouveaux_convertis",
        description="Trente passages pour poser les fondements de la vie chrétienne : salut, Parole, prière, "
                    "Église, baptême, Saint-Esprit, combat de la foi.",
        jours=lambda: _theme("nouveaux-convertis")),
    "priere": dict(
        titre="Apprendre à prier", categorie="thematique", theme="Prière", public="tous",
        description="Vingt et un jours avec les prières et l'enseignement de la Bible sur la prière.",
        jours=lambda: _theme("priere")),
    "jeune": dict(
        titre="Jeûne et consécration", categorie="thematique", theme="Jeûne", public="tous",
        description="Quatorze passages sur le jeûne biblique, l'humiliation et la consécration.",
        jours=lambda: _theme("jeune")),
    "foi": dict(
        titre="Grandir dans la foi", categorie="thematique", theme="Foi", public="tous",
        description="Vingt et un passages sur la foi : ses témoins, ses épreuves et ses victoires.",
        jours=lambda: _theme("foi")),
    "saint-esprit": dict(
        titre="Le Saint-Esprit", categorie="thematique", theme="Saint-Esprit", public="tous",
        description="Vingt et un jours pour découvrir la personne et l'œuvre du Saint-Esprit.",
        jours=lambda: _theme("saint-esprit")),
    "famille": dict(
        titre="La famille selon Dieu", categorie="thematique", theme="Famille", public="familles",
        description="Quatorze passages sur le mariage, les parents, les enfants et la vie de foyer.",
        jours=lambda: _theme("famille")),
    "pardon": dict(
        titre="Le pardon", categorie="thematique", theme="Pardon", public="tous",
        description="Quatorze passages sur le pardon reçu de Dieu et le pardon accordé aux autres.",
        jours=lambda: _theme("pardon")),
    "bapteme": dict(
        titre="Se préparer au baptême", categorie="thematique", theme="Baptême", public="nouveaux_convertis",
        description="Sept passages sur le baptême biblique.",
        jours=lambda: _theme("bapteme")),
    "leadership": dict(
        titre="Servir et conduire", categorie="thematique", theme="Leadership", public="responsables",
        description="Vingt et un passages sur le leadership serviteur selon la Bible.",
        jours=lambda: _theme("leadership")),
    "evangelisation": dict(
        titre="Témoins de l'Évangile", categorie="thematique", theme="Évangélisation", public="tous",
        description="Vingt et un passages sur la mission et l'annonce de l'Évangile.",
        jours=lambda: _theme("evangelisation")),
    "finances": dict(
        titre="L'argent et la générosité", categorie="thematique", theme="Finances", public="tous",
        description="Vingt et un passages sur la gestion des biens, le contentement et le don.",
        jours=lambda: _theme("finances")),
}


def verifier_passage(l):
    """Lève ValueError si la référence n'existe pas dans la versification de référence."""
    v = versets_par_chapitre()
    code = l["code"]
    if code not in PAR_CODE:
        raise ValueError(f"Livre inconnu : {code}")
    for c in (l["debut"], l["fin"]):
        if not 1 <= c <= PAR_CODE[code]["chapitres"]:
            raise ValueError(f"{code} {c} : chapitre inexistant")
    if l["fin"] < l["debut"]:
        raise ValueError(f"{code} : chapitres inversés")
    if l.get("verset_debut"):
        if not 1 <= l["verset_debut"] <= v[code][l["debut"] - 1]:
            raise ValueError(f"{code} {l['debut']}:{l['verset_debut']} : verset inexistant")
        vf = l.get("verset_fin")
        if vf and not 1 <= vf <= v[code][l["fin"] - 1]:
            raise ValueError(f"{code} {l['fin']}:{vf} : verset inexistant")
        if l["fin"] == l["debut"] and vf and vf < l["verset_debut"]:
            raise ValueError(f"{code} {l['debut']} : versets inversés")


def construire(code):
    """→ (métadonnées, [(titre, lectures)]) ; chaque journée est vérifiée (au moins une lecture valide)."""
    d = dict(PLANS[code])
    jours = d.pop("jours")()
    for _titre, lectures in jours:
        if not lectures:
            raise ValueError(f"{code} : journée vide")
        for l in lectures:
            verifier_passage(l)
    return d, jours

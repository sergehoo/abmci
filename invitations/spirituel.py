"""Dimension spirituelle des invitations : versets contextuels, modèles de messages, exhortation IA facultative.

Aucun verset n'est inventé : chaque passage proposé ou retenu vient du référentiel validé, des thèmes de la Vision
ou des temps forts, et son texte est relu dans l'édition biblique (absent de l'édition → écarté). L'IA ne rédige
qu'une exhortation, sans citation ni référence biblique (vérifié avant de la proposer).
"""
import re

from django.utils import timezone

VERSION = "LSG"
MAX_VERSETS = 2
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre")

# Mots de la catégorie, du titre ou de la description → thèmes du référentiel (vision.calendrier.THEMES)
MOTS_THEMES = (
    (("jeûne", "jeune"), ["jeune", "priere"]),
    (("prière", "priere", "intercession", "veillée", "veillee"), ["priere", "foi"]),
    (("évangélis", "evangelis", "croisade", "mission"), ["mission", "salut", "temoignage"]),
    (("convention", "conférence", "conference", "séminaire", "seminaire", "retraite"), ["parole", "unite", "foi"]),
    (("jeunesse", "jeunes", "étudiant", "etudiant"), ["force", "direction"]),
    (("mariage", "couple", "famille", "femmes", "hommes"), ["famille", "amour"]),
    (("funérailles", "funerailles", "deuil", "obsèques", "obseques"), ["consolation", "esperance"]),
    (("action de grâce", "action de grace", "célébration", "celebration", "anniversaire", "bénédiction",
      "benediction"), ["reconnaissance", "louange", "joie"]),
    (("baptême", "bapteme"), ["salut", "nouveau_depart"]),
    (("formation", "école", "ecole", "enseignement"), ["sagesse", "parole"]),
    (("culte",), ["louange", "parole", "foi"]),
)
THEMES_DEFAUT = ["unite", "louange", "foi"]

MODELES_DEFAUT = [
    {"id": "defaut-culte", "nom": "Culte et rassemblement", "categorie": "culte",
     "titre": "Invitation · {evenement}",
     "corps": "Bien-aimé(e) {prenom}, {organisateur} vous invite à « {evenement} » le {date} à {heure}, {lieu}. "
              "Venez adorer le Seigneur avec la famille de l'église : votre présence est une bénédiction."},
    {"id": "defaut-priere", "nom": "Prière et jeûne", "categorie": "priere",
     "titre": "Appel à la prière · {evenement}",
     "corps": "{prenom}, l'église se rassemble pour « {evenement} » le {date} à {heure} ({lieu}). "
              "Joignons nos cœurs dans la prière : le Seigneur répond à ceux qui le cherchent."},
    {"id": "defaut-conference", "nom": "Conférence / convention", "categorie": "conference",
     "titre": "Vous êtes invité(e) · {evenement}",
     "corps": "Cher(e) {prenom}, {organisateur} a la joie de vous inviter à « {evenement} », du {date} à {heure}, "
              "{lieu}. Un temps de Parole, de communion et de renouvellement vous attend."},
    {"id": "defaut-celebration", "nom": "Célébration / action de grâce", "categorie": "celebration",
     "titre": "Célébrons ensemble · {evenement}",
     "corps": "{prenom}, venez rendre grâce avec nous lors de « {evenement} », le {date} à {heure}, {lieu}. "
              "Ensemble, célébrons la fidélité de Dieu."},
]
PLACEHOLDERS = ("prenom", "nom", "evenement", "date", "heure", "lieu", "assemblee", "organisateur")
_MOTIF = re.compile(r"\{(" + "|".join(PLACEHOLDERS) + r")\}")


# ------------------------------------------------------------------------------------------------ dates et rendu
def date_fr(dt):
    d = timezone.localtime(dt)
    return f"{JOURS[d.weekday()]} {d.day}{'er' if d.day == 1 else ''} {MOIS[d.month - 1]} {d.year}"


def heure_fr(dt):
    return timezone.localtime(dt).strftime("%H:%M")


def organisateur(campagne):
    ev = campagne.evenement
    return campagne.organisateur or (ev.eglise.name if ev.eglise_id else "L'ABMCI")


def valeurs(campagne, fidele=None):
    ev = campagne.evenement
    user = getattr(fidele, "user", None)
    return {
        "prenom": (user.first_name or user.get_full_name() or user.username) if user else "",
        "nom": (user.get_full_name() or user.username) if user else "",
        "evenement": ev.titre, "date": date_fr(ev.date_debut), "heure": heure_fr(ev.date_debut), "lieu": ev.lieu,
        "assemblee": ev.eglise.name if ev.eglise_id else "toutes les assemblées", "organisateur": organisateur(campagne),
    }


def rendre(texte, vals):
    """Remplace uniquement les variables connues (aucune évaluation de format). Les retours à la ligne et les
    paragraphes de l'auteur sont conservés ; seuls les espaces répétés et les lignes vides en trop sont réduits."""
    rendu = _MOTIF.sub(lambda m: str(vals.get(m.group(1), "")), texte or "")
    rendu = re.sub(r"[^\S\n]*(?:\r\n?|\n)[^\S\n]*", "\n", rendu)
    rendu = re.sub(r"[^\S\n]{2,}", " ", rendu)
    return re.sub(r"\n{3,}", "\n\n", rendu).replace(" ,", ",").strip()


def titre_notification(campagne, fidele=None):
    # Un titre tient sur une ligne (objet d'e-mail, notification)
    return " ".join(rendre(campagne.titre or "Invitation · {evenement}", valeurs(campagne, fidele)).split())[:160]


def message(campagne, fidele=None):
    return rendre(campagne.message, valeurs(campagne, fidele))


# ------------------------------------------------------------------------------------------------ versets
def _tags_evenement(ev):
    texte = " ".join([ev.type.name if ev.type_id else "", ev.titre or "", (ev.description or "")[:400]]).lower()
    tags = []
    for mots, themes in MOTS_THEMES:
        if any(m in texte for m in mots):
            tags += [t for t in themes if t not in tags]
    return tags or list(THEMES_DEFAUT)


def proposer_versets(evenement, nombre=6):
    """Passages contextuels (texte relu dans l'édition) : temps fort lié, thèmes de la Vision, calendrier chrétien,
    catégorie de l'événement. Chaque proposition indique son origine."""
    from vision import calendrier
    from vision.models import TempsFort
    from vision.moteur import _candidats_referentiel, _candidats_references, themes_actifs
    from vision.references import passage

    jour = timezone.localdate(evenement.date_debut)
    sources = []
    for tf in TempsFort.objects.filter(evenement=evenement, actif=True):
        sources.append((_candidats_references(tf.references, "temps_fort"), "temps_fort", f"Temps fort : {tf.titre}"))
    annuel, mensuel = themes_actifs(jour)
    if mensuel:
        sources.append((_candidats_references(mensuel.references, "theme_mois"), "theme_mois",
                        f"Thème du mois : {mensuel.titre}"))
    if annuel:
        sources.append((_candidats_references(annuel.references, "theme_annee"), "theme_annee",
                        f"Thème de l'année : {annuel.titre}"))
    circonstance = calendrier.fete(jour) or calendrier.saison(jour)
    if circonstance:
        tags = [circonstance, *calendrier.THEMES_LIES.get(circonstance, [])]
        sources.append((_candidats_referentiel(tags), "calendrier", calendrier.libelle(circonstance)))
    tags = _tags_evenement(evenement)
    sources.append((_candidats_referentiel(tags), "categorie",
                    "Thèmes : " + ", ".join(calendrier.THEMES.get(t, t) for t in tags[:3])))

    vus, sortie = set(), []
    for candidats, source, motif in sources:
        for c in sorted(candidats, key=lambda c: c["cle"]):
            if c["cle"] in vus:
                continue
            p = passage(VERSION, c)
            if not p:
                continue
            vus.add(c["cle"])
            sortie.append({"cle": c["cle"], "reference": p["reference"], "texte": p["texte"], "source": source,
                           "motif": motif})
            if len(sortie) >= nombre:
                return sortie
    return sortie


def valider_versets(saisies):
    """Passages retenus par l'organisateur (références) : texte relu dans l'édition ; (versets, erreurs)."""
    from vision.references import analyser, cle, passage
    versets, erreurs = [], []
    for s in (saisies or [])[:MAX_VERSETS * 2]:
        ref = s.get("reference") if isinstance(s, dict) else s
        r = analyser(str(ref or ""))
        p = passage(VERSION, r) if r else None
        if not p:
            erreurs.append(f"Passage introuvable dans l'édition {VERSION} : {ref}.")
            continue
        if any(v["cle"] == cle(r) for v in versets):
            continue
        versets.append({"cle": cle(r), "reference": p["reference"], "texte": p["texte"], "version": VERSION})
    if len(versets) > MAX_VERSETS:
        erreurs.append(f"{MAX_VERSETS} passages au maximum.")
        versets = versets[:MAX_VERSETS]
    return versets, erreurs


# ------------------------------------------------------------------------------------------------ IA facultative
_REFERENCE = re.compile(r"\b(?:[1-3]\s?)?[A-ZÉÈÊÂÎÔÛ][a-zéèêëàâîïôûç]+\.?\s+\d{1,3}\s*[:.,]\s*\d{1,3}")
_CITATION = re.compile(r"[«“\"]")


def proposer_exhortation(campagne, user):
    """Exhortation courte proposée par l'IA (à relire et valider) ; lève ia.client.IAIndisponible."""
    from ia.client import appeler, texte
    ev = campagne.evenement
    v = valeurs(campagne)
    contexte = "\n".join(f"- {p['reference']} : {p['texte']}" for p in (campagne.versets or []))
    reponse = appeler(
        "copilote", user,
        system=("Tu aides l'équipe pastorale d'une église évangélique francophone (Côte d'Ivoire) à rédiger une "
                "invitation. Écris une exhortation chaleureuse et sobre de 2 à 3 phrases (350 caractères au "
                "maximum), en français, au vouvoiement, qui encourage à participer. N'écris aucune référence "
                "biblique, ne cite aucun verset et n'utilise pas de guillemets : les passages retenus sont affichés "
                "à part. Pas de promesse matérielle, pas de date ni d'heure."),
        messages=[{"role": "user", "content": f"Événement : {ev.titre}\nCatégorie : {ev.type.name if ev.type_id else '—'}"
                                              f"\nOrganisateur : {v['organisateur']}\nPassages retenus :\n"
                                              f"{contexte or '(aucun)'}"}],
        effort_defaut="low", max_tokens=600)
    proposition = re.sub(r"\s+", " ", texte(reponse) or "").strip()[:400]
    if not proposition or _REFERENCE.search(proposition) or _CITATION.search(proposition):
        return None  # référence ou citation glissée par le modèle : proposition écartée
    return proposition

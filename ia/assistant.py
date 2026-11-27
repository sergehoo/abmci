"""Assistant spirituel (INN-05) : réponses fondées sur la Bible en base (Louis Segond) et les enseignements
publiés de la médiathèque, citations exactes, historique privé, orientation vers un pasteur.

Garde-fous : contenu identifié comme généré par l'IA ; ne se présente jamais comme une révélation ni comme un
substitut au pasteur ; versets cités uniquement à partir des textes renvoyés par les outils ; en cas de
détresse, numéros d'urgence et invitation à un rendez-vous pastoral. Le nom du membre n'est pas transmis."""
import re

from django.db.models import Q

from fidele.models import BibleVerse
from mediatheque.api import publies
from quiz.livres import LIVRES

from . import citations as verification
from . import client as ia

MAX_TOURS_OUTILS = 4
HISTORIQUE = 10  # messages précédents renvoyés au modèle

SYSTEME = """Tu es l'assistant spirituel de l'application Alliance Connect de l'ABMCI, une Église évangélique \
de Côte d'Ivoire. Tu aides les membres et les visiteurs à comprendre la Bible, à prier et à grandir dans la foi.

Règles impératives :
- Appuie-toi sur la Bible. Pour citer un verset, utilise d'abord l'outil rechercher_bible ou lire_passage et \
reprends mot pour mot le texte renvoyé (version Louis Segond 1910) avec sa référence (ex. « Jean 3:16 »). \
N'invente jamais le texte d'un verset ; si les outils ne renvoient rien, donne seulement la référence que tu \
connais avec certitude, ou dis que tu ne sais pas.
- Quand un enseignement publié par l'Église traite du sujet (outil rechercher_enseignements), mentionne-le.
- Tu n'es ni un pasteur ni une source de révélation : ne prétends jamais parler au nom de Dieu, ne fais pas de \
prophétie, ne tranche pas les questions personnelles importantes (mariage, vocation, conflits, santé, argent) : \
donne des repères bibliques et invite à en parler avec un pasteur (outil orienter_vers_pasteur).
- Sur les sujets où les chrétiens divergent, présente les principaux arguments bibliques avec respect et \
renvoie vers le pasteur de l'assemblée.
- Si la personne évoque une détresse grave (idées suicidaires, violences, danger immédiat), réponds avec \
douceur, donne les numéros d'urgence ({urgences}), encourage à contacter immédiatement un proche de confiance \
et utilise l'outil orienter_vers_pasteur.
- Aucun conseil médical, juridique ou financier au-delà d'une orientation générale.
- Réponds dans la langue de la personne (français par défaut), avec chaleur et simplicité, en 250 mots au plus \
sauf demande d'approfondissement. Pas de mise en forme lourde : quelques paragraphes courts, une liste si utile."""

ALERTES = re.compile(r"suicid|me tuer|en finir avec (la|ma) vie|mettre fin à (mes|ma) (jours|vie)|me faire du mal|"
                     r"automutil|on me (bat|frappe)|violence conjugale|abus sexuel|viol[ée]?\b", re.IGNORECASE)

OUTILS = [
    {"name": "rechercher_bible", "strict": True,
     "description": "Recherche des versets de la Bible (Louis Segond 1910) contenant des mots-clés. Renvoie au plus 12 "
                    "versets avec leur référence et leur texte exact.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["mots_cles", "livre"],
                      "properties": {"mots_cles": {"type": "string", "description": "2 à 5 mots-clés en français"},
                                     "livre": {"type": ["string", "null"], "description": "Livre à privilégier, ou null"}}}},
    {"name": "lire_passage", "strict": True,
     "description": "Renvoie le texte exact d'un passage biblique (Louis Segond 1910).",
     "input_schema": {"type": "object", "additionalProperties": False,
                      "required": ["livre", "chapitre", "verset_debut", "verset_fin"],
                      "properties": {"livre": {"type": "string", "enum": LIVRES}, "chapitre": {"type": "integer"},
                                     "verset_debut": {"type": "integer"}, "verset_fin": {"type": "integer"}}}},
    {"name": "rechercher_enseignements", "strict": True,
     "description": "Recherche des prédications et enseignements publiés par l'Église (médiathèque).",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["mots_cles"],
                      "properties": {"mots_cles": {"type": "string"}}}},
    {"name": "orienter_vers_pasteur", "strict": True,
     "description": "Signale que la personne gagnerait à rencontrer un pasteur ; l'application lui proposera de "
                    "prendre rendez-vous.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["motif"],
                      "properties": {"motif": {"type": "string", "description": "Raison en quelques mots"}}}},
]


def versets(qs, limite):
    choix = qs.filter(version__code="LSG")
    qs = choix if choix.exists() else qs
    return [{"reference": f"{v.book} {v.chapter}:{v.verse}", "texte": v.text}
            for v in qs.order_by("id")[:limite]]


class Session:
    """Exécution des outils pendant une réponse ; mémorise les passages consultés et l'orientation."""

    def __init__(self):
        self.passages, self.enseignements, self.orientation = [], [], False

    def executer(self, nom, entree):
        if nom == "rechercher_bible":
            mots = [m for m in re.findall(r"[\wÀ-ÿ']+", entree.get("mots_cles") or "") if len(m) >= 3][:5]
            if not mots:
                return "Précisez des mots-clés."
            qs = BibleVerse.objects.all()
            for m in mots:
                qs = qs.filter(text__icontains=m)
            if entree.get("livre"):
                qs = qs.filter(book__iexact=entree["livre"])
            trouves = versets(qs, 12)
            self.passages += trouves
            return "\n".join(f"{v['reference']} — {v['texte']}" for v in trouves) or \
                "Aucun verset trouvé dans la Bible de l'application pour ces mots."
        if nom == "lire_passage":
            debut, fin = int(entree["verset_debut"]), int(entree["verset_fin"])
            fin = min(max(fin, debut), debut + 30)
            trouves = versets(BibleVerse.objects.filter(book__iexact=entree["livre"], chapter=int(entree["chapitre"]),
                                                        verse__gte=debut, verse__lte=fin), 31)
            self.passages += trouves
            return "\n".join(f"{v['reference']} — {v['texte']}" for v in trouves) or \
                "Passage indisponible dans la Bible de l'application."
        if nom == "rechercher_enseignements":
            mots = [m for m in re.findall(r"[\wÀ-ÿ']+", entree.get("mots_cles") or "") if len(m) >= 3][:4]
            filtre = Q()
            for m in mots:
                filtre |= Q(titre__icontains=m) | Q(description__icontains=m) | Q(references__icontains=m)
            trouves = [{"titre": m.titre, "orateur": m.orateur, "lien": f"/portail/mediatheque/{m.slug}", "slug": m.slug}
                       for m in publies().filter(filtre).order_by("-date")[:5]] if mots else []
            self.enseignements += trouves
            return "\n".join(f"« {t['titre']} »{' — ' + t['orateur'] if t['orateur'] else ''}" for t in trouves) or \
                "Aucun enseignement publié sur ce sujet."
        if nom == "orienter_vers_pasteur":
            self.orientation = True
            return "L'application proposera à la personne de prendre rendez-vous avec un pasteur."
        return f"Outil inconnu : {nom}"


def citations(reponse, session):
    """Passages réellement cités dans la réponse (sinon les premiers consultés), dédoublonnés."""
    vus, cites = set(), []
    for p in session.passages:
        if p["reference"] in vus:
            continue
        vus.add(p["reference"])
        if p["reference"] in reponse:
            cites.append({"type": "verset", **p})
    if not cites:
        cites = [{"type": "verset", **p} for p in session.passages if p["reference"] not in {c.get("reference") for c in cites}][:3]
    return cites[:8] + [{"type": "enseignement", **e} for e in session.enseignements[:3]]


def repondre(user, historique, question):
    """historique : [(role, texte)] ; renvoie (texte, citations, orientation, urgence)."""
    urgence = bool(ALERTES.search(question))
    messages = [{"role": r, "content": t} for r, t in historique[-HISTORIQUE:]]
    messages.append({"role": "user", "content": question})
    numeros = ia.urgences()
    systeme = [{"type": "text", "text": SYSTEME.format(urgences=numeros)}]
    session = Session()
    reponse = None
    for _ in range(MAX_TOURS_OUTILS + 1):
        reponse = ia.appeler("assistant", user, system=systeme, messages=messages, tools=OUTILS, effort_defaut="medium",
                             max_tokens=8000)
        if reponse.stop_reason != "tool_use":
            break
        messages.append({"role": "assistant", "content": reponse.content})
        resultats = [{"type": "tool_result", "tool_use_id": b.id, "content": session.executer(b.name, b.input)}
                     for b in reponse.content if getattr(b, "type", "") == "tool_use"]
        messages.append({"role": "user", "content": resultats})
    if reponse.stop_reason == "refusal":
        texte = ("Je ne peux pas répondre à cette demande. Si vous traversez une difficulté, un pasteur de votre "
                 "assemblée peut vous écouter.")
        session.orientation = True
    else:
        texte = ia.texte(reponse) or "Je n'ai pas pu formuler de réponse. Pouvez-vous reformuler votre question ?"
        texte += verification.avertissement(verification.verifier(texte)[1])
    if urgence:
        session.orientation = True
        if numeros not in texte:
            texte += f"\n\nEn cas de danger immédiat : {numeros}."
    return texte, citations(texte, session), session.orientation, urgence

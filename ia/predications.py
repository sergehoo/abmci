"""Prédications intelligentes (INN-06) et traduction (INN-08) : appels en sorties structurées (schéma JSON).

L'IA travaille à partir de la transcription importée par l'équipe ou produite automatiquement depuis l'audio
(ia/transcription.py) puis relue ; les versets cités sont complétés avec le texte de la Bible en base. Tout passe en relecture
humaine avant publication."""
import json

from django.utils import timezone

from fidele.models import BibleVerse
from quiz.livres import LIVRES

from . import client as ia
from .models import AnalysePredication, Traduction
from .sous_titres import mm_ss

LOT_SOUS_TITRES = 200  # segments traduits par appel (alignement vérifié)
NOMS_LANGUES = {"en": "anglais", "dyu": "dioula (jula de Côte d'Ivoire)", "bci": "baoulé"}


def _objet(proprietes):
    return {"type": "object", "additionalProperties": False, "required": list(proprietes), "properties": proprietes}


FICHE = _objet({"titre": {"type": "string"}, "verset_cle": {"type": "string"},
                "questions": {"type": "array", "items": {"type": "string"}},
                "application": {"type": "string"}, "priere": {"type": "string"}})

SCHEMA_ANALYSE = _objet({
    "resume": {"type": "string"},
    "chapitres": {"type": "array", "items": _objet({"debut_secondes": {"type": ["integer", "null"]},
                                                     "titre": {"type": "string"}, "resume": {"type": "string"}})},
    "versets": {"type": "array", "items": _objet({"livre": {"type": "string", "enum": LIVRES}, "chapitre": {"type": "integer"},
                                                   "verset_debut": {"type": ["integer", "null"]},
                                                   "verset_fin": {"type": ["integer", "null"]}})},
    "fiche": FICHE,
    "mots_cles": {"type": "array", "items": {"type": "string"}},
})

SYSTEME_ANALYSE = """Tu aides l'équipe communication de l'ABMCI (Église évangélique de Côte d'Ivoire) à valoriser une \
prédication à partir de sa transcription. Reste fidèle au message du prédicateur : n'ajoute aucune doctrine, \
aucune citation ni aucun fait absent de la transcription. Tout sera relu par l'équipe avant publication.
Produis en français :
- resume : 120 à 200 mots, à la troisième personne (« Le pasteur … »).
- chapitres : 4 à 10 parties dans l'ordre ; debut_secondes = début de la partie d'après les horodatages \
[mm:ss] de la transcription (null si la transcription n'est pas horodatée).
- versets : passages bibliques explicitement cités ou lus (livre selon la liste fournie, chapitre, versets) ; \
aucun verset déduit.
- fiche : fiche de méditation personnelle (titre, verset_cle sous forme de référence, 3 à 5 questions, une \
application concrète, une courte prière).
- mots_cles : 3 à 8 thèmes."""

SYSTEME_TRADUCTION = """Tu traduis des contenus d'Église (prédications de l'ABMCI, Côte d'Ivoire) du français vers le {langue}. \
Traduis fidèlement, sans ajouter ni retrancher, dans une langue simple et respectueuse ; garde les références \
bibliques (livre chapitre:verset) dans un format lisible dans la langue cible. Une relecture humaine suivra."""


def transcription_horodatee(a):
    if a.segments:
        return "\n".join(f"[{mm_ss(s['debut'])}] {s['texte']}" for s in a.segments)
    return a.transcription


def completer_versets(versets):
    resultat = []
    for v in versets[:30]:
        debut, fin = v.get("verset_debut"), v.get("verset_fin") or v.get("verset_debut")
        ref = f"{v['livre']} {v['chapitre']}" + (f":{debut}" + (f"-{fin}" if fin and fin != debut else "") if debut else "")
        texte = ""
        if debut:
            qs = BibleVerse.objects.filter(book__iexact=v["livre"], chapter=v["chapitre"], verse__gte=debut, verse__lte=min(fin, debut + 10))
            lsg = qs.filter(version__code="LSG")
            texte = " ".join(x.text for x in (lsg if lsg.exists() else qs).order_by("verse"))
        resultat.append({**v, "reference": ref, "texte": texte})
    return resultat


def analyser(analyse_id, user=None):
    a = AnalysePredication.objects.select_related("media").get(pk=analyse_id)
    m = a.media
    entete = f"Titre : {m.titre}\nPrédicateur : {m.orateur or 'non précisé'}\nRéférences annoncées : {m.references or '—'}"
    try:
        r = ia.appeler("predication", user, system=[{"type": "text", "text": SYSTEME_ANALYSE}], effort_defaut="high",
                       max_tokens=16000, flux=True, format_json=SCHEMA_ANALYSE,
                       messages=[{"role": "user", "content": f"{entete}\n\nTranscription :\n{transcription_horodatee(a)}"}])
        if r.stop_reason == "refusal":
            raise ia.IAIndisponible("Le modèle a refusé d'analyser cette transcription.")
        if r.stop_reason == "max_tokens":
            raise ia.IAIndisponible("Réponse incomplète : transcription trop longue.")
        d = json.loads(ia.texte(r))
    except (ia.IAIndisponible, json.JSONDecodeError, KeyError) as e:
        AnalysePredication.objects.filter(pk=a.pk).update(statut=AnalysePredication.Statut.ERREUR,
                                                          erreur=str(getattr(e, "message", e))[:300])
        return False
    duree = a.segments[-1]["fin"] if a.segments else None
    chapitres = [{**c, "debut_secondes": c["debut_secondes"] if a.segments and c["debut_secondes"] is not None
                  and 0 <= c["debut_secondes"] <= (duree or 0) else None} for c in d["chapitres"][:12]]
    AnalysePredication.objects.filter(pk=a.pk).update(
        resume=d["resume"], chapitres=chapitres, versets=completer_versets(d["versets"]), fiche=d["fiche"],
        mots_cles=d["mots_cles"][:8], statut=AnalysePredication.Statut.A_VALIDER, erreur="", genere_le=timezone.now())
    return True


def refus(r):
    if r.stop_reason == "refusal":
        raise ia.IAIndisponible("Le modèle a refusé de traduire ce contenu.")
    if r.stop_reason == "max_tokens":
        raise ia.IAIndisponible("Réponse incomplète : contenu trop long.")


def traduire(traduction_id, user=None):
    t = Traduction.objects.select_related("analyse").get(pk=traduction_id)
    a = t.analyse
    systeme = [{"type": "text", "text": SYSTEME_TRADUCTION.format(langue=NOMS_LANGUES[t.langue])}]
    try:
        schema = _objet({"resume": {"type": "string"}, "fiche": FICHE})
        r = ia.appeler("traduction", user, system=systeme, effort_defaut="medium", max_tokens=8000, format_json=schema,
                       messages=[{"role": "user", "content": json.dumps({"resume": a.resume, "fiche": a.fiche}, ensure_ascii=False)}])
        refus(r)
        textes = json.loads(ia.texte(r))
        traduits = []
        for i in range(0, len(a.segments), LOT_SOUS_TITRES):
            lot = a.segments[i:i + LOT_SOUS_TITRES]
            schema = _objet({"lignes": {"type": "array", "items": {"type": "string"}}})
            r = ia.appeler("traduction", user, system=systeme, effort_defaut="medium", max_tokens=32000, flux=True, format_json=schema,
                           messages=[{"role": "user", "content": "Traduis chaque ligne de sous-titre (même nombre de lignes, "
                                      "même ordre, une traduction par ligne) :\n" + json.dumps([s["texte"] for s in lot], ensure_ascii=False)}])
            refus(r)
            lignes = json.loads(ia.texte(r))["lignes"]
            if len(lignes) != len(lot):
                raise ia.IAIndisponible("Alignement des sous-titres incorrect : relancez la traduction.")
            traduits += [{**s, "texte": l} for s, l in zip(lot, lignes)]
    except (ia.IAIndisponible, json.JSONDecodeError, KeyError) as e:
        Traduction.objects.filter(pk=t.pk).update(statut=Traduction.Statut.ERREUR, erreur=str(getattr(e, "message", e))[:300])
        return False
    Traduction.objects.filter(pk=t.pk).update(resume=textes["resume"], fiche=textes["fiche"], sous_titres=traduits,
                                              statut=Traduction.Statut.A_VALIDER, erreur="")
    return True

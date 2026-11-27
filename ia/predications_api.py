"""Prédications intelligentes — lecture publique (mêmes règles d'ouverture que la médiathèque) : synthèse
publiée, traductions publiées, sous-titres, recherche dans les transcriptions."""
from django.contrib.postgres.search import SearchHeadline, SearchQuery, SearchRank, SearchVector
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework.response import Response

from mediatheque.api import MediathequeView, presenter

from .models import LANGUES, AnalysePredication, Traduction
from .sous_titres import ecrire_srt, ecrire_vtt, mm_ss

MENTION = "Synthèse préparée avec l'aide de l'intelligence artificielle à partir de la transcription, puis relue par l'équipe."


def analyse_publiee(slug):
    return get_object_or_404(AnalysePredication.objects.select_related("media").filter(
        statut=AnalysePredication.Statut.PUBLIEE, media__publie=True), media__slug=slug)


def synthese(a):
    return {"resume": a.resume, "mots_cles": a.mots_cles, "fiche": a.fiche, "versets": a.versets, "mention": MENTION,
            "chapitres": [{**c, "horodatage": mm_ss(c["debut_secondes"]) if c.get("debut_secondes") is not None else None}
                          for c in a.chapitres],
            "sous_titres": bool(a.segments), "valide_le": a.valide_le,
            "traductions": [{"langue": t.langue, "label": t.get_langue_display(), "resume": t.resume, "fiche": t.fiche,
                             "sous_titres": bool(t.sous_titres)}
                            for t in a.traductions.filter(statut=Traduction.Statut.PUBLIEE).order_by("langue")]}


class SyntheseView(MediathequeView):
    def get(self, request, slug):
        return Response(synthese(analyse_publiee(slug)))


class SousTitresView(MediathequeView):
    def get(self, request, slug, langue, format_):
        a = analyse_publiee(slug)
        if langue == "fr":
            segments = a.segments
        elif langue in dict(LANGUES):
            t = a.traductions.filter(langue=langue, statut=Traduction.Statut.PUBLIEE).first()
            segments = t.sous_titres if t else []
        else:
            segments = []
        if not segments:
            raise Http404("Sous-titres indisponibles.")
        texte = ecrire_vtt(segments) if format_ == "vtt" else ecrire_srt(segments)
        resp = HttpResponse(texte, content_type="text/vtt; charset=utf-8" if format_ == "vtt" else "application/x-subrip; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{slug}-{langue}.{format_}"'
        return resp


class RechercheView(MediathequeView):
    """Recherche plein texte en français (racines des mots) dans les titres, descriptions, résumés, thèmes et
    transcriptions des prédications publiées."""

    def get(self, request):
        q = (request.query_params.get("q") or "").strip()[:100]
        if len(q) < 3:
            return Response([])
        requete = SearchQuery(q, config="french", search_type="websearch")
        vecteur = (SearchVector("media__titre", weight="A", config="french") + SearchVector("resume", weight="B", config="french")
                   + SearchVector("transcription", weight="C", config="french"))
        qs = (AnalysePredication.objects.filter(statut=AnalysePredication.Statut.PUBLIEE, media__publie=True)
              .select_related("media__serie").annotate(rang=SearchRank(vecteur, requete)).filter(rang__gt=0.01)
              .annotate(extrait=SearchHeadline("transcription", requete, config="french", max_words=30, min_words=12,
                                               start_sel="«", stop_sel="»"))
              .order_by("-rang")[:20])
        return Response([{**presenter(request, a.media), "extrait": a.extrait, "resume": a.resume[:240]} for a in qs])

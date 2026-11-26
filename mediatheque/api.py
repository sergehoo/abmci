"""API publique de la médiathèque (application et portail) + flux podcast.

Lecture seule et anonyme, conditionnée au flag « mediatheque » ; avant ouverture, les responsables
(`mediatheque.view`) la prévisualisent depuis leur session. Seuls les contenus publiés sont servis."""
import re
from datetime import datetime, time
from email.utils import format_datetime

from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.cache import add_never_cache_headers, patch_cache_control
from django.utils.html import escape
from rest_framework.authentication import SessionAuthentication
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from rbac.models import FeatureFlag
from rbac.services import resolve_grants

from .models import ID_YOUTUBE, Media, Serie

MOTIFS_YOUTUBE = (
    re.compile(r"(?:youtube\.com|youtube-nocookie\.com)/(?:watch\?(?:.*&)?v=|embed/|live/|shorts/|v/)([A-Za-z0-9_-]{11})"),
    re.compile(r"youtu\.be/([A-Za-z0-9_-]{11})"),
)


def id_youtube(valeur):
    """Accepte un identifiant ou une adresse YouTube ; renvoie l'identifiant validé ou ""."""
    valeur = (valeur or "").strip()
    if ID_YOUTUBE.match(valeur):
        return valeur
    for motif in MOTIFS_YOUTUBE:
        m = motif.search(valeur)
        if m:
            return m.group(1)
    return ""


def ouverte():
    return FeatureFlag.objects.filter(code="mediatheque", enabled=True).exists()


def publies():
    return Media.objects.filter(publie=True).select_related("serie", "eglise")


def miniature(m):
    if m.youtube_id:
        return f"https://i.ytimg.com/vi/{m.youtube_id}/hqdefault.jpg"
    return None


def presenter(request, m, detail=False):
    abs_ = request.build_absolute_uri
    data = {
        "slug": m.slug, "type": m.type, "type_label": m.get_type_display(), "titre": m.titre, "orateur": m.orateur,
        "date": m.date, "serie": {"slug": m.serie.slug, "titre": m.serie.titre} if m.serie_id else None,
        "references": m.references, "miniature": miniature(m) or (abs_(m.serie.image.url) if m.serie_id and m.serie.image else None),
        "youtube_id": m.youtube_id or None, "duree_secondes": m.duree_secondes,
        "eglise": {"id": m.eglise_id, "nom": m.eglise.name} if m.eglise_id else None,
    }
    if detail:
        data.update({"description": m.description, "telechargeable": m.telechargeable,
                     "fichier": abs_(m.fichier.url) if m.fichier else None})
    return data


class Pagination(PageNumberPagination):
    page_size = 12
    max_page_size = 48
    page_size_query_param = "taille"

    def get_paginated_response(self, data):
        return Response({"count": self.page.paginator.count, "page": self.page.number,
                         "pages": self.page.paginator.num_pages, "results": data})


class MediathequeView(APIView):
    # Session seulement (aperçu des responsables) : un jeton mobile expiré ne doit jamais bloquer la lecture
    authentication_classes = [SessionAuthentication]
    permission_classes = [AllowAny]
    throttle_scope = "portail-public"

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.apercu = False
        if not ouverte():
            u = request.user
            if not (u.is_authenticated and resolve_grants(u).has("mediatheque.view")):
                raise Http404("Médiathèque non ouverte.")
            self.apercu = True

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["X-Robots-Tag"] = "noindex"
        if response.status_code == 200:
            if getattr(self, "apercu", False):
                add_never_cache_headers(response)
            else:
                patch_cache_control(response, public=True, max_age=300)
        return response


class ListeView(MediathequeView):
    def get(self, request):
        p = request.query_params
        qs = publies()
        if p.get("type") in Media.Type.values:
            qs = qs.filter(type=p["type"])
        if p.get("serie"):
            qs = qs.filter(serie__slug=p["serie"])
        if p.get("q"):
            q = p["q"].strip()[:80]
            qs = qs.filter(Q(titre__icontains=q) | Q(orateur__icontains=q) | Q(references__icontains=q)
                           | Q(description__icontains=q))
        pagination = Pagination()
        page = pagination.paginate_queryset(qs.order_by("-date", "-created_at"), request, view=self)
        return pagination.get_paginated_response([presenter(request, m) for m in page])


class DetailView(MediathequeView):
    def get(self, request, slug):
        m = get_object_or_404(publies(), slug=slug)
        voisins = publies().filter(serie_id=m.serie_id).exclude(pk=m.pk)[:6] if m.serie_id else []
        return Response({**presenter(request, m, detail=True),
                         "dans_la_serie": [presenter(request, x) for x in voisins]})


class SeriesView(MediathequeView):
    def get(self, request):
        series = (Serie.objects.annotate(nb=Count("medias", filter=Q(medias__publie=True))).filter(nb__gt=0)
                  .order_by("titre"))
        return Response([{"slug": s.slug, "titre": s.titre, "description": s.description, "contenus": s.nb,
                          "image": request.build_absolute_uri(s.image.url) if s.image else None} for s in series])


def taille(m):
    try:
        return m.fichier.size
    except (OSError, ValueError):
        return 0


def podcast_xml(request):
    """Flux RSS 2.0 (compatible applications de podcast) des contenus audio publiés."""
    if not ouverte():
        raise Http404()
    base = request.build_absolute_uri("/portail/mediatheque")
    items = []
    for m in publies().filter(type=Media.Type.AUDIO).exclude(fichier="").order_by("-date", "-created_at")[:100]:
        url = request.build_absolute_uri(m.fichier.url)
        ext = m.fichier.name.rsplit(".", 1)[-1].lower()
        mime = {"mp3": "audio/mpeg", "m4a": "audio/mp4", "aac": "audio/aac", "ogg": "audio/ogg"}.get(ext, "audio/mpeg")
        date = timezone.make_aware(datetime.combine(m.date, time(9, 0))) if m.date else m.created_at
        items.append(
            f"<item><title>{escape(m.titre)}</title><link>{escape(f'{base}/{m.slug}')}</link>"
            f"<guid isPermaLink=\"false\">{escape(m.slug)}</guid><pubDate>{format_datetime(date)}</pubDate>"
            f"<description>{escape((m.description or m.references)[:2000])}</description>"
            f"<enclosure url=\"{escape(url)}\" length=\"{taille(m)}\" type=\"{mime}\"/>"
            + (f"<itunes:author>{escape(m.orateur)}</itunes:author>" if m.orateur else "")
            + "</item>")
    corps = ('<?xml version="1.0" encoding="UTF-8"?>'
             '<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>'
             f"<title>ABMCI — Prédications et enseignements</title><link>{escape(base)}</link>"
             "<language>fr</language><description>Prédications et enseignements audio de l'ABMCI.</description>"
             "<itunes:author>ABMCI</itunes:author>" + "".join(items) + "</channel></rss>")
    resp = HttpResponse(corps, content_type="application/rss+xml; charset=utf-8")
    patch_cache_control(resp, public=True, max_age=900)
    return resp

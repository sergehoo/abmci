"""Médiathèque : contenus (vidéos YouTube, audio, documents), séries et import depuis la chaîne officielle.

Portée : un contenu rattaché à une assemblée se gère avec `mediatheque.*` sur cette assemblée ; un contenu
national (sans assemblée), une série ou un import, avec la portée nationale."""
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from fidele.models import Eglise
from mediatheque.api import id_youtube
from mediatheque.models import Media, Serie
from portail.medias import videos_chaine
from portail.models import ParametresPortail

from .listes import ConsolePagination, ordonner, tracer
from .views import ConsoleAPIView


class Base(ConsoleAPIView):
    required_permission = "mediatheque.view"

    def exiger(self, action, eglise_id):
        g = self.request.grants
        ok = g.has(f"mediatheque.{action}", eglise_id) if eglise_id else g.is_national(f"mediatheque.{action}")
        if not ok:
            raise PermissionDenied("Action non autorisée pour ce contenu (portée nationale requise pour un contenu commun).")

    def visibles(self):
        scope = self.request.grants.eglises_for("mediatheque.view")
        qs = Media.objects.select_related("serie", "eglise")
        return qs if scope is None else qs.filter(Q(eglise__isnull=True) | Q(eglise_id__in=scope))


def _media(request, m, detail=False):
    g = request.grants
    portee = m.eglise_id
    ok = (lambda a: g.has(f"mediatheque.{a}", portee)) if portee else (lambda a: g.is_national(f"mediatheque.{a}"))
    data = {
        "id": m.pk, "slug": m.slug, "type": m.type, "type_label": m.get_type_display(), "titre": m.titre,
        "orateur": m.orateur, "date": m.date, "serie": {"id": m.serie_id, "titre": m.serie.titre} if m.serie_id else None,
        "eglise": {"id": m.eglise_id, "name": m.eglise.name} if m.eglise_id else None,
        "publie": m.publie, "youtube_id": m.youtube_id, "references": m.references,
        "fichier": request.build_absolute_uri(m.fichier.url) if m.fichier else None,
        "telechargeable": m.telechargeable, "updated_at": m.updated_at,
        "droits": {"update": ok("update"), "delete": ok("delete")},
    }
    if detail:
        data.update({"description": m.description, "duree_secondes": m.duree_secondes})
    return data


class MediaSerializer(serializers.ModelSerializer):
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), allow_null=True, required=False)
    serie = serializers.PrimaryKeyRelatedField(queryset=Serie.objects.all(), allow_null=True, required=False)
    youtube_id = serializers.CharField(required=False, allow_blank=True, max_length=300)

    class Meta:
        model = Media
        fields = ["type", "titre", "orateur", "date", "serie", "description", "references", "youtube_id", "fichier",
                  "duree_secondes", "telechargeable", "eglise", "publie"]

    def validate_youtube_id(self, v):
        if not v:
            return ""
        vid = id_youtube(v)
        if not vid:
            raise serializers.ValidationError("Adresse ou identifiant YouTube non reconnu.")
        return vid

    def validate(self, data):
        instance = Media(**{**({f.name: getattr(self.instance, f.name) for f in Media._meta.concrete_fields}
                               if self.instance else {}), **data})
        from django.core.exceptions import ValidationError as DjangoValidationError
        try:
            instance.clean()
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.message_dict)
        return data


class MediasView(Base):
    def get(self, request):
        p = request.query_params
        qs = self.visibles()
        if p.get("type") in Media.Type.values:
            qs = qs.filter(type=p["type"])
        if p.get("statut") == "publie":
            qs = qs.filter(publie=True)
        elif p.get("statut") == "brouillon":
            qs = qs.filter(publie=False)
        if p.get("q"):
            qs = qs.filter(Q(titre__icontains=p["q"]) | Q(orateur__icontains=p["q"]))
        qs = ordonner(qs, request, {"date": ("date", "created_at"), "titre": ("titre",)}, "-date")
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        resp = pagination.get_paginated_response([_media(request, m) for m in page])
        resp.data["series"] = [{"id": s.pk, "titre": s.titre} for s in Serie.objects.all()]
        resp.data["droits"] = {"national": request.grants.is_national("mediatheque.create"),
                               "create": request.grants.has("mediatheque.create")}
        return resp

    def post(self, request):
        ser = MediaSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        eglise = ser.validated_data.get("eglise")
        self.exiger("create", eglise.pk if eglise else None)
        m = ser.save(created_by=request.user, publie_le=timezone.now() if ser.validated_data.get("publie") else None)
        tracer(request, "creation_media", m)
        return Response(_media(request, m, detail=True), status=status.HTTP_201_CREATED)


class MediaView(Base):
    def objet(self, pk):
        return get_object_or_404(self.visibles(), pk=pk)

    def get(self, request, pk):
        return Response(_media(request, self.objet(pk), detail=True))

    def patch(self, request, pk):
        m = self.objet(pk)
        self.exiger("update", m.eglise_id)
        if "eglise" in request.data:
            cible = request.data.get("eglise") or None
            self.exiger("update", int(cible) if cible else None)
        etait_publie = m.publie
        ser = MediaSerializer(m, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        m = ser.save()
        if m.publie and not etait_publie:
            Media.objects.filter(pk=m.pk).update(publie_le=timezone.now())
        tracer(request, "modification_media", m, champs=sorted(ser.validated_data))
        return Response(_media(request, self.objet(pk), detail=True))

    def delete(self, request, pk):
        m = self.objet(pk)
        self.exiger("delete", m.eglise_id)
        tracer(request, "suppression_media", m)
        if m.fichier:
            m.fichier.delete(save=False)
        m.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class SeriesView(Base):
    def get(self, request):
        return Response([{"id": s.pk, "titre": s.titre, "slug": s.slug, "description": s.description,
                          "contenus": s.nb} for s in Serie.objects.annotate(nb=Count("medias"))])

    def post(self, request):
        self.exiger("create", None)
        titre = (request.data.get("titre") or "").strip()[:160]
        if not titre:
            return Response({"titre": ["Donnez un titre à la série."]}, status=400)
        s = Serie.objects.create(titre=titre, description=(request.data.get("description") or "")[:2000])
        tracer(request, "creation_serie", s)
        return Response({"id": s.pk, "titre": s.titre, "slug": s.slug, "description": s.description, "contenus": 0},
                        status=status.HTTP_201_CREATED)


class ImportYoutubeView(Base):
    """Crée en brouillon les vidéos récentes de la chaîne officielle absentes de la médiathèque."""

    def post(self, request):
        self.exiger("create", None)
        chaine = ParametresPortail.courant().youtube_chaine
        if not chaine:
            return Response({"detail": "Renseignez d'abord la chaîne YouTube (Communication → Paramètres du portail)."},
                            status=400)
        videos = videos_chaine(chaine)
        if videos is None:
            return Response({"detail": "La chaîne YouTube ne répond pas. Réessayez dans quelques minutes."}, status=502)
        connues = set(Media.objects.filter(youtube_id__in=[v["id"] for v in videos]).values_list("youtube_id", flat=True))
        crees = []
        for v in videos:
            if v["id"] in connues:
                continue
            publie = parse_datetime(v["publie"] or "")
            crees.append(Media.objects.create(type=Media.Type.VIDEO, titre=v["titre"] or "Vidéo", youtube_id=v["id"],
                                              description=v["description"], date=publie.date() if publie else None,
                                              created_by=request.user))
        tracer(request, "import_youtube_mediatheque", None, crees=len(crees))
        return Response({"crees": len(crees), "deja": len(connues)}, status=status.HTTP_201_CREATED)

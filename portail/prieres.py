"""Mur de prières dans l'espace membre web (flag « prieres », comme l'application).

Mêmes règles que l'API mobile : toutes les demandes non masquées (une demande masquée par la modération reste
visible de son seul auteur), anonymat respecté, « Je prie pour toi » (j'aime) et commentaires. Les notifications
partent des signaux existants (création de demande, commentaire). Aucune adresse e-mail n'est exposée."""
from django.db.models import Count, Exists, OuterRef, Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from fidele.models import PrayerCategory, PrayerComment, PrayerLike, PrayerRequest
from rbac.services import flags_for

from .membre import EspaceView


def _nom(u):
    return (u.get_full_name() or u.username).strip() if u else ""


class PrieresView(EspaceView):
    throttle_scope = "communaute-ecriture"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not flags_for(request.user).get("prieres"):
            raise NotFound("Le mur de prières n'est pas ouvert.")

    def visibles(self, request):
        moi = request.user
        return (PrayerRequest.objects.filter(Q(masque=False) | Q(user=moi)).filter(Q(prive=False) | Q(user=moi))
                .select_related("user", "category")
                .annotate(nb_amen=Count("likes", distinct=True),
                          nb_commentaires=Count("comments", filter=Q(comments__masque=False) | Q(comments__user=moi),
                                                distinct=True),
                          a_prie=Exists(PrayerLike.objects.filter(prayer=OuterRef("pk"), user=moi))))


def presenter(request, p):
    moi = p.user_id == request.user.pk
    return {
        "id": p.pk, "titre": p.title, "contenu": p.content, "type": p.prayer_type,
        "type_label": p.get_prayer_type_display(),
        "categorie": {"id": p.category_id, "nom": p.category.name} if p.category_id else None,
        "anonyme": p.is_anonymous,
        "prive": p.prive,
        "auteur": "Anonyme" if p.is_anonymous and not moi else _nom(p.user),
        "audio": request.build_absolute_uri(p.audio_note.url) if p.audio_note else None,
        "amen": getattr(p, "nb_amen", 0), "a_prie": bool(getattr(p, "a_prie", False)),
        "commentaires": getattr(p, "nb_commentaires", 0), "created_at": p.created_at,
        "est_auteur": moi, "masque": p.masque if moi else False,
        "exaucee": p.exaucee, "exaucee_le": p.exaucee_le, "temoignage": p.temoignage if p.exaucee else "",
    }


class Pagination(PageNumberPagination):
    page_size = 15
    max_page_size = 50
    page_size_query_param = "taille"


class DemandeSerializer(serializers.Serializer):
    titre = serializers.CharField(max_length=200)
    contenu = serializers.CharField(max_length=5000)
    type = serializers.ChoiceField(choices=[c for c, _ in PrayerRequest.TYPE_CHOICES], default=PrayerRequest.PRAYER)
    categorie = serializers.PrimaryKeyRelatedField(queryset=PrayerCategory.objects.all(), required=False,
                                                   allow_null=True, default=None)
    anonyme = serializers.BooleanField(default=False)
    prive = serializers.BooleanField(default=False)


class ListePrieresView(PrieresView):
    def get(self, request):
        qs = self.visibles(request)
        p = request.query_params
        if p.get("type") in {"PR", "EX", "IN"}:
            qs = qs.filter(prayer_type=p["type"])
        if p.get("miennes") == "1":
            qs = qs.filter(user=request.user)
        if p.get("temoignages") == "1":
            qs = qs.filter(exaucee=True)
        if p.get("q"):
            q = p["q"].strip()[:80]
            qs = qs.filter(Q(title__icontains=q) | Q(content__icontains=q))
        pagination = Pagination()
        page = pagination.paginate_queryset(qs.order_by("-created_at"), request, view=self)
        resp = pagination.get_paginated_response([presenter(request, x) for x in page])
        if p.get("page") in (None, "", "1"):
            resp.data["categories"] = [{"id": c.pk, "nom": c.name} for c in PrayerCategory.objects.all()]
        return resp

    def post(self, request):
        ser = DemandeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        demande = PrayerRequest.objects.create(user=request.user, title=v["titre"].strip(), content=v["contenu"].strip(),
                                               prayer_type=v["type"], category=v["categorie"], is_anonymous=v["anonyme"],
                                               prive=v.get("prive", False))
        return Response(presenter(request, self.visibles(request).get(pk=demande.pk)), status=status.HTTP_201_CREATED)


class PriereView(PrieresView):
    def delete(self, request, pk):
        demande = get_object_or_404(self.visibles(request), pk=pk)
        if demande.user_id != request.user.pk:
            raise PermissionDenied("Seul l'auteur peut retirer sa demande.")
        demande.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AmenView(PrieresView):
    """« Je prie pour toi » : bascule (même modèle que le « J'aime » de l'application)."""

    def post(self, request, pk):
        demande = get_object_or_404(self.visibles(request), pk=pk)
        like, cree = PrayerLike.objects.get_or_create(prayer=demande, user=request.user)
        if not cree:
            like.delete()
        return Response({"a_prie": cree, "amen": PrayerLike.objects.filter(prayer=demande).count()})


class CommentairesPriereView(PrieresView):
    def get(self, request, pk):
        demande = get_object_or_404(self.visibles(request), pk=pk)
        qs = (PrayerComment.objects.filter(prayer=demande).filter(Q(masque=False) | Q(user=request.user))
              .select_related("user").order_by("created_at"))
        return Response([{"id": c.pk, "auteur": _nom(c.user), "texte": c.content, "created_at": c.created_at,
                          "est_auteur": c.user_id == request.user.pk} for c in qs])

    def post(self, request, pk):
        demande = get_object_or_404(self.visibles(request), pk=pk)
        texte = (request.data.get("texte") or "").strip()
        if not texte or len(texte) > 2000:
            return Response({"texte": ["Message vide ou trop long (2 000 caractères au plus)."]}, status=400)
        c = PrayerComment.objects.create(prayer=demande, user=request.user, content=texte)
        return Response({"id": c.pk, "auteur": _nom(request.user), "texte": c.content, "created_at": c.created_at,
                         "est_auteur": True}, status=status.HTTP_201_CREATED)


class ExauceeView(PrieresView):
    """Témoignage d'exaucement par l'auteur ; ceux qui ont prié en sont informés."""

    def post(self, request, pk):
        from fidele.temoignages import TEMOIGNAGE_MAX, marquer_exaucee
        demande = get_object_or_404(self.visibles(request), pk=pk)
        if demande.user_id != request.user.pk:
            raise PermissionDenied("Seul l'auteur peut témoigner de l'exaucement.")
        temoignage = str(request.data.get("temoignage") or "")
        if len(temoignage) > TEMOIGNAGE_MAX:
            return Response({"temoignage": [f"{TEMOIGNAGE_MAX} caractères au plus."]}, status=400)
        marquer_exaucee(demande, temoignage)
        return Response(presenter(request, self.visibles(request).get(pk=pk)))

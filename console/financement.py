"""Finances → campagnes de financement participatif (`finances.*`) : création, publication, clôture,
justificatifs, rapport de collecte (liste nominative réservée à `finances.export`)."""
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from fidele.models import Donation, Eglise
from financement.api import avec_collecte
from financement.models import Campagne, Justificatif

from .listes import ConsolePagination, export_csv, tracer
from .views import ConsoleAPIView


def _peut(g, action, eglise_id):
    return g.has(f"finances.{action}", eglise_id) if eglise_id else g.is_national(f"finances.{action}")


class Base(ConsoleAPIView):
    required_permission = "finances.view"

    def campagnes(self):
        scope = self.request.grants.eglises_for("finances.view")
        qs = avec_collecte(Campagne.objects.select_related("eglise"))
        return qs if scope is None else qs.filter(Q(eglise__isnull=True) | Q(eglise_id__in=scope))

    def exiger(self, action, eglise_id):
        if not _peut(self.request.grants, action, eglise_id):
            raise PermissionDenied("Action réservée aux finances de cette assemblée (nationale pour une campagne commune).")


def _campagne(request, c, detail=False):
    g = request.grants
    data = {"id": c.pk, "slug": c.slug, "titre": c.titre, "resume": c.resume, "objectif": c.objectif, "devise": c.devise,
            "debut": c.debut, "fin": c.fin, "publiee": c.publiee, "cloturee": c.cloturee,
            "eglise": {"id": c.eglise_id, "name": c.eglise.name} if c.eglise_id else None,
            "collecte": c.collecte or 0, "dons": c.nb_dons or 0,
            "image": request.build_absolute_uri(c.image.url) if c.image else None,
            "droits": {a: _peut(g, a, c.eglise_id) for a in ("update", "delete", "export")}}
    if detail:
        data["description"] = c.description
        data["justificatifs"] = [{"id": j.pk, "titre": j.titre, "texte": j.texte, "montant_utilise": j.montant_utilise,
                                  "fichier": request.build_absolute_uri(j.fichier.url) if j.fichier else None,
                                  "date": j.created_at} for j in c.justificatifs.all()]
        par_mois = (Donation.objects.filter(campagne=c, status="success").annotate(mois=TruncMonth("paid_at"))
                    .values("mois").annotate(total=Sum("amount"), n=Count("id")).order_by("mois"))
        data["par_mois"] = [{"mois": r["mois"].strftime("%Y-%m") if r["mois"] else None, "total": r["total"], "dons": r["n"]}
                            for r in par_mois]
        data["en_attente"] = Donation.objects.filter(campagne=c, status="pending").count()
    return data


class CampagneSerializer(serializers.ModelSerializer):
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), allow_null=True, required=False)

    class Meta:
        model = Campagne
        fields = ["titre", "resume", "description", "objectif", "devise", "debut", "fin", "image", "eglise", "publiee",
                  "cloturee"]

    def validate(self, data):
        debut = data.get("debut", getattr(self.instance, "debut", None))
        fin = data.get("fin", getattr(self.instance, "fin", None))
        if debut and fin and fin < debut:
            raise serializers.ValidationError({"fin": "La fin doit suivre le début."})
        if data.get("objectif", getattr(self.instance, "objectif", 1)) < 1:
            raise serializers.ValidationError({"objectif": "Objectif positif attendu."})
        return data


class CampagnesView(Base):
    def get(self, request):
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(self.campagnes().order_by("cloturee", "-debut"), request, view=self)
        resp = pagination.get_paginated_response([_campagne(request, c) for c in page])
        resp.data["droits"] = {"create": request.grants.has("finances.create"),
                               "national": request.grants.is_national("finances.create")}
        return resp

    def post(self, request):
        ser = CampagneSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        eglise = ser.validated_data.get("eglise")
        self.exiger("create", eglise.pk if eglise else None)
        c = ser.save(created_by=request.user)
        tracer(request, "creation_campagne", c)
        return Response(_campagne(request, self.campagnes().get(pk=c.pk), detail=True), status=status.HTTP_201_CREATED)


class CampagneView(Base):
    def objet(self, pk):
        return get_object_or_404(self.campagnes().prefetch_related("justificatifs"), pk=pk)

    def get(self, request, pk):
        return Response(_campagne(request, self.objet(pk), detail=True))

    def patch(self, request, pk):
        c = self.objet(pk)
        self.exiger("update", c.eglise_id)
        if "eglise" in request.data:
            cible = request.data.get("eglise") or None
            self.exiger("update", int(cible) if cible else None)
        ser = CampagneSerializer(c, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        tracer(request, "modification_campagne", c, champs=sorted(ser.validated_data))
        return Response(_campagne(request, self.objet(pk), detail=True))

    def delete(self, request, pk):
        c = self.objet(pk)
        self.exiger("delete", c.eglise_id)
        if c.nb_dons:
            return Response({"detail": "Des dons ont été reçus : clôturez la campagne plutôt que de la supprimer."},
                            status=409)
        tracer(request, "suppression_campagne", c)
        c.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class JustificatifSerializer(serializers.ModelSerializer):
    class Meta:
        model = Justificatif
        fields = ["titre", "texte", "montant_utilise", "fichier"]

    def validate_fichier(self, f):
        if f and f.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("Fichier limité à 10 Mo.")
        return f


class JustificatifsView(Base):
    def post(self, request, pk):
        c = get_object_or_404(self.campagnes(), pk=pk)
        self.exiger("update", c.eglise_id)
        ser = JustificatifSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ser.save(campagne=c, created_by=request.user)
        tracer(request, "justificatif_campagne", c)
        return Response(_campagne(request, self.campagnes().prefetch_related("justificatifs").get(pk=pk), detail=True),
                        status=status.HTTP_201_CREATED)


class DonsCampagneView(Base):
    """Rapport : dons confirmés de la campagne (nom affiché seulement pour un don nominatif)."""

    def get(self, request, pk):
        c = get_object_or_404(self.campagnes(), pk=pk)
        if not _peut(request.grants, "export", c.eglise_id):
            raise PermissionDenied("Liste des dons réservée aux personnes habilitées à exporter.")
        qs = Donation.objects.filter(campagne=c, status="success").select_related("user").order_by("-paid_at")
        tracer(request, "rapport_dons_campagne", c)
        lignes = [(timezone.localtime(d.paid_at).strftime("%d/%m/%Y %H:%M") if d.paid_at else "", d.amount, d.currency,
                   "Anonyme" if d.anonymous or not d.user_id else (d.user.get_full_name() or d.user.username), d.reference)
                  for d in qs]
        return export_csv(f"dons-{c.slug}", ["Date", "Montant", "Devise", "Donateur", "Référence"], lignes)

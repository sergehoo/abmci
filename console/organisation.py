"""Module Organisation : assemblées (Eglise). Régions et districts viendront après validation de la
structure organisationnelle (cahier §21)."""
from django.contrib.gis.geos import Point
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from fidele.models import Eglise

from .listes import ConsolePagination, ordonner, tracer
from .views import ConsoleAPIView


class AssembleeSerializer(serializers.ModelSerializer):
    latitude = serializers.FloatField(required=False, allow_null=True, min_value=-90, max_value=90)
    longitude = serializers.FloatField(required=False, allow_null=True, min_value=-180, max_value=180)
    fideles = serializers.IntegerField(read_only=True, source="nb_fideles", default=0)
    droits = serializers.SerializerMethodField()
    name = serializers.CharField(max_length=250)

    class Meta:
        model = Eglise
        fields = ["id", "name", "ville", "pasteur", "latitude", "longitude", "fideles", "verse_date", "droits"]
        read_only_fields = ["verse_date"]

    def to_representation(self, obj):
        data = super().to_representation(obj)
        data["latitude"] = obj.location.y if obj.location else None
        data["longitude"] = obj.location.x if obj.location else None
        return data

    def get_droits(self, obj):
        return {"update": self.context["grants"].has("organisation.update", obj.pk)}

    def validate(self, data):
        lat, lon = data.pop("latitude", ...), data.pop("longitude", ...)
        if lat is not ... or lon is not ...:
            if (lat in (None, ...)) != (lon in (None, ...)):
                raise serializers.ValidationError("Latitude et longitude vont ensemble.")
            data["location"] = Point(lon, lat, srid=4326) if lat not in (None, ...) else None
        return data


class AssembleeBase(ConsoleAPIView):
    required_permission = "organisation.view"

    def queryset(self):
        qs = self.request.grants.filter(Eglise.objects.all(), "organisation.view", lookup="pk")
        return qs.annotate(nb_fideles=Count("fidele", filter=~Q(fidele__is_deleted=1), distinct=True))

    def ctx(self):
        return {"request": self.request, "grants": self.request.grants}


class AssembleeListeView(AssembleeBase):
    def get(self, request):
        qs = self.queryset()
        q = (request.query_params.get("q") or "").strip()
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(ville__icontains=q) | Q(pasteur__icontains=q))
        qs = ordonner(qs, request, {"name": ("name",), "ville": ("ville",), "fideles": ("nb_fideles",)}, "name")
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        return pagination.get_paginated_response(AssembleeSerializer(page, many=True, context=self.ctx()).data)

    def post(self, request):
        if not request.grants.is_national("organisation.create"):
            raise PermissionDenied("La création d'une assemblée est réservée au niveau national.")
        ser = AssembleeSerializer(data=request.data, context=self.ctx())
        ser.is_valid(raise_exception=True)
        eglise = ser.save()
        tracer(request, "creation_assemblee", eglise)
        return Response(AssembleeSerializer(self.queryset().get(pk=eglise.pk), context=self.ctx()).data,
                        status=status.HTTP_201_CREATED)


class AssembleeDetailView(AssembleeBase):
    def get(self, request, pk):
        return Response(AssembleeSerializer(get_object_or_404(self.queryset(), pk=pk), context=self.ctx()).data)

    def patch(self, request, pk):
        eglise = get_object_or_404(self.queryset(), pk=pk)
        if not request.grants.has("organisation.update", eglise.pk):
            raise PermissionDenied("Modification non autorisée pour cette assemblée.")
        ser = AssembleeSerializer(eglise, data=request.data, partial=True, context=self.ctx())
        ser.is_valid(raise_exception=True)
        # save() de l'Eglise notifie un changement de verset : on n'y touche pas ici
        ser.save()
        tracer(request, "modification_assemblee", eglise, champs=sorted(ser.validated_data))
        return Response(AssembleeSerializer(self.queryset().get(pk=pk), context=self.ctx()).data)

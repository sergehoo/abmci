"""API membre de la présence intelligente, montée sous /api/v2/ (application, JWT)."""
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from fidele.models import Eglise, Fidele

from . import presence
from .models import Evenement


class Base(APIView):
    permission_classes = [IsAuthenticated]

    def fidele(self):
        return get_object_or_404(Fidele.objects.select_related("eglise"), user=self.request.user)


class ZonesView(Base):
    """Zones que le téléphone surveille (géorepérage natif) : pointages des 24 prochaines heures et assemblée."""

    def get(self, request):
        return Response({"zones": presence.zones_pour(self.fidele()), "precision_max_m": presence.PRECISION_MAX_M})


class SignalSerializer(serializers.Serializer):
    zone = serializers.RegexField(r"^(ev|as)-\d+$")
    transition = serializers.ChoiceField(choices=["entree", "presence", "sortie"])
    latitude = serializers.FloatField(required=False, min_value=-90, max_value=90)
    longitude = serializers.FloatField(required=False, min_value=-180, max_value=180)
    precision = serializers.FloatField(required=False, min_value=0)


class SignalView(Base):
    """Signal du géorepérage : le serveur répond par la consigne (notifier, attendre, suspendre, stop, annoncer).
    Aucune présence n'est jamais validée ici."""
    throttle_scope = "presence"

    def post(self, request):
        s = SignalSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        fidele = self.fidele()
        type_, ident = d["zone"].split("-")
        args = (d["transition"], d.get("latitude"), d.get("longitude"), d.get("precision"))
        if type_ == "as":
            if int(ident) != fidele.eglise_id:
                return Response({"action": "aucune"})
            return Response(presence.signal_assemblee(fidele, get_object_or_404(Eglise, pk=ident), *args))
        evenement = get_object_or_404(presence.evenements_du_fidele(fidele), pk=ident)
        return Response({"zone": d["zone"], **presence.signal(fidele, evenement, *args)})


class RefusView(Base):
    """« Je ne participe pas » : plus aucun rappel pour cet événement."""

    def post(self, request, pk):
        fidele = self.fidele()
        evenement = get_object_or_404(presence.evenements_du_fidele(fidele), pk=pk)
        return Response(presence.refuser(fidele, evenement))

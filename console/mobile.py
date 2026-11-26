"""Paramétrage distant de l'application mobile (cahier MOB-17 mises à jour, MOB-18 paramétrage distant).

`GET /api/v2/app/config/` est public (lu avant connexion, y compris par les anciennes versions qui l'ignorent) ;
la console modifie ces réglages avec « parametres.manage »."""
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.cache import patch_cache_control
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from rbac.models import ParametresMobile

from .listes import tracer
from .views import ConsoleAPIView


class AppConfigView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        p = ParametresMobile.courant()
        resp = Response({
            "android": {"build_minimum": p.build_minimum_android, "build_recommande": p.build_recommande_android,
                        "url": p.url_android},
            "ios": {"build_minimum": p.build_minimum_ios, "build_recommande": p.build_recommande_ios, "url": p.url_ios},
            "maintenance": p.maintenance,
            "message_maintenance": p.message_maintenance,
            "message_mise_a_jour": p.message_mise_a_jour,
        })
        patch_cache_control(resp, public=True, max_age=300)
        return resp


class ParametresMobileSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParametresMobile
        exclude = ["id"]
        read_only_fields = ["updated_at"]

    def validate(self, data):
        instance = ParametresMobile(**{**{f.name: getattr(self.instance, f.name)
                                          for f in ParametresMobile._meta.concrete_fields}, **data})
        try:
            instance.clean()
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.message_dict)
        return data


class ParametresMobileView(ConsoleAPIView):
    required_permission = "parametres.view"

    def get(self, request):
        return Response(ParametresMobileSerializer(ParametresMobile.courant()).data)

    def patch(self, request):
        if not request.grants.is_national("parametres.manage"):
            raise PermissionDenied("Gestion réservée aux administrateurs des paramètres (niveau national).")
        p = ParametresMobile.courant()
        ser = ParametresMobileSerializer(p, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        tracer(request, "parametres_mobile", p, champs=sorted(ser.validated_data))
        return Response(ParametresMobileSerializer(p).data)

"""Administration du portail public (module Communication) : pages « Découvrir »."""
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from portail.models import PagePortail, ParametresPortail
from portail.public import portail_ouvert

from .listes import tracer
from .views import ConsoleAPIView


class PageSerializer(serializers.ModelSerializer):
    class Meta:
        model = PagePortail
        fields = ["id", "slug", "titre", "resume", "contenu", "publiee", "ordre", "updated_at"]
        read_only_fields = ["id", "updated_at"]


class PagesBase(ConsoleAPIView):
    required_permission = "communication.view"

    def exiger(self, action):
        # Pages communes à toute l'Alliance : portée nationale exigée pour les modifier
        if not self.request.grants.is_national(f"communication.{action}"):
            raise PermissionDenied("Les pages du portail relèvent de la communication nationale.")


class PagesView(PagesBase):
    def get(self, request):
        g = request.grants
        return Response({
            "pages": PageSerializer(PagePortail.objects.all(), many=True).data,
            "portail_ouvert": portail_ouvert(),
            "droits": {a: g.is_national(f"communication.{a}") for a in ("create", "update", "delete")},
        })

    def post(self, request):
        self.exiger("create")
        ser = PageSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        page = ser.save()
        tracer(request, "creation_page_portail", page)
        return Response(ser.data, status=status.HTTP_201_CREATED)


class PageView(PagesBase):
    def get(self, request, pk):
        return Response(PageSerializer(get_object_or_404(PagePortail, pk=pk)).data)

    def patch(self, request, pk):
        self.exiger("update")
        page = get_object_or_404(PagePortail, pk=pk)
        ser = PageSerializer(page, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        tracer(request, "modification_page_portail", page, champs=sorted(ser.validated_data))
        return Response(ser.data)

    def delete(self, request, pk):
        self.exiger("delete")
        page = get_object_or_404(PagePortail, pk=pk)
        tracer(request, "suppression_page_portail", page)
        page.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ParametresSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParametresPortail
        fields = ["youtube_chaine", "lien_youtube", "lien_facebook", "email_contact", "telephone_contact", "adresse",
                  "updated_at"]
        read_only_fields = ["updated_at"]


class ParametresPortailView(PagesBase):
    """Chaîne YouTube des prédications, réseaux et contact affichés sur le portail."""

    def get(self, request):
        return Response({**ParametresSerializer(ParametresPortail.courant()).data,
                         "modifiable": request.grants.is_national("communication.update")})

    def patch(self, request):
        self.exiger("update")
        p = ParametresPortail.courant()
        ser = ParametresSerializer(p, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        tracer(request, "modification_parametres_portail", p, champs=sorted(ser.validated_data))
        return Response({**ser.data, "modifiable": True})

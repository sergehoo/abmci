"""API membre de la Vision spirituelle et de la Parole du jour, montée sous /api/v2/ (application, JWT).

Les thèmes ne sont visibles qu'une fois validés et commencés ; la Parole du jour n'est jamais révélée à l'avance."""
from datetime import time

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .models import PreferenceParole, ThemeSpirituel
from .moteur import parole, presenter as presenter_parole


def _eglise(user):
    from fidele.models import Eglise
    eid = getattr(getattr(user, "fidele", None), "eglise_id", None)
    return Eglise.objects.filter(pk=eid).first() if eid else None


class Base(APIView):
    permission_classes = [IsAuthenticated]


class AccueilView(Base):
    """Hero annuel, thème du mois et Parole du jour (accueil de l'application)."""

    def get(self, request):
        return Response(services.accueil(request, _eglise(request.user)))


class ThemesView(Base):
    """Année : thème annuel et thèmes mensuels déjà ouverts ; `?archives=1` : années passées."""

    def get(self, request):
        jour = timezone.localdate()
        qs = services.visibles(jour)
        if request.query_params.get("archives"):
            annuels = qs.filter(niveau=ThemeSpirituel.Niveau.ANNUEL, fin__lt=jour).order_by("-annee")
            return Response([{**services.presenter_court(a, request),
                              "mois_themes": [services.presenter_court(m, request) for m in
                                              qs.filter(niveau=ThemeSpirituel.Niveau.MENSUEL, annee=a.annee)
                                              .order_by("debut")]} for a in annuels])
        try:
            annee = int(request.query_params.get("annee") or jour.year)
        except ValueError:
            annee = jour.year
        annuel = qs.filter(niveau=ThemeSpirituel.Niveau.ANNUEL, annee=annee).first()
        mois = qs.filter(niveau=ThemeSpirituel.Niveau.MENSUEL, annee=annee).order_by("debut")
        annees = sorted(set(qs.filter(niveau=ThemeSpirituel.Niveau.ANNUEL).values_list("annee", flat=True)),
                        reverse=True)
        return Response({"annee": annee, "annees": annees,
                         "annuel": services.presenter(annuel, request) if annuel else None,
                         "mois_themes": [services.presenter_court(m, request) for m in mois]})


class ThemeView(Base):
    def get(self, request, pk):
        return Response(services.presenter(get_object_or_404(services.visibles().select_related("parent"), pk=pk),
                                           request))


class ParoleView(Base):
    """Parole du jour (ou d'une date passée : `?date=AAAA-MM-JJ`)."""

    def get(self, request):
        jour = timezone.localdate()
        if request.query_params.get("date"):
            try:
                demande = serializers.DateField().to_internal_value(request.query_params["date"])
            except serializers.ValidationError:
                return Response({"detail": "Date invalide."}, status=400)
            if demande > jour:
                return Response({"detail": "La Parole de ce jour n'est pas encore disponible."}, status=404)
            jour = demande
        p = parole(jour, _eglise(request.user))
        if not p:
            return Response({"detail": "Aucune édition biblique disponible."}, status=404)
        return Response(presenter_parole(p, request))


class HistoriqueView(Base):
    def get(self, request):
        try:
            jours = max(1, min(int(request.query_params.get("jours") or 30), 366))
        except ValueError:
            jours = 30
        eglise = _eglise(request.user)
        parole(timezone.localdate(), eglise)  # la parole du jour figure toujours dans l'historique
        return Response([presenter_parole(p, request) for p in services.historique(eglise, jours)])


class PreferencesSerializer(serializers.Serializer):
    actif = serializers.BooleanField(required=False)
    heure = serializers.TimeField(required=False, format="%H:%M", input_formats=["%H:%M", "%H:%M:%S"])


class PreferencesView(Base):
    """Notification quotidienne : activée et heure (06:00 par défaut, par pas de 15 minutes)."""

    def get(self, request):
        p = services.preference(request.user)
        return Response({"actif": p.actif if p else True, "heure": (p.heure if p else time(6, 0)).strftime("%H:%M"),
                         "enregistree": p is not None})

    def put(self, request):
        s = PreferencesSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        valeurs = {}
        if "actif" in s.validated_data:
            valeurs["actif"] = s.validated_data["actif"]
        if "heure" in s.validated_data:
            h = s.validated_data["heure"]
            valeurs["heure"] = time(h.hour, h.minute - h.minute % 15)
        p, _ = PreferenceParole.objects.update_or_create(user=request.user, defaults=valeurs)
        return Response({"actif": p.actif, "heure": p.heure.strftime("%H:%M"), "enregistree": True})


class ThemePublicView(APIView):
    """Page publique d'un thème (lien de partage externe `/portail/vision/:id`) : thèmes validés et commencés
    seulement ; les autres répondent 404 sans rien révéler."""
    permission_classes = []
    authentication_classes = []
    throttle_scope = "portail-public"

    def get(self, request, pk):
        return Response(services.presenter(get_object_or_404(services.visibles().select_related("parent"), pk=pk),
                                           request))

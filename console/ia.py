"""Intelligence artificielle (`ia.*`) : copilote administratif (`ia.view`) et consommation (`ia.manage`)."""
from datetime import timedelta

from django.conf import settings
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from ia import client as ia
from ia import copilote
from ia.models import Utilisation

from .listes import tracer
from .views import ConsoleAPIView


class CopiloteSerializer(serializers.Serializer):
    question = serializers.CharField(max_length=4000)
    historique = serializers.ListField(child=serializers.DictField(), required=False, max_length=30, default=list)


class CopiloteView(ConsoleAPIView):
    required_permission = "ia.view"

    def get(self, request):
        return Response({"configure": ia.configuree(), "modele": ia.modele(),
                         "quota_restant": ia.quota_restant(request.user, "copilote")})

    def post(self, request):
        ser = CopiloteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if ia.quota_restant(request.user, "copilote") == 0:
            return Response({"detail": "Quota quotidien du copilote atteint."}, status=429)
        try:
            texte, outils = copilote.repondre(request, ser.validated_data["historique"], ser.validated_data["question"])
        except ia.IAIndisponible as e:
            return Response({"detail": e.message}, status=e.statut)
        tracer(request, "copilote_ia", None, outils=outils)  # sans contenu
        return Response({"texte": texte, "outils": outils, "quota_restant": ia.quota_restant(request.user, "copilote"),
                         "mention": "Réponse générée par une IA à partir des données autorisées : à vérifier avant diffusion."})


def cout(lignes):
    total = 0.0
    for l in lignes:
        t = settings.IA_TARIFS.get(l["modele"]) or settings.IA_TARIFS.get(ia.modele(), {})
        total += ((l["entree"] or 0) * t.get("entree", 0) + (l["sortie"] or 0) * t.get("sortie", 0)
                  + (l["cache_lu"] or 0) * t.get("cache_lu", 0) + (l["cache_ecrit"] or 0) * t.get("cache_ecrit", 0)) / 1e6
    return round(total, 2)


class ConsommationView(ConsoleAPIView):
    required_permission = "ia.view"

    def get(self, request):
        if not request.grants.has("ia.manage"):
            raise PermissionDenied("Consommation réservée aux responsables de l'IA (ia.manage).")
        jours = min(max(int(request.query_params.get("jours") or 30), 1), 365)
        qs = Utilisation.objects.filter(created_at__gte=timezone.now() - timedelta(days=jours))
        champs = dict(entree=Sum("tokens_entree"), sortie=Sum("tokens_sortie"), cache_lu=Sum("tokens_cache_lus"),
                      cache_ecrit=Sum("tokens_cache_ecrits"), appels=Count("id"))
        par_fonction = list(qs.values("fonction", "modele").annotate(**champs).order_by("fonction"))
        par_jour = list(qs.annotate(jour=TruncDate("created_at")).values("jour").annotate(appels=Count("id")).order_by("jour"))
        return Response({
            "configure": ia.configuree(), "modele": ia.modele(), "quotas": settings.IA_QUOTAS, "jours": jours,
            "appels": qs.count(), "erreurs": qs.filter(statut="erreur").count(), "refus": qs.filter(statut="refus").count(),
            "utilisateurs": qs.values("user").distinct().count(),
            "par_fonction": [{**l, "cout_estime_usd": cout([l])} for l in par_fonction],
            "par_jour": par_jour, "cout_estime_usd": cout(par_fonction),
        })

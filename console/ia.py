"""Intelligence artificielle (`ia.*`) : copilote administratif (`ia.view`) et consommation (`ia.manage`)."""
import re
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from ia import client as ia
from ia import copilote
from ia.models import ConfigurationIA, Utilisation

from .listes import tracer
from .views import ConsoleAPIView


class CopiloteSerializer(serializers.Serializer):
    question = serializers.CharField(max_length=4000)
    historique = serializers.ListField(child=serializers.DictField(), required=False, max_length=30, default=list)


class CopiloteView(ConsoleAPIView):
    required_permission = "ia.view"

    def get(self, request):
        return Response({**ia.etat("copilote", request.user), "modele": ia.modele("copilote")})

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
        conf = ia.configuration()
        par_jour = list(qs.annotate(jour=TruncDate("created_at")).values("jour").annotate(appels=Count("id")).order_by("jour"))
        return Response({
            "configure": ia.configuree(), "fournisseur": ia.FOURNISSEURS.get(ia.fournisseur(), ia.fournisseur()),
            "modele": ia.modele(), "quotas": {code: ia.quota(code, conf) for code in ia.FONCTIONS}, "jours": jours,
            "budget": ia.budget_info(),
            "appels": qs.count(), "erreurs": qs.filter(statut="erreur").count(), "refus": qs.filter(statut="refus").count(),
            "utilisateurs": qs.values("user").distinct().count(),
            "par_fonction": [{**l, "cout_estime_usd": round(ia.cout([l]), 2)} for l in par_fonction],
            "par_jour": par_jour, "cout_estime_usd": round(ia.cout(par_fonction), 2),
        })


class FonctionSerializer(serializers.Serializer):
    active = serializers.BooleanField()
    modele = serializers.RegexField(r"^[A-Za-z0-9._:@/-]*$", max_length=60, allow_blank=True, required=False, default="")
    effort = serializers.ChoiceField(choices=[""] + ia.EFFORTS, required=False, default="")
    quota = serializers.IntegerField(min_value=0, max_value=1000, required=False, allow_null=True, default=None)


class ConfigurationSerializer(serializers.Serializer):
    budget_mensuel_usd = serializers.DecimalField(max_digits=9, decimal_places=2, min_value=Decimal("0"), allow_null=True, required=False)
    numeros_urgence = serializers.CharField(max_length=300, allow_blank=True, required=False)
    fonctions = serializers.DictField(child=FonctionSerializer(), required=False)

    def validate_fonctions(self, valeur):
        inconnues = set(valeur) - set(ia.FONCTIONS)
        if inconnues:
            raise serializers.ValidationError(f"Fonctions inconnues : {', '.join(sorted(inconnues))}.")
        return valeur

    def validate_numeros_urgence(self, valeur):
        if valeur and not re.search(r"\d{2,}", valeur):
            raise serializers.ValidationError("Indiquez au moins un numéro d'urgence.")
        return valeur


class ConfigurationView(ConsoleAPIView):
    """Paramètres d'exploitation de l'IA : activation, modèle, effort et quota par fonction, plafond mensuel,
    numéros d'urgence. Lecture `ia.view`, modification réservée au national (`ia.manage`). Aucun secret exposé."""
    required_permission = "ia.view"

    def donnees(self):
        conf = ia.configuration()
        return {
            "fournisseur": ia.fournisseur(), "fournisseur_label": ia.FOURNISSEURS.get(ia.fournisseur(), ia.fournisseur()),
            "configure": ia.configuree(), "modele_defaut": settings.IA_MODELE, "efforts": ia.EFFORTS,
            "budget_mensuel_usd": conf.budget_mensuel_usd, "budget_defaut_usd": settings.IA_BUDGET_MENSUEL_USD,
            "budget": ia.budget_info(), "numeros_urgence": conf.numeros_urgence, "urgences_defaut": settings.IA_URGENCES,
            "fonctions": [{"code": code, "label": label, "active": ia.fonction_active(code, conf),
                           "modele": ia.reglage(code, conf).get("modele", ""), "modele_effectif": ia.modele(code, conf),
                           "effort": ia.reglage(code, conf).get("effort", ""),
                           "quota": ia.reglage(code, conf).get("quota"), "quota_defaut": settings.IA_QUOTAS.get(code)}
                          for code, label in ia.FONCTIONS.items()],
            "transcription": settings.IA_TRANSCRIPTION_FOURNISSEUR,
            "modifie_le": conf.updated_at if conf.pk and conf.updated_at else None,
        }

    def get(self, request):
        return Response(self.donnees())

    def patch(self, request):
        if not request.grants.is_national("ia.manage"):
            raise PermissionDenied("Paramètres de l'IA réservés à l'administration nationale (ia.manage).")
        ser = ConfigurationSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        conf, _ = ConfigurationIA.objects.get_or_create(pk=1)
        if "budget_mensuel_usd" in v:
            conf.budget_mensuel_usd = v["budget_mensuel_usd"]
        if "numeros_urgence" in v:
            conf.numeros_urgence = v["numeros_urgence"].strip()
        if "fonctions" in v:
            conf.fonctions = {**(conf.fonctions or {}), **{code: {k: x for k, x in r.items() if x not in ("", None)}
                                                            | {"active": r["active"]} for code, r in v["fonctions"].items()}}
        conf.modifie_par = request.user
        conf.save()
        tracer(request, "configuration_ia", None, champs=sorted(v))
        return Response(self.donnees())

"""Module Paramètres : rôles, attributions, fonctionnalités (feature flags) et journal d'audit.

Lecture : `parametres.view` ; écriture : `parametres.manage` au niveau national. Garde-fou : un
administrateur ne modifie pas ses propres attributions (séparation des pouvoirs), sauf super-utilisateur."""
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from fidele.models import Eglise
from rbac.catalogue import ACTIONS, MODULES, PERMISSIONS
from rbac.models import AccessRole, FeatureFlag, ParametresMobile, RoleAssignment

from .listes import ConsolePagination, ordonner, tracer
from .views import ConsoleAPIView

User = get_user_model()


def _nom(u):
    return (u.get_full_name() or u.username).strip() if u else None


class ParametresBase(ConsoleAPIView):
    required_permission = "parametres.view"

    def exiger_gestion(self):
        if not self.request.grants.is_national("parametres.manage"):
            raise PermissionDenied("Gestion réservée aux administrateurs des paramètres (niveau national).")


# ---- Rôles ------------------------------------------------------------------------------------------
class RoleSerializer(serializers.ModelSerializer):
    attributions = serializers.IntegerField(read_only=True, source="nb_attributions", default=0)
    permissions = serializers.ListField(child=serializers.CharField(), allow_empty=True)

    class Meta:
        model = AccessRole
        fields = ["id", "code", "name", "description", "portee", "permissions", "is_active", "attributions"]

    def validate_permissions(self, value):
        inconnues = sorted(set(value) - PERMISSIONS)
        if inconnues:
            raise serializers.ValidationError(f"Permissions inconnues : {', '.join(inconnues)}")
        return sorted(set(value))

    def validate(self, data):
        role = self.instance
        if role and "portee" in data and data["portee"] != role.portee and role.assignments.exists():
            raise serializers.ValidationError({"portee": "Rôle déjà attribué : sa portée ne peut plus changer."})
        if role and "code" in data and data["code"] != role.code:
            raise serializers.ValidationError({"code": "Le code d'un rôle existant ne change pas."})
        return data


class CatalogueView(ParametresBase):
    def get(self, request):
        return Response({"modules": [{"code": k, "label": v} for k, v in MODULES.items()],
                         "actions": [{"code": k, "label": v} for k, v in ACTIONS.items()]})


class RoleListeView(ParametresBase):
    def queryset(self):
        return AccessRole.objects.annotate(nb_attributions=Count("assignments", filter=Q(assignments__is_active=True)))

    def get(self, request):
        return Response(RoleSerializer(self.queryset().order_by("name"), many=True).data)

    def post(self, request):
        self.exiger_gestion()
        ser = RoleSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        role = ser.save()
        tracer(request, "creation_role", role)
        return Response(RoleSerializer(self.queryset().get(pk=role.pk)).data, status=status.HTTP_201_CREATED)


class RoleDetailView(RoleListeView):
    http_method_names = ["patch", "delete", "options"]

    def patch(self, request, pk):
        self.exiger_gestion()
        role = get_object_or_404(AccessRole, pk=pk)
        ser = RoleSerializer(role, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        tracer(request, "modification_role", role, champs=sorted(ser.validated_data))
        return Response(RoleSerializer(self.queryset().get(pk=pk)).data)

    def delete(self, request, pk):
        self.exiger_gestion()
        role = get_object_or_404(AccessRole, pk=pk)
        if role.assignments.exists():
            return Response({"detail": "Rôle attribué : désactivez-le plutôt que de le supprimer."},
                            status=status.HTTP_409_CONFLICT)
        tracer(request, "suppression_role", role)
        role.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---- Attributions -----------------------------------------------------------------------------------
class AttributionSerializer(serializers.ModelSerializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(is_active=True))
    role = serializers.PrimaryKeyRelatedField(queryset=AccessRole.objects.filter(is_active=True))
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), allow_null=True, required=False)
    utilisateur = serializers.SerializerMethodField()
    role_nom = serializers.CharField(source="role.name", read_only=True)
    eglise_nom = serializers.SerializerMethodField()
    cree_par = serializers.SerializerMethodField()

    class Meta:
        model = RoleAssignment
        fields = ["id", "user", "role", "eglise", "is_active", "created_at", "utilisateur", "role_nom", "eglise_nom",
                  "cree_par"]
        read_only_fields = ["created_at"]
        # Le validateur d'unicité automatique (contrainte user/role/eglise) rendrait l'assemblée obligatoire,
        # y compris pour les rôles nationaux : le doublon est contrôlé dans validate()
        validators = []

    def get_utilisateur(self, a):
        return {"id": a.user_id, "name": _nom(a.user), "email": a.user.email}

    def get_eglise_nom(self, a):
        return a.eglise.name if a.eglise_id else "Toutes les assemblées"

    def get_cree_par(self, a):
        return _nom(a.created_by)

    def validate(self, data):
        role = data.get("role") or self.instance.role
        eglise = data.get("eglise", self.instance.eglise if self.instance else None)
        if role.portee == AccessRole.Portee.NATIONAL and eglise is not None:
            raise serializers.ValidationError({"eglise": "Ce rôle est national : pas d'assemblée."})
        if role.portee == AccessRole.Portee.ASSEMBLEE and eglise is None:
            raise serializers.ValidationError({"eglise": "Ce rôle s'exerce sur une assemblée : la préciser."})
        user = data.get("user") or self.instance.user
        doublon = RoleAssignment.objects.filter(user=user, role=role, eglise=eglise)
        if self.instance:
            doublon = doublon.exclude(pk=self.instance.pk)
        if doublon.exists():
            raise serializers.ValidationError("Cette attribution existe déjà.")
        return data


class AttributionBase(ParametresBase):
    def verifier_cible(self, user):
        if user.pk == self.request.user.pk and not self.request.user.is_superuser:
            raise PermissionDenied("Vous ne pouvez pas modifier vos propres droits : demandez à un autre administrateur.")


class AttributionListeView(AttributionBase):
    def get(self, request):
        qs = RoleAssignment.objects.select_related("user", "role", "eglise", "created_by")
        p = request.query_params
        if p.get("q"):
            q = p["q"].strip()
            qs = qs.filter(Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q)
                           | Q(user__email__icontains=q) | Q(user__username__icontains=q))
        if (p.get("role") or "").isdigit():
            qs = qs.filter(role_id=int(p["role"]))
        if (p.get("eglise") or "").isdigit():
            qs = qs.filter(eglise_id=int(p["eglise"]))
        if p.get("actif") in ("0", "1"):
            qs = qs.filter(is_active=p["actif"] == "1")
        qs = ordonner(qs, request, {"utilisateur": ("user__last_name", "user__first_name"), "role": ("role__name",),
                                    "eglise": ("eglise__name",), "created_at": ("created_at",)}, "-created_at")
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        return pagination.get_paginated_response(AttributionSerializer(page, many=True).data)

    def post(self, request):
        self.exiger_gestion()
        if str(request.data.get("user")) == str(request.user.pk):
            self.verifier_cible(request.user)  # refus explicite avant toute validation
        ser = AttributionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        self.verifier_cible(ser.validated_data["user"])
        attribution = ser.save(created_by=request.user)
        tracer(request, "attribution_role", attribution, role=attribution.role.code, eglise=attribution.eglise_id)
        return Response(AttributionSerializer(attribution).data, status=status.HTTP_201_CREATED)


class AttributionDetailView(AttributionBase):
    def patch(self, request, pk):
        """Seule l'activation se modifie : pour changer de rôle ou d'assemblée, créer une autre attribution."""
        self.exiger_gestion()
        attribution = get_object_or_404(RoleAssignment.objects.select_related("user", "role", "eglise"), pk=pk)
        self.verifier_cible(attribution.user)
        actif = request.data.get("is_active")
        if not isinstance(actif, bool):
            return Response({"is_active": ["Valeur booléenne attendue."]}, status=status.HTTP_400_BAD_REQUEST)
        attribution.is_active = actif
        attribution.save(update_fields=["is_active"])
        tracer(request, "activation_attribution" if actif else "desactivation_attribution", attribution)
        return Response(AttributionSerializer(attribution).data)


class UtilisateurRechercheView(ParametresBase):
    def get(self, request):
        self.exiger_gestion()
        q = (request.query_params.get("q") or "").strip()
        if len(q) < 2:
            return Response([])
        users = (User.objects.filter(is_active=True).filter(
            Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q) | Q(username__icontains=q))
            .select_related("fidele__eglise").order_by("last_name", "first_name")[:20])
        return Response([{"id": u.pk, "name": _nom(u), "email": u.email,
                          "eglise": getattr(getattr(getattr(u, "fidele", None), "eglise", None), "name", None)}
                         for u in users])


# ---- Fonctionnalités --------------------------------------------------------------------------------
class FlagSerializer(serializers.ModelSerializer):
    eglises = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), many=True, required=False)

    class Meta:
        model = FeatureFlag
        fields = ["id", "code", "label", "description", "enabled", "eglises", "updated_at"]
        read_only_fields = ["code", "updated_at"]


class FlagListeView(ParametresBase):
    def get(self, request):
        return Response(FlagSerializer(FeatureFlag.objects.prefetch_related("eglises"), many=True).data)


class FlagDetailView(ParametresBase):
    def patch(self, request, pk):
        self.exiger_gestion()
        flag = get_object_or_404(FeatureFlag, pk=pk)
        ser = FlagSerializer(flag, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        tracer(request, "modification_flag", flag, enabled=flag.enabled)
        return Response(FlagSerializer(flag).data)


# ---- Journal d'audit des paramètres -----------------------------------------------------------------
class JournalView(ParametresBase):
    TYPES = {"+": "Création", "~": "Modification", "-": "Suppression"}

    def get(self, request):
        entrees = []
        sources = (("Rôle", AccessRole.history.select_related("history_user"), lambda h: h.name),
                   ("Attribution", RoleAssignment.history.select_related("history_user", "role", "user", "eglise"),
                    lambda h: f"{_nom(h.user)} — {h.role.name} ({h.eglise.name if h.eglise_id else 'national'})"),
                   ("Fonctionnalité", FeatureFlag.history.select_related("history_user"),
                    lambda h: f"{h.label} : {'activée' if h.enabled else 'désactivée'}"),
                   ("Application mobile", ParametresMobile.history.select_related("history_user"),
                    lambda h: (f"Android : minimum {h.build_minimum_android}, recommandé {h.build_recommande_android}"
                               f"{' · maintenance' if h.maintenance else ''}")))
        for objet, qs, libelle in sources:
            for h in qs.order_by("-history_date")[:100]:
                try:
                    texte = libelle(h)
                except Exception:  # objet lié supprimé depuis
                    texte = f"#{h.id}"
                entrees.append({"date": h.history_date, "objet": objet, "action": self.TYPES.get(h.history_type),
                                "detail": texte, "par": _nom(h.history_user)})
        entrees.sort(key=lambda e: e["date"], reverse=True)
        return Response(entrees[:150])

"""Entraide (signalements d'assistance) depuis l'espace membre web — même circuit que l'application :
le signalement est rattaché à l'assemblée du membre, les pasteurs sont prévenus par les signaux existants,
et le membre ne voit que ses propres demandes (jamais celles des autres)."""
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from fidele.models import ProblemCategory, ProblemReport

from .membre import EspaceView


def presenter(r):
    return {
        "id": r.pk, "titre": r.title, "description": r.description,
        "categorie": r.category.name if r.category_id else None,
        "gravite": r.severity, "gravite_label": r.get_severity_display(),
        "statut": r.status, "statut_label": r.get_status_display(),
        "created_at": r.created_at, "resolu_le": r.resolved_at,
        "reponse": (r.resolution_notes or "") if r.status == ProblemReport.Status.RESOLVED else "",
    }


class DemandeSerializer(serializers.Serializer):
    categorie = serializers.PrimaryKeyRelatedField(queryset=ProblemCategory.objects.filter(is_active=True))
    titre = serializers.CharField(max_length=180)
    description = serializers.CharField(max_length=5000)
    gravite = serializers.ChoiceField(choices=ProblemReport.Severity.choices, default=ProblemReport.Severity.MEDIUM)


class EntraideView(EspaceView):
    throttle_scope = "portail-entraide"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def fidele(self, request):
        f = getattr(request.user, "fidele", None)
        if not f or not f.eglise_id:
            raise PermissionDenied("Rattachez d'abord votre compte à une assemblée pour demander de l'aide.")
        return f

    def get(self, request):
        f = self.fidele(request)
        demandes = (ProblemReport.objects.filter(reporter=f, is_deleted=False).select_related("category")
                    .order_by("-created_at")[:50])
        return Response({
            "categories": [{"id": c.pk, "nom": c.name, "description": c.description or ""}
                           for c in ProblemCategory.objects.filter(is_active=True).order_by("name")],
            "gravites": [{"id": k, "nom": v} for k, v in ProblemReport.Severity.choices],
            "assemblee": f.eglise.name,
            "demandes": [presenter(r) for r in demandes],
        })

    def post(self, request):
        f = self.fidele(request)
        ser = DemandeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        r = ProblemReport.objects.create(reporter=f, eglise_id=f.eglise_id, category=v["categorie"],
                                         title=v["titre"].strip(), description=v["description"].strip(),
                                         severity=v["gravite"])
        return Response(presenter(r), status=status.HTTP_201_CREATED)

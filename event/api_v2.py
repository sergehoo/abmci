"""API v2 des événements pour le membre (application en JWT ; portail en session) : programme et
attestations de présence."""
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .attestations import attestation_pdf, attestation_valide
from .models import Evenement, ParticipationEvenement


def programme(e):
    return [{"id": i.pk, "debut": i.debut, "fin": i.fin, "titre": i.titre, "intervenant": i.intervenant,
             "fonction": i.fonction, "description": i.description, "lieu": i.lieu} for i in e.programme.all()]


class ProgrammeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, code):
        return Response(programme(get_object_or_404(Evenement, code=code)))


def mes_participations(user):
    f = getattr(user, "fidele", None)
    return ParticipationEvenement.objects.filter(fidele=f).select_related("evenement__eglise") if f else \
        ParticipationEvenement.objects.none()


class MesAttestationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = mes_participations(request.user).filter(qr_code_scanned=True, evenement__date_fin__lte=timezone.now()) \
            .order_by("-evenement__date_debut")[:100]
        return Response([{"code": p.evenement.code, "titre": p.evenement.titre, "debut": p.evenement.date_debut,
                          "eglise": p.evenement.eglise.name if p.evenement.eglise_id else None} for p in qs])


class AttestationView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, code):
        p = mes_participations(request.user).filter(evenement__code=code).select_related("fidele__user").first()
        if not attestation_valide(p):
            return Response({"detail": "Attestation disponible après l'événement, pour une présence enregistrée."},
                            status=404)
        return attestation_pdf(request, p)

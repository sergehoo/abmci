"""Bénévolat — côté membre (application en JWT ; portail en session) : missions, engagement, profil.
Flag « benevolat »."""
import logging

from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rbac.services import flags_for

from .models import Engagement, Mission, ProfilBenevole

logger = logging.getLogger(__name__)


def notifier(ids, titre, corps, data):
    ids = {i for i in ids if i}
    if not ids:
        return

    def envoyer():
        try:
            from abmci.services.notifications import push_inapp_notification
            push_inapp_notification(ids, type="BENEVOLAT", title=titre, body=corps, data={"type": "BENEVOLAT", **data})
        except Exception:
            logger.exception("Notification bénévolat non envoyée")

    transaction.on_commit(envoyer)


class Base(APIView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not flags_for(request.user).get("benevolat"):
            raise PermissionDenied("Le bénévolat n'est pas encore ouvert pour votre assemblée.")
        f = getattr(request.user, "fidele", None)
        self.eglise_id = f.eglise_id if f else None

    def missions(self):
        return (Mission.objects.filter(publiee=True, annulee=False)
                .filter(Q(eglise__isnull=True) | Q(eglise_id=self.eglise_id))
                .annotate(engages=Count("engagements", filter=Q(engagements__statut__in=Engagement.ACTIFS))))


def presenter(m, engagement=None):
    restantes = max(m.places - (getattr(m, "engages", 0) or 0), 0)
    return {"id": m.pk, "titre": m.titre, "type": m.type, "type_label": m.get_type_display(), "description": m.description,
            "competences": m.competences, "lieu": m.lieu, "debut": m.debut, "fin": m.fin, "places": m.places,
            "places_restantes": restantes, "eglise": m.eglise.name if m.eglise_id else None,
            "responsable": (m.responsable.get_full_name() or m.responsable.username).strip() if m.responsable_id else None,
            "mon_statut": engagement.statut if engagement else None,
            "mon_statut_label": engagement.get_statut_display() if engagement else None}


class MissionsView(Base):
    def get(self, request):
        qs = self.missions().filter(fin__gte=timezone.now()).select_related("eglise", "responsable").order_by("debut")[:100]
        mes = {e.mission_id: e for e in Engagement.objects.filter(user=request.user, mission__in=[m.pk for m in qs])}
        return Response([presenter(m, mes.get(m.pk)) for m in qs])


class EngagementView(Base):
    def post(self, request, pk):
        with transaction.atomic():
            # Verrou sur la mission seule (FOR UPDATE est incompatible avec l'agrégat des places)
            m = get_object_or_404(Mission.objects.select_for_update().filter(publiee=True, annulee=False).filter(
                Q(eglise__isnull=True) | Q(eglise_id=self.eglise_id)), pk=pk)
            if m.fin < timezone.now():
                return Response({"detail": "Cette mission est terminée."}, status=400)
            e = Engagement.objects.filter(mission=m, user=request.user).first()
            if e and e.statut in Engagement.ACTIFS:
                return Response(presenter(self.missions().select_related("eglise", "responsable").get(pk=pk), e))
            if Engagement.objects.filter(mission=m, statut__in=Engagement.ACTIFS).count() >= m.places:
                return Response({"detail": "Toutes les places sont prises pour cette mission."}, status=409)
            message = str(request.data.get("message") or "")[:300]
            if e:
                e.statut, e.message = Engagement.Statut.INSCRIT, message
                e.save(update_fields=["statut", "message"])
            else:
                e = Engagement.objects.create(mission=m, user=request.user, message=message)
        notifier({m.responsable_id} - {request.user.pk}, "Nouveau bénévole",
                 f"{request.user.get_full_name() or request.user.username} — {m.titre}", {"mission_id": str(m.pk)})
        return Response(presenter(self.missions().select_related("eglise", "responsable").get(pk=pk), e),
                        status=status.HTTP_201_CREATED)

    def delete(self, request, pk):
        Engagement.objects.filter(mission_id=pk, user=request.user, statut__in=[Engagement.Statut.INSCRIT,
                                                                               Engagement.Statut.CONFIRME],
                                  mission__debut__gt=timezone.now()).update(statut=Engagement.Statut.ANNULE)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MesEngagementsView(Base):
    def get(self, request):
        qs = (Engagement.objects.filter(user=request.user).exclude(statut=Engagement.Statut.ANNULE)
              .select_related("mission__eglise", "mission__responsable").order_by("-mission__debut")[:100])
        return Response({
            "missions_realisees": Engagement.objects.filter(user=request.user, statut=Engagement.Statut.PRESENT).count(),
            "engagements": [presenter(e.mission, e) for e in qs],
        })


class ProfilSerializer(serializers.ModelSerializer):
    disponibilites = serializers.ListField(child=serializers.ChoiceField(choices=ProfilBenevole.JOURS), max_length=7)

    class Meta:
        model = ProfilBenevole
        fields = ["competences", "disponibilites", "creneaux", "accepte_sollicitations", "updated_at"]
        read_only_fields = ["updated_at"]


class ProfilView(Base):
    def get(self, request):
        p = ProfilBenevole.objects.filter(user=request.user).first()
        return Response(ProfilSerializer(p).data if p else {"competences": "", "disponibilites": [], "creneaux": "",
                                                           "accepte_sollicitations": True, "updated_at": None})

    def put(self, request):
        p, _ = ProfilBenevole.objects.get_or_create(user=request.user)
        ser = ProfilSerializer(p, data=request.data)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)

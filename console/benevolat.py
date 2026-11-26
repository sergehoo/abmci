"""Solidarité → bénévolat (`solidarite.*`) : missions, engagés, présences, mobilisation des bénévoles."""
from datetime import timedelta

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from benevolat.api import notifier
from benevolat.models import Engagement, Mission, ProfilBenevole
from fidele.models import Eglise

from .listes import ConsolePagination, tracer
from .views import ConsoleAPIView

DELAI_MOBILISATION = timedelta(hours=24)


def _peut(g, action, eglise_id):
    return g.has(f"solidarite.{action}", eglise_id) if eglise_id else g.is_national(f"solidarite.{action}")


def _nom(u):
    return (u.get_full_name() or u.username).strip() if u else None


class Base(ConsoleAPIView):
    required_permission = "solidarite.view"

    def missions(self):
        scope = self.request.grants.eglises_for("solidarite.view")
        qs = Mission.objects.select_related("eglise", "responsable").annotate(
            engages=Count("engagements", filter=Q(engagements__statut__in=Engagement.ACTIFS)))
        return qs if scope is None else qs.filter(Q(eglise__isnull=True) | Q(eglise_id__in=scope))

    def exiger(self, action, eglise_id):
        if not _peut(self.request.grants, action, eglise_id):
            raise PermissionDenied("Action non autorisée pour cette mission.")


def _mission(request, m):
    return {"id": m.pk, "titre": m.titre, "type": m.type, "type_label": m.get_type_display(), "description": m.description,
            "competences": m.competences, "lieu": m.lieu, "debut": m.debut, "fin": m.fin, "places": m.places,
            "engages": m.engages, "publiee": m.publiee, "annulee": m.annulee, "responsable": _nom(m.responsable),
            "eglise": {"id": m.eglise_id, "name": m.eglise.name} if m.eglise_id else None,
            "derniere_mobilisation": m.derniere_mobilisation,
            "droits": {a: _peut(request.grants, a, m.eglise_id) for a in ("update", "delete")}}


class MissionSerializer(serializers.ModelSerializer):
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), allow_null=True, required=False)

    class Meta:
        model = Mission
        fields = ["titre", "type", "description", "competences", "eglise", "lieu", "debut", "fin", "places", "publiee",
                  "annulee"]

    def validate(self, data):
        debut = data.get("debut", getattr(self.instance, "debut", None))
        fin = data.get("fin", getattr(self.instance, "fin", None))
        if debut and fin and fin <= debut:
            raise serializers.ValidationError({"fin": "La fin doit suivre le début."})
        return data


class MissionsView(Base):
    def get(self, request):
        qs = self.missions()
        if request.query_params.get("periode") != "passees":
            qs = qs.filter(fin__gte=timezone.now())
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs.order_by("debut"), request, view=self)
        resp = pagination.get_paginated_response([_mission(request, m) for m in page])
        resp.data["droits"] = {"create": request.grants.has("solidarite.create"),
                               "national": request.grants.is_national("solidarite.create")}
        return resp

    def post(self, request):
        ser = MissionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        eglise = ser.validated_data.get("eglise")
        self.exiger("create", eglise.pk if eglise else None)
        m = ser.save(created_by=request.user, responsable=request.user)
        tracer(request, "creation_mission", m)
        return Response(_mission(request, self.missions().get(pk=m.pk)), status=status.HTTP_201_CREATED)


class MissionView(Base):
    def objet(self, pk):
        return get_object_or_404(self.missions(), pk=pk)

    def get(self, request, pk):
        m = self.objet(pk)
        engagements = Engagement.objects.filter(mission=m).select_related("user__fidele").order_by("created_at")
        return Response({**_mission(request, m), "benevoles": [
            {"id": e.pk, "nom": _nom(e.user), "statut": e.statut, "statut_label": e.get_statut_display(), "message": e.message,
             "telephone": str(e.user.fidele.phone) if getattr(e.user, "fidele", None) and e.user.fidele.phone else "",
             "inscrit_le": e.created_at} for e in engagements]})

    def patch(self, request, pk):
        m = self.objet(pk)
        self.exiger("update", m.eglise_id)
        etait_annulee = m.annulee
        ser = MissionSerializer(m, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        m = ser.save()
        if m.annulee and not etait_annulee:
            engages = set(Engagement.objects.filter(mission=m, statut__in=Engagement.ACTIFS).values_list("user_id", flat=True))
            notifier(engages, "Mission annulée", f"{m.titre} — {timezone.localtime(m.debut):%d/%m}", {"mission_id": str(m.pk)})
        tracer(request, "modification_mission", m)
        return self.get(request, pk)

    def delete(self, request, pk):
        m = self.objet(pk)
        self.exiger("delete", m.eglise_id)
        tracer(request, "suppression_mission", m)
        m.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class EngagementConsoleView(Base):
    def patch(self, request, pk, engagement):
        m = get_object_or_404(self.missions(), pk=pk)
        self.exiger("update", m.eglise_id)
        e = get_object_or_404(Engagement, pk=engagement, mission=m)
        statut = request.data.get("statut")
        if statut not in (Engagement.Statut.CONFIRME, Engagement.Statut.PRESENT, Engagement.Statut.ABSENT):
            return Response({"statut": ["Statut attendu : confirme, present ou absent."]}, status=400)
        e.statut = statut
        e.save(update_fields=["statut"])
        if statut == Engagement.Statut.CONFIRME:
            notifier({e.user_id}, "Participation confirmée", f"{m.titre} — {timezone.localtime(m.debut):%d/%m à %H:%M}",
                     {"mission_id": str(m.pk)})
        return Response({"id": e.pk, "statut": e.statut, "statut_label": e.get_statut_display()})


class MobiliserView(Base):
    """Sollicite les bénévoles disponibles (profil « accepte d'être sollicité ») de l'assemblée de la mission,
    éventuellement filtrés par compétence ; une fois par 24 h et par mission."""

    def post(self, request, pk):
        m = get_object_or_404(self.missions(), pk=pk)
        self.exiger("update", m.eglise_id)
        if not m.publiee or m.annulee or m.fin < timezone.now():
            return Response({"detail": "La mission doit être publiée et à venir."}, status=400)
        if m.derniere_mobilisation and timezone.now() - m.derniere_mobilisation < DELAI_MOBILISATION:
            return Response({"detail": "Les bénévoles ont déjà été sollicités pour cette mission il y a moins de 24 h."},
                            status=429)
        profils = ProfilBenevole.objects.filter(accepte_sollicitations=True, user__is_active=True)
        if m.eglise_id:
            profils = profils.filter(user__fidele__eglise_id=m.eglise_id)
        competence = str(request.data.get("competence") or "").strip()[:60]
        if competence:
            profils = profils.filter(competences__icontains=competence)
        deja = set(Engagement.objects.filter(mission=m).values_list("user_id", flat=True))
        ids = set(profils.values_list("user_id", flat=True)) - deja
        Mission.objects.filter(pk=m.pk).update(derniere_mobilisation=timezone.now())
        notifier(ids, "Une mission a besoin de vous", f"{m.titre} — {timezone.localtime(m.debut):%d/%m à %H:%M}",
                 {"mission_id": str(m.pk)})
        tracer(request, "mobilisation_benevoles", m, sollicites=len(ids))
        return Response({"sollicites": len(ids)})

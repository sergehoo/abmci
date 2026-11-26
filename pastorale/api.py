"""API membre du rendez-vous pastoral (application en JWT ; portail en session via portail.membre).
Flag « rendez_vous » ; le membre doit être rattaché à une assemblée."""
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rbac.services import flags_for

from .models import Creneau, Mode, RendezVous
from .services import nom, notifier, pasteurs_de, presenter, quand

DELAI_MINIMUM = timedelta(hours=2)   # réservation au plus tard 2 h avant
HORIZON = timedelta(days=60)
MAX_ACTIFS = 3


class RendezVousBase(APIView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not flags_for(request.user).get("rendez_vous"):
            raise PermissionDenied("Les rendez-vous pastoraux ne sont pas encore ouverts pour votre assemblée.")
        f = getattr(request.user, "fidele", None)
        if not f or not f.eglise_id:
            raise PermissionDenied("Rattachez d'abord votre compte à une assemblée.")
        self.fidele = f


def creneaux_libres(eglise_id):
    maintenant = timezone.now()
    return (Creneau.objects.filter(eglise_id=eglise_id, actif=True, debut__gte=maintenant + DELAI_MINIMUM,
                                   debut__lte=maintenant + HORIZON)
            .exclude(rendez_vous__statut__in=RendezVous.ACTIFS).select_related("pasteur").order_by("debut"))


class CreneauxView(RendezVousBase):
    def get(self, request):
        return Response([{"id": c.pk, "debut": c.debut, "fin": c.fin, "quand": quand(c.debut), "modes": c.modes,
                          "lieu": c.lieu, "pasteur": nom(c.pasteur)} for c in creneaux_libres(self.fidele.eglise_id)[:200]])


class DemandeSerializer(serializers.Serializer):
    creneau = serializers.IntegerField(required=False, allow_null=True, default=None)
    motif = serializers.ChoiceField(choices=RendezVous.Motif.choices)
    mode = serializers.ChoiceField(choices=Mode.choices, default=Mode.SUR_PLACE)
    message = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")
    telephone = serializers.CharField(max_length=30, required=False, allow_blank=True, default="")


class MesRendezVousView(RendezVousBase):
    throttle_scope = "rendez-vous"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request):
        qs = RendezVous.objects.filter(demandeur=request.user).select_related("eglise", "pasteur", "creneau")[:50]
        return Response([presenter(request, r) for r in qs])

    def post(self, request):
        ser = DemandeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        if RendezVous.objects.filter(demandeur=request.user, statut__in=RendezVous.ACTIFS).count() >= MAX_ACTIFS:
            return Response({"detail": f"Vous avez déjà {MAX_ACTIFS} rendez-vous en cours."}, status=400)
        telephone = v["telephone"].strip() or (str(self.fidele.phone) if self.fidele.phone else "")
        if v["mode"] == Mode.TELEPHONE and not telephone:
            return Response({"telephone": ["Indiquez le numéro auquel le pasteur peut vous appeler."]}, status=400)
        commun = {"demandeur": request.user, "eglise_id": self.fidele.eglise_id, "motif": v["motif"],
                  "mode": v["mode"], "message": v["message"].strip(), "telephone": telephone}
        try:
            with transaction.atomic():
                if v["creneau"]:
                    c = get_object_or_404(Creneau.objects.select_for_update(), pk=v["creneau"],
                                          eglise_id=self.fidele.eglise_id, actif=True)
                    if c.debut < timezone.now() + DELAI_MINIMUM:
                        return Response({"creneau": ["Ce créneau n'est plus réservable."]}, status=400)
                    if v["mode"] not in c.modes:
                        return Response({"mode": ["Ce mode d'entretien n'est pas proposé sur ce créneau."]}, status=400)
                    # Un créneau publié vaut engagement du pasteur : le rendez-vous est confirmé d'emblée
                    r = RendezVous.objects.create(**commun, creneau=c, pasteur=c.pasteur, debut=c.debut, fin=c.fin,
                                                  statut=RendezVous.Statut.CONFIRME)
                else:
                    r = RendezVous.objects.create(**commun)
        except IntegrityError:
            return Response({"creneau": ["Ce créneau vient d'être réservé. Choisissez-en un autre."]}, status=409)
        cibles = {r.pasteur_id} if r.pasteur_id else pasteurs_de(r.eglise_id)
        notifier(cibles - {request.user.pk}, "Nouveau rendez-vous pastoral" if r.pasteur_id else "Nouvelle demande de rendez-vous",
                 f"{nom(request.user)} — {r.get_motif_display()} — {quand(r.debut)}", r)
        return Response(presenter(request, r), status=status.HTTP_201_CREATED)


class AnnulerView(RendezVousBase):
    def post(self, request, pk):
        with transaction.atomic():
            r = get_object_or_404(RendezVous.objects.select_for_update(), pk=pk, demandeur=request.user)
            if r.statut not in RendezVous.ACTIFS or (r.debut and r.debut <= timezone.now()):
                return Response({"detail": "Ce rendez-vous ne peut plus être annulé."}, status=400)
            r.statut, r.annule_par = RendezVous.Statut.ANNULE, request.user
            r.save(update_fields=["statut", "annule_par", "updated_at"])
        cibles = {r.pasteur_id} if r.pasteur_id else pasteurs_de(r.eglise_id)
        notifier(cibles - {request.user.pk}, "Rendez-vous annulé", f"{nom(request.user)} a annulé le rendez-vous du {quand(r.debut)}.", r)
        r = RendezVous.objects.select_related("eglise", "pasteur", "creneau").get(pk=r.pk)
        return Response(presenter(request, r))

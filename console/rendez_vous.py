"""Pastorale → rendez-vous : disponibilités des pasteurs et suivi des demandes (accès pastoral uniquement).

Le motif détaillé n'apparaît que dans la fiche (consultation tracée) ; les listes n'exposent que le
nécessaire à l'organisation (demandeur, date, mode, motif général, statut)."""
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from fidele.models import Eglise
from pastorale.models import Creneau, Mode, RendezVous
from pastorale.services import nom, notifier, presenter, quand

from .listes import ConsolePagination, tracer
from .views import ConsoleAPIView

MAX_REPETITIONS = 12


class Base(ConsoleAPIView):
    required_permission = "pastorale.view"

    def exiger(self, action, eglise_id):
        if not self.request.grants.has(f"pastorale.{action}", eglise_id):
            raise PermissionDenied("Action réservée à l'accompagnement pastoral de cette assemblée.")


def _creneau(c):
    actif = next((r for r in c.rendez_vous.all() if r.statut in RendezVous.ACTIFS), None)
    return {"id": c.pk, "debut": c.debut, "fin": c.fin, "quand": quand(c.debut), "modes": c.modes, "lieu": c.lieu,
            "actif": c.actif, "pasteur": {"id": c.pasteur_id, "nom": nom(c.pasteur)},
            "eglise": {"id": c.eglise_id, "name": c.eglise.name},
            "reserve_par": nom(actif.demandeur) if actif else None}


class CreneauSerializer(serializers.Serializer):
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all())
    pasteur = serializers.IntegerField(required=False, allow_null=True, default=None)
    debut = serializers.DateTimeField()
    fin = serializers.DateTimeField()
    modes = serializers.ListField(child=serializers.ChoiceField(choices=Mode.choices), min_length=1)
    lieu = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    repetition_semaines = serializers.IntegerField(min_value=0, max_value=MAX_REPETITIONS, default=0)

    def validate(self, data):
        if data["fin"] <= data["debut"]:
            raise serializers.ValidationError({"fin": "La fin doit suivre le début."})
        if data["fin"] - data["debut"] > timedelta(hours=4):
            raise serializers.ValidationError({"fin": "Un créneau dure 4 heures au plus."})
        if data["debut"] < timezone.now():
            raise serializers.ValidationError({"debut": "Le créneau doit être dans le futur."})
        return data


class CreneauxView(Base):
    def get(self, request):
        qs = request.grants.filter(Creneau.objects.all(), "pastorale.view")
        if request.query_params.get("periode") != "passes":
            qs = qs.filter(fin__gte=timezone.now())
        if (request.query_params.get("eglise") or "").isdigit():
            qs = qs.filter(eglise_id=int(request.query_params["eglise"]))
        if request.query_params.get("mes") == "1":
            qs = qs.filter(pasteur=request.user)
        qs = qs.select_related("pasteur", "eglise").prefetch_related("rendez_vous__demandeur").order_by("debut")
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        return pagination.get_paginated_response([_creneau(c) for c in page])

    def post(self, request):
        ser = CreneauSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        eglise = v["eglise"]
        self.exiger("create", eglise.pk)
        pasteur_id = v["pasteur"] or request.user.pk
        from pastorale.services import pasteurs_de
        if pasteur_id not in pasteurs_de(eglise.pk) and not (pasteur_id == request.user.pk
                                                              and request.grants.has("pastorale.view", eglise.pk)):
            return Response({"pasteur": ["Cette personne n'a pas d'accès pastoral sur l'assemblée."]}, status=400)
        crees, ignores = [], 0
        with transaction.atomic():
            for semaine in range(v["repetition_semaines"] + 1):
                debut, fin = v["debut"] + timedelta(weeks=semaine), v["fin"] + timedelta(weeks=semaine)
                chevauche = Creneau.objects.filter(pasteur_id=pasteur_id, actif=True, debut__lt=fin, fin__gt=debut).exists()
                if chevauche:
                    ignores += 1
                    continue
                crees.append(Creneau.objects.create(eglise=eglise, pasteur_id=pasteur_id, debut=debut, fin=fin,
                                                    modes=sorted(set(v["modes"])), lieu=v["lieu"].strip(),
                                                    created_by=request.user))
        tracer(request, "creation_creneaux_pastoraux", eglise, nombre=len(crees), ignores=ignores)
        return Response({"crees": len(crees), "ignores": ignores}, status=status.HTTP_201_CREATED)


class CreneauView(Base):
    def delete(self, request, pk):
        c = get_object_or_404(request.grants.filter(Creneau.objects.all(), "pastorale.view"), pk=pk)
        self.exiger("delete", c.eglise_id)
        if c.rendez_vous.filter(statut__in=RendezVous.ACTIFS).exists():
            return Response({"detail": "Un rendez-vous est réservé sur ce créneau : annulez-le d'abord."}, status=409)
        tracer(request, "suppression_creneau_pastoral", c)
        c.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _ligne(r):
    return {"id": r.pk, "statut": r.statut, "statut_label": r.get_statut_display(), "motif_label": r.get_motif_display(),
            "mode": r.mode, "mode_label": Mode(r.mode).label, "debut": r.debut, "quand": quand(r.debut),
            "demandeur": nom(r.demandeur), "pasteur": nom(r.pasteur) or None,
            "eglise": {"id": r.eglise_id, "name": r.eglise.name}, "created_at": r.created_at}


class RendezVousListeView(Base):
    def get(self, request):
        p = request.query_params
        qs = request.grants.filter(RendezVous.objects.all(), "pastorale.view")
        vue = p.get("vue", "a_venir")
        if vue == "demandes":
            qs = qs.filter(statut=RendezVous.Statut.DEMANDE)
        elif vue == "a_venir":
            qs = qs.filter(statut=RendezVous.Statut.CONFIRME, debut__gte=timezone.now() - timedelta(hours=2))
        elif vue == "historique":
            qs = qs.exclude(Q(statut=RendezVous.Statut.DEMANDE) | Q(statut=RendezVous.Statut.CONFIRME,
                                                                      debut__gte=timezone.now() - timedelta(hours=2)))
        if p.get("mes") == "1":
            qs = qs.filter(pasteur=request.user)
        if (p.get("eglise") or "").isdigit():
            qs = qs.filter(eglise_id=int(p["eglise"]))
        ordre = "-debut" if vue == "historique" else "debut" if vue == "a_venir" else "created_at"
        qs = qs.select_related("demandeur", "pasteur", "eglise").order_by(ordre)
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        resp = pagination.get_paginated_response([_ligne(r) for r in page])
        resp.data["demandes"] = request.grants.filter(RendezVous.objects.filter(statut=RendezVous.Statut.DEMANDE),
                                                      "pastorale.view").count()
        return resp


class DecisionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["confirmer", "refuser", "annuler", "honorer", "absent", "lien"])
    debut = serializers.DateTimeField(required=False)
    fin = serializers.DateTimeField(required=False)
    mode = serializers.ChoiceField(choices=Mode.choices, required=False)
    lien_visio = serializers.URLField(required=False, allow_blank=True)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")

    def validate_lien_visio(self, v):
        if v and not v.startswith("https://"):
            raise serializers.ValidationError("Lien https attendu.")
        return v


class RendezVousDetailView(Base):
    def objet(self, request, pk, verrou=False):
        qs = RendezVous.objects.select_related("demandeur", "pasteur", "eglise", "creneau")
        if verrou:
            qs = qs.select_for_update(of=("self",))
        return get_object_or_404(request.grants.filter(qs, "pastorale.view"), pk=pk)

    def get(self, request, pk):
        r = self.objet(request, pk)
        tracer(request, "consultation_rendez_vous", r)  # accès au contenu confidentiel tracé (sans le contenu)
        g = request.grants
        return Response({**presenter(request, r), "lien_visio": r.lien_visio, "demandeur": nom(r.demandeur),
                         "droits": {"update": g.has("pastorale.update", r.eglise_id)}})

    def post(self, request, pk):
        ser = DecisionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        S = RendezVous.Statut
        with transaction.atomic():
            r = self.objet(request, pk, verrou=True)
            self.exiger("update", r.eglise_id)
            action, maintenant = v["action"], timezone.now()
            if action == "confirmer":
                if r.statut != S.DEMANDE:
                    return Response({"detail": "Seule une demande peut être confirmée."}, status=400)
                if not v.get("debut") or not v.get("fin") or v["fin"] <= v["debut"] or v["debut"] < maintenant:
                    return Response({"debut": ["Indiquez un horaire futur (début et fin)."]}, status=400)
                r.debut, r.fin, r.pasteur, r.statut = v["debut"], v["fin"], r.pasteur or request.user, S.CONFIRME
                r.mode = v.get("mode", r.mode)
            elif action in ("refuser", "annuler"):
                if r.statut not in RendezVous.ACTIFS:
                    return Response({"detail": "Ce rendez-vous n'est plus actif."}, status=400)
                r.statut, r.annule_par = (S.REFUSE if action == "refuser" else S.ANNULE), request.user
            elif action in ("honorer", "absent"):
                if r.statut != S.CONFIRME or not r.debut or r.debut > maintenant:
                    return Response({"detail": "Possible seulement après l'heure d'un rendez-vous confirmé."}, status=400)
                r.statut = S.HONORE if action == "honorer" else S.ABSENT
            if "lien_visio" in v:
                r.lien_visio = v["lien_visio"]
            if v.get("note"):
                r.note_pasteur = v["note"].strip()
            r.save()
        tracer(request, f"rendez_vous_{action}", r)
        messages = {
            "confirmer": ("Rendez-vous confirmé", f"Votre rendez-vous pastoral est fixé {quand(r.debut)}."),
            "refuser": ("Demande de rendez-vous déclinée", "Consultez le message de votre pasteur dans l'application."),
            "annuler": ("Rendez-vous annulé", f"Le rendez-vous du {quand(r.debut)} est annulé par votre pasteur."),
            "lien": ("Lien de visio disponible", f"Le lien de votre rendez-vous {quand(r.debut)} est disponible."),
        }
        if action in messages and (action != "lien" or r.lien_visio):
            notifier({r.demandeur_id}, *messages[action], r)
        r = self.objet(request, pk)
        return Response({**presenter(request, r), "lien_visio": r.lien_visio, "demandeur": nom(r.demandeur),
                         "droits": {"update": True}})

"""Pastorale → Mentorat et discipulat (`pastorale.*`) : validation des mentors, attribution des demandes
(`pastorale.manage`), suivi des accompagnements, modèles de parcours (étapes, cours Academy recommandé)."""
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from abmci.services.acces import nom
from academy.models import Cours
from fidele.models import Eglise
from mentorat import services
from mentorat.models import TYPES, Accompagnement, Demande, Mentor, ModeleParcours, Objectif

from .listes import tracer
from .views import ConsoleAPIView


class Base(ConsoleAPIView):
    required_permission = "pastorale.view"

    def portee(self, qs):
        return self.request.grants.filter(qs, "pastorale.view")

    def exiger(self, eglise_id):
        if not self.request.grants.has("pastorale.manage", eglise_id):
            raise PermissionDenied("Action réservée à la pastorale de cette assemblée.")


class MentorsView(Base):
    def get(self, request):
        qs = self.portee(Mentor.objects.select_related("user", "eglise")).annotate(
            actifs=Count("accompagnements", filter=Q(accompagnements__statut="actif")))
        statut = request.query_params.get("statut")
        if statut in Mentor.Statut.values:
            qs = qs.filter(statut=statut)
        return Response([{**services.mentor_data(m), "email": m.user.email, "valide_par": nom(m.valide_par),
                          "droits": {"manage": request.grants.has("pastorale.manage", m.eglise_id)}} for m in qs.order_by("statut", "user__last_name")])


class MentorView(Base):
    def post(self, request, pk):
        m = get_object_or_404(self.portee(Mentor.objects.select_related("user")), pk=pk)
        self.exiger(m.eglise_id)
        action = request.data.get("action")
        if action == "valider":
            m.statut, m.valide_par, m.valide_le = Mentor.Statut.VALIDE, request.user, timezone.now()
            services.notifier({m.user_id}, "Vous êtes mentor", "Votre candidature est validée par la pastorale.", mentor=m.pk)
        elif action == "suspendre":
            m.statut = Mentor.Statut.SUSPENDU
        else:
            return Response({"action": ["valider ou suspendre."]}, status=400)
        m.save()
        tracer(request, f"mentor_{action}", m)
        return Response(services.mentor_data(m))


class DemandesView(Base):
    def get(self, request):
        qs = self.portee(Demande.objects.select_related("demandeur", "eglise", "mentor_souhaite__user"))
        statut = request.query_params.get("statut", "nouvelle")
        if statut in Demande.Statut.values:
            qs = qs.filter(statut=statut)
        tracer(request, "consultation_demandes_mentorat", None)
        return Response([{"id": d.pk, "demandeur": nom(d.demandeur), "type": d.type, "type_label": d.get_type_display(),
                          "message": d.message, "statut": d.statut, "statut_label": d.get_statut_display(),
                          "eglise": {"id": d.eglise_id, "name": d.eglise.name}, "le": d.created_at,
                          "mentor_souhaite": {"id": d.mentor_souhaite_id, "nom": nom(d.mentor_souhaite.user)} if d.mentor_souhaite_id else None,
                          "droits": {"manage": request.grants.has("pastorale.manage", d.eglise_id)}}
                         for d in qs[:200]])


class AffectationSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["affecter", "refuser"])
    mentor = serializers.IntegerField(required=False)
    modele = serializers.IntegerField(required=False, allow_null=True)
    reponse = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class DemandeView(Base):
    def post(self, request, pk):
        ser = AffectationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        with transaction.atomic():
            d = get_object_or_404(self.portee(Demande.objects.select_for_update()), pk=pk)
            self.exiger(d.eglise_id)
            if d.statut != Demande.Statut.NOUVELLE:
                return Response({"detail": "Demande déjà traitée."}, status=400)
            if v["action"] == "refuser":
                d.statut, d.reponse = Demande.Statut.REFUSEE, v["reponse"]
                d.save(update_fields=["statut", "reponse"])
                services.notifier({d.demandeur_id}, "Votre demande de mentorat", "La pastorale vous a répondu.", demande=d.pk)
                return Response({"statut": d.statut})
            mentor = get_object_or_404(Mentor, pk=v.get("mentor"), eglise_id=d.eglise_id, statut=Mentor.Statut.VALIDE)
            if mentor.user_id == d.demandeur_id:
                return Response({"mentor": ["Un mentor ne s'accompagne pas lui-même."]}, status=400)
            if mentor.accompagnements.filter(statut="actif").count() >= mentor.capacite:
                return Response({"mentor": ["Ce mentor accompagne déjà le nombre de personnes prévu."]}, status=400)
            modele = None
            if v.get("modele"):
                modele = get_object_or_404(ModeleParcours.objects.filter(Q(eglise__isnull=True) | Q(eglise_id=d.eglise_id)), pk=v["modele"], actif=True)
            a = Accompagnement.objects.create(demande=d, mentor=mentor, mentore_id=d.demandeur_id, eglise_id=d.eglise_id,
                                              type=d.type, modele=modele, affecte_par=request.user)
            if modele:
                Objectif.objects.bulk_create([Objectif(accompagnement=a, ordre=i + 1, titre=e.get("titre", "")[:200],
                                                       description=e.get("description", ""))
                                              for i, e in enumerate(modele.etapes)])
            d.statut, d.reponse = Demande.Statut.AFFECTEE, v["reponse"]
            d.save(update_fields=["statut", "reponse"])
        services.notifier({d.demandeur_id}, "Un mentor vous accompagne", f"{nom(mentor.user)} — {dict(TYPES)[a.type]}",
                          accompagnement=a.pk)
        services.notifier({mentor.user_id}, "Nouvelle personne à accompagner", f"{nom(d.demandeur)} — {d.get_type_display()}",
                          accompagnement=a.pk)
        tracer(request, "affectation_mentorat", a)
        return Response({"statut": d.statut, "accompagnement": a.pk}, status=status.HTTP_201_CREATED)


class AccompagnementsView(Base):
    def get(self, request):
        qs = self.portee(Accompagnement.objects.select_related("mentor__user", "mentore", "eglise")).annotate(
            total=Count("objectifs"), atteints=Count("objectifs", filter=Q(objectifs__atteint_le__isnull=False)),
            nb_rencontres=Count("rencontres", distinct=True))
        statut = request.query_params.get("statut", "actif")
        if statut in Accompagnement.Statut.values:
            qs = qs.filter(statut=statut)
        return Response([{"id": a.pk, "mentor": nom(a.mentor.user), "mentore": nom(a.mentore), "type_label": dict(TYPES)[a.type],
                          "statut_label": a.get_statut_display(), "debut": a.debut, "eglise": a.eglise.name,
                          "progression": round(a.atteints * 100 / a.total) if a.total else 0, "rencontres": a.nb_rencontres}
                         for a in qs.order_by("-debut")[:200]])


class ModeleSerializer(serializers.ModelSerializer):
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), allow_null=True, required=False)
    cours_academy = serializers.PrimaryKeyRelatedField(queryset=Cours.objects.all(), allow_null=True, required=False)

    class Meta:
        model = ModeleParcours
        fields = ["type", "titre", "etapes", "cours_academy", "actif", "eglise"]

    def validate_etapes(self, etapes):
        if not isinstance(etapes, list) or not etapes or not all(isinstance(e, dict) and str(e.get("titre", "")).strip() for e in etapes):
            raise serializers.ValidationError("Au moins une étape, chacune avec un titre.")
        return [{"titre": str(e["titre"]).strip()[:200], "description": str(e.get("description", ""))[:1000]} for e in etapes[:30]]


def _modele(m):
    return {"id": m.pk, "type": m.type, "type_label": dict(TYPES)[m.type], "titre": m.titre, "etapes": m.etapes, "actif": m.actif,
            "eglise": {"id": m.eglise_id, "name": m.eglise.name} if m.eglise_id else None,
            "cours_academy": {"id": m.cours_academy_id, "titre": m.cours_academy.formation.nom} if m.cours_academy_id else None}


class ModelesView(Base):
    def modeles(self):
        scope = self.request.grants.eglises_for("pastorale.view")
        qs = ModeleParcours.objects.select_related("eglise", "cours_academy__formation")
        return qs if scope is None else qs.filter(Q(eglise__isnull=True) | Q(eglise_id__in=scope))

    def exiger_modele(self, eglise_id):
        g = self.request.grants
        if not (g.has("pastorale.manage", eglise_id) if eglise_id else g.is_national("pastorale.manage")):
            raise PermissionDenied("Modèle de cette assemblée (national : pastorale nationale).")

    def get(self, request):
        return Response({"modeles": [_modele(m) for m in self.modeles()],
                         "types": [{"code": c, "label": lbl} for c, lbl in TYPES],
                         "cours": [{"id": c.pk, "titre": c.formation.nom} for c in Cours.objects.filter(publie=True).select_related("formation")]})

    def post(self, request):
        ser = ModeleSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        eglise = ser.validated_data.get("eglise")
        self.exiger_modele(eglise.pk if eglise else None)
        m = ser.save()
        tracer(request, "creation_modele_parcours", m)
        return Response(_modele(m), status=status.HTTP_201_CREATED)


class ModeleView(ModelesView):
    http_method_names = ["patch", "options"]

    def patch(self, request, pk):
        m = get_object_or_404(self.modeles(), pk=pk)
        self.exiger_modele(m.eglise_id)
        ser = ModeleSerializer(m, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        tracer(request, "modification_modele_parcours", m)
        return Response(_modele(m))

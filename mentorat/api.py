"""Mentorat et discipulat (INN-25) — application (JWT) et portail (session) : demande d'accompagnement,
candidature de mentor, suivi (objectifs, notes, rencontres) côté mentoré et côté mentor. Flag « mentorat »."""
from datetime import timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from abmci.services.acces import VueModule, nom
from fidele.models import Eglise
from pastorale.models import Mode, RendezVous

from . import services
from .models import TYPES, Accompagnement, Demande, Mentor, Note, Objectif, Rencontre


class Base(VueModule):
    flag = "mentorat"
    permission_apercu = "pastorale.view"
    message_ferme = "Le mentorat n'est pas encore ouvert."

    def eglise(self):
        return getattr(getattr(self.request.user, "fidele", None), "eglise_id", None)


def demande_data(d):
    return {"id": d.id, "type": d.type, "type_label": d.get_type_display(), "statut": d.statut, "statut_label": d.get_statut_display(),
            "eglise": d.eglise.name, "reponse": d.reponse, "le": d.created_at,
            "accompagnement": d.accompagnement.pk if hasattr(d, "accompagnement") else None}


class MonMentoratView(Base):
    """Vue d'ensemble : mes demandes, mes accompagnements (mentoré), mon profil de mentor et mes mentorés."""

    def get(self, request):
        u = request.user
        mentor = Mentor.objects.filter(user=u).select_related("eglise").first()
        suivis = Accompagnement.objects.filter(mentore=u).select_related("mentor__user", "modele__cours_academy__formation")
        data = {"types": [{"code": c, "label": lbl} for c, lbl in TYPES],
                "demandes": [demande_data(d) for d in Demande.objects.filter(demandeur=u).select_related("eglise", "accompagnement")[:20]],
                "accompagnements": [services.accompagnement_data(request, a, "mentore") for a in suivis],
                "mentor": services.mentor_data(mentor) if mentor else None, "mentores": [],
                "a_une_assemblee": bool(self.eglise())}
        if mentor and mentor.statut == Mentor.Statut.VALIDE:
            data["mentores"] = [services.accompagnement_data(request, a, "mentor") for a in
                                mentor.accompagnements.exclude(statut="interrompu").select_related("mentore", "modele__cours_academy__formation")]
        return Response(data)


class MentorsView(Base):
    """Mentors validés et disponibles de l'assemblée (nom, domaines, présentation : rien d'autre)."""

    def get(self, request):
        eglise = request.query_params.get("eglise") or self.eglise()
        qs = Mentor.objects.filter(statut=Mentor.Statut.VALIDE, disponible=True, eglise_id=eglise).select_related("user", "eglise")
        return Response([services.mentor_data(m, public=True) for m in qs])


class DemandeSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=[c for c, _ in TYPES])
    message = serializers.CharField(max_length=3000, required=False, allow_blank=True, default="")
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), required=False, allow_null=True)
    mentor = serializers.PrimaryKeyRelatedField(queryset=Mentor.objects.filter(statut="valide"), required=False, allow_null=True)


class DemandesView(Base):
    ecritures_limitees = "rendez-vous"

    def post(self, request):
        ser = DemandeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        eglise_id = self.eglise() or (v["eglise"].pk if v.get("eglise") else None)
        if not eglise_id:
            return Response({"eglise": ["Choisissez l'assemblée qui vous accompagnera."]}, status=400)
        if Demande.objects.filter(demandeur=request.user, statut=Demande.Statut.NOUVELLE).exists():
            return Response({"detail": "Une demande est déjà en attente."}, status=409)
        mentor = v.get("mentor")
        d = Demande.objects.create(demandeur=request.user, eglise_id=eglise_id, type=v["type"], message=v["message"],
                                   mentor_souhaite=mentor if mentor and mentor.eglise_id == eglise_id else None)
        services.notifier(services.responsables(eglise_id) - {request.user.pk}, "Nouvelle demande de mentorat",
                          f"{d.get_type_display()} — à attribuer", demande=d.pk)
        return Response(demande_data(d), status=status.HTTP_201_CREATED)


class DemandeView(Base):
    def delete(self, request, pk):
        Demande.objects.filter(pk=pk, demandeur=request.user, statut=Demande.Statut.NOUVELLE).update(statut=Demande.Statut.ANNULEE)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CandidatureSerializer(serializers.Serializer):
    domaines = serializers.ListField(child=serializers.ChoiceField(choices=[c for c, _ in TYPES]), min_length=1, max_length=6)
    presentation = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")
    capacite = serializers.IntegerField(min_value=1, max_value=10, default=3)
    disponible = serializers.BooleanField(default=True)


class CandidatureView(Base):
    """Candidature de mentor (fidèle d'une assemblée), validée par la pastorale ; mise à jour de la disponibilité."""

    def put(self, request):
        eglise = self.eglise()
        if not eglise:
            raise PermissionDenied("Le mentorat est confié aux fidèles d'une assemblée.")
        ser = CandidatureSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        m, cree = Mentor.objects.get_or_create(user=request.user, defaults={"eglise_id": eglise, **ser.validated_data})
        if not cree:
            for k, v in ser.validated_data.items():
                setattr(m, k, v)
            m.save()
        else:
            services.notifier(services.responsables(eglise) - {request.user.pk}, "Candidature de mentor", nom(request.user), mentor=m.pk)
        return Response(services.mentor_data(m), status=status.HTTP_201_CREATED if cree else status.HTTP_200_OK)


class AccompagnementBase(Base):
    def objet(self, pk, mentor_seulement=False):
        a = get_object_or_404(Accompagnement.objects.select_related("mentor__user", "mentore", "modele__cours_academy__formation"), pk=pk)
        u = self.request.user
        if a.mentor.user_id == u.pk:
            return a, "mentor"
        if not mentor_seulement and a.mentore_id == u.pk:
            return a, "mentore"
        if services.pastorale(u, a.eglise_id, "manage"):
            return a, "pastorale"
        raise PermissionDenied("Accompagnement réservé au mentor, au mentoré et à la pastorale.")


class AccompagnementView(AccompagnementBase):
    def get(self, request, pk):
        a, role = self.objet(pk)
        return Response(services.accompagnement_data(request, a, role))

    def patch(self, request, pk):
        a, _ = self.objet(pk, mentor_seulement=True)
        if request.data.get("statut") in (Accompagnement.Statut.TERMINE, Accompagnement.Statut.INTERROMPU):
            a.statut, a.fin = request.data["statut"], timezone.localdate()
            a.save(update_fields=["statut", "fin"])
            services.notifier({a.mentore_id}, "Accompagnement clôturé", f"{a.get_statut_display()} — merci pour ce chemin parcouru",
                              accompagnement=a.pk)
        return self.get(request, pk)


class ObjectifSerializer(serializers.ModelSerializer):
    class Meta:
        model = Objectif
        fields = ["titre", "description", "echeance", "ordre"]


class ObjectifsView(AccompagnementBase):
    def post(self, request, pk):
        a, _ = self.objet(pk, mentor_seulement=True)
        ser = ObjectifSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ser.save(accompagnement=a, ordre=ser.validated_data.get("ordre") or a.objectifs.count() + 1)
        return Response(services.accompagnement_data(request, a, "mentor"), status=status.HTTP_201_CREATED)


class ObjectifView(AccompagnementBase):
    def patch(self, request, pk, objectif):
        a, role = self.objet(pk, mentor_seulement=True)
        o = get_object_or_404(Objectif, pk=objectif, accompagnement=a)
        if "atteint" in request.data:
            o.atteint_le = timezone.now() if request.data["atteint"] else None
            o.save(update_fields=["atteint_le"])
            if o.atteint_le:
                services.notifier({a.mentore_id}, "Étape franchie 🎉", o.titre, accompagnement=a.pk)
        return Response(services.accompagnement_data(request, a, role))


class NotesView(AccompagnementBase):
    def post(self, request, pk):
        a, role = self.objet(pk, mentor_seulement=True)
        texte = str(request.data.get("texte") or "").strip()[:3000]
        if not texte:
            return Response({"texte": ["Note vide."]}, status=400)
        partagee = bool(request.data.get("partagee"))
        Note.objects.create(accompagnement=a, auteur=request.user, texte=texte, partagee=partagee)
        if partagee:
            services.notifier({a.mentore_id}, "Nouveau message de votre mentor", "Ouvrez votre accompagnement", accompagnement=a.pk)
        return Response(services.accompagnement_data(request, a, role), status=status.HTTP_201_CREATED)


class RencontreSerializer(serializers.Serializer):
    debut = serializers.DateTimeField()
    duree_minutes = serializers.IntegerField(min_value=15, max_value=240, default=60)
    mode = serializers.ChoiceField(choices=Mode.choices, default=Mode.SUR_PLACE)
    sujet = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    lien_visio = serializers.URLField(required=False, allow_blank=True, default="")

    def validate_debut(self, d):
        if d < timezone.now():
            raise serializers.ValidationError("Choisissez une date à venir.")
        return d


class RencontresView(AccompagnementBase):
    """Rencontre planifiée par le mentor : rendez-vous de la pastorale (rappels et « mes rendez-vous » du mentoré)."""

    def post(self, request, pk):
        a, role = self.objet(pk, mentor_seulement=True)
        if role != "mentor":
            raise PermissionDenied("Seul le mentor planifie les rencontres.")
        if a.statut != Accompagnement.Statut.ACTIF:
            return Response({"detail": "Accompagnement clôturé."}, status=400)
        ser = RencontreSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        with transaction.atomic():
            rdv = RendezVous.objects.create(
                demandeur=a.mentore, eglise_id=a.eglise_id, pasteur=request.user, debut=v["debut"],
                fin=v["debut"] + timedelta(minutes=v["duree_minutes"]), mode=v["mode"],
                motif=RendezVous.Motif.SACREMENT if a.type == "bapteme" else RendezVous.Motif.CONSEIL,
                lien_visio=v["lien_visio"], statut=RendezVous.Statut.CONFIRME)
            Rencontre.objects.create(accompagnement=a, rendez_vous=rdv, sujet=v["sujet"])
        services.notifier({a.mentore_id}, "Rencontre avec votre mentor", f"{v['sujet'] or 'Rencontre'} — {timezone.localtime(rdv.debut):%d/%m à %H:%M}",
                          accompagnement=a.pk)
        return Response(services.accompagnement_data(request, a, role), status=status.HTTP_201_CREATED)

"""Module Formation de la console : catalogue national (parcours, sessions, modules) et inscriptions.

Le catalogue n'est rattaché à aucune assemblée : sa gestion est réservée aux droits nationaux.
Les inscriptions, elles, suivent l'assemblée du fidèle (consultation et gestion cloisonnées)."""
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from fidele.models import Fidele
from formation.models import Formation, FormationInscription, FormationModule, FormationPresence, FormationSession

from .listes import tracer
from .views import ConsoleAPIView

ACTIVES = ~Q(statut=FormationInscription.Statut.ABANDONNE)


def _nom(u):
    return (u.get_full_name() or u.username).strip() if u else None


class FormationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Formation
        fields = ["id", "slug", "nom", "theme", "description", "duree_mois", "format", "actif"]
        read_only_fields = ["slug"]


class SessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = FormationSession
        fields = ["id", "nom", "date_debut", "date_fin", "lieu", "capacite_max", "statut", "notes"]

    def validate(self, data):
        debut = data.get("date_debut", getattr(self.instance, "date_debut", None))
        fin = data.get("date_fin", getattr(self.instance, "date_fin", None))
        if debut and fin and fin < debut:
            raise serializers.ValidationError({"date_fin": "La fin doit suivre le début."})
        return data


class ModuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = FormationModule
        fields = ["id", "ordre", "titre", "description", "date_seance", "duree_minutes"]


class FormationBase(ConsoleAPIView):
    required_permission = "formation.view"

    def exiger_national(self, action):
        if not self.request.grants.is_national(f"formation.{action}"):
            raise PermissionDenied("Le catalogue des formations se gère au niveau national.")

    def inscriptions(self):
        """Inscriptions visibles : fidèles des assemblées autorisées."""
        return self.request.grants.filter(FormationInscription.objects.all(), "formation.view", "fidele__eglise")

    def droits(self):
        g = self.request.grants
        return {"catalogue": g.is_national("formation.update"), "creer": g.is_national("formation.create"),
                "inscrire": g.has("formation.update")}


def _session(s, inscrits=None):
    return {"id": s.pk, "nom": s.nom, "date_debut": s.date_debut, "date_fin": s.date_fin, "lieu": s.lieu,
            "capacite_max": s.capacite_max, "statut": s.statut, "statut_label": s.get_statut_display(),
            "notes": s.notes, "places_restantes": s.places_restantes, "progression": s.progression,
            "inscrits": inscrits, "formateur": _nom(s.formateur)}


class FormationListeView(FormationBase):
    def get(self, request):
        p = request.query_params
        qs = Formation.objects.annotate(nb_sessions=Count("sessions", distinct=True))
        if p.get("q"):
            qs = qs.filter(Q(nom__icontains=p["q"]) | Q(description__icontains=p["q"]))
        if p.get("theme") in dict(Formation.Theme.choices):
            qs = qs.filter(theme=p["theme"])
        if p.get("actif") in ("0", "1"):
            qs = qs.filter(actif=p["actif"] == "1")
        inscrits = dict(self.inscriptions().filter(ACTIVES).values("session__formation")
                        .annotate(n=Count("id")).values_list("session__formation", "n"))
        return Response({
            "droits": self.droits(),
            "themes": [{"id": k, "name": v} for k, v in Formation.Theme.choices],
            "results": [{**FormationSerializer(f).data, "theme_label": f.get_theme_display(),
                         "sessions": f.nb_sessions, "inscrits": inscrits.get(f.pk, 0)} for f in qs],
        })

    def post(self, request):
        self.exiger_national("create")
        ser = FormationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        formation = ser.save()
        tracer(request, "creation_formation", formation)
        return Response(FormationSerializer(formation).data, status=status.HTTP_201_CREATED)


class FormationDetailView(FormationBase):
    def get(self, request, pk):
        f = get_object_or_404(Formation, pk=pk)
        inscrits = dict(self.inscriptions().filter(ACTIVES, session__formation=f).values("session")
                        .annotate(n=Count("id")).values_list("session", "n"))
        return Response({**FormationSerializer(f).data, "theme_label": f.get_theme_display(),
                         "formateur": _nom(f.formateur_principal), "droits": self.droits(),
                         "sessions": [_session(s, inscrits.get(s.pk, 0))
                                      for s in f.sessions.select_related("formateur")]})

    def patch(self, request, pk):
        self.exiger_national("update")
        f = get_object_or_404(Formation, pk=pk)
        ser = FormationSerializer(f, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        tracer(request, "modification_formation", f, champs=sorted(ser.validated_data))
        return self.get(request, pk)


class SessionCreationView(FormationBase):
    def post(self, request, pk):
        self.exiger_national("create")
        formation = get_object_or_404(Formation, pk=pk)
        ser = SessionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        session = ser.save(formation=formation)
        tracer(request, "creation_session", session)
        return Response(_session(session, 0), status=status.HTTP_201_CREATED)


class SessionDetailView(FormationBase):
    def get(self, request, pk):
        s = get_object_or_404(FormationSession.objects.select_related("formation", "formateur"), pk=pk)
        modules = list(s.modules.all())
        inscriptions = (self.inscriptions().filter(session=s).select_related("fidele__user", "fidele__eglise")
                        .annotate(nb_presents=Count("presences", filter=Q(presences__present=True)))
                        .order_by("fidele__user__last_name", "fidele__user__first_name"))
        g = request.grants
        return Response({
            **_session(s, inscriptions.filter(ACTIVES).count()),
            "formation": {"id": s.formation_id, "nom": s.formation.nom},
            "modules": ModuleSerializer(modules, many=True).data,
            "droits": self.droits(),
            "inscriptions": [{
                "id": i.pk, "fidele": {"id": i.fidele_id, "name": _nom(i.fidele.user)},
                "eglise": i.fidele.eglise.name if i.fidele.eglise_id else None, "statut": i.statut,
                "statut_label": i.get_statut_display(), "note_finale": i.note_finale,
                "taux_presence": round(i.nb_presents / len(modules) * 100) if modules else 0,
                "date_inscription": i.date_inscription,
                "modifiable": g.has("formation.update", i.fidele.eglise_id) if i.fidele.eglise_id
                else g.is_national("formation.update"),
            } for i in inscriptions],
            "statuts": [{"id": k, "name": v} for k, v in FormationInscription.Statut.choices],
            "statuts_session": [{"id": k, "name": v} for k, v in FormationSession.Statut.choices],
        })

    def patch(self, request, pk):
        self.exiger_national("update")
        s = get_object_or_404(FormationSession, pk=pk)
        ser = SessionSerializer(s, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        tracer(request, "modification_session", s, champs=sorted(ser.validated_data))
        return self.get(request, pk)


class InscriptionCreationView(FormationBase):
    def post(self, request, pk):
        session = get_object_or_404(FormationSession, pk=pk)
        fidele_id = request.data.get("fidele")
        fidele = get_object_or_404(request.grants.filter(Fidele.objects.exclude(is_deleted=1), "formation.update"),
                                   pk=fidele_id) if str(fidele_id).isdigit() else None
        if fidele is None:
            return Response({"fidele": ["Fidèle introuvable dans votre périmètre."]}, status=400)
        if session.statut in (FormationSession.Statut.TERMINEE, FormationSession.Statut.ANNULEE):
            return Response({"detail": "Cette session n'accepte plus d'inscriptions."}, status=400)
        if session.places_restantes <= 0:
            return Response({"detail": "Session complète."}, status=status.HTTP_409_CONFLICT)
        try:
            with transaction.atomic():
                inscription = FormationInscription.objects.create(session=session, fidele=fidele)
        except IntegrityError:
            return Response({"detail": "Ce fidèle est déjà inscrit à cette session."}, status=400)
        tracer(request, "inscription_formation", inscription)
        return Response({"id": inscription.pk}, status=status.HTTP_201_CREATED)


class InscriptionSerializer(serializers.ModelSerializer):
    note_finale = serializers.IntegerField(min_value=0, max_value=20, allow_null=True, required=False)

    class Meta:
        model = FormationInscription
        fields = ["statut", "note_finale", "commentaire"]


class InscriptionDetailView(FormationBase):
    def patch(self, request, pk):
        inscription = get_object_or_404(self.inscriptions().select_related("fidele"), pk=pk)
        eglise = inscription.fidele.eglise_id
        g = request.grants
        if not (g.has("formation.update", eglise) if eglise else g.is_national("formation.update")):
            raise PermissionDenied("Modification non autorisée pour cette inscription.")
        ser = InscriptionSerializer(inscription, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        tracer(request, "modification_inscription", inscription, champs=sorted(ser.validated_data))
        return Response({"id": inscription.pk, **ser.data})


class PresencesView(FormationBase):
    """Feuille de présence d'un module : {"presents": [ids d'inscription]} pour les inscrits modifiables."""

    def put(self, request, pk, module):
        session = get_object_or_404(FormationSession, pk=pk)
        module = get_object_or_404(FormationModule, pk=module, session=session)
        presents = request.data.get("presents")
        if not isinstance(presents, list) or not all(isinstance(i, int) for i in presents):
            return Response({"presents": ["Liste d'identifiants attendue."]}, status=400)
        g = request.grants
        modifiables = [i for i in self.inscriptions().filter(session=session).select_related("fidele")
                       if (g.has("formation.update", i.fidele.eglise_id) if i.fidele.eglise_id
                           else g.is_national("formation.update"))]
        for i in modifiables:
            FormationPresence.objects.update_or_create(inscription=i, module=module,
                                                       defaults={"present": i.pk in presents})
        tracer(request, "presences_formation", module, inscrits=len(modifiables))
        return Response({"module": module.pk, "mis_a_jour": len(modifiables)})

    def get(self, request, pk, module):
        session = get_object_or_404(FormationSession, pk=pk)
        module = get_object_or_404(FormationModule, pk=module, session=session)
        ids = self.inscriptions().filter(session=session).values_list("pk", flat=True)
        return Response({"presents": list(FormationPresence.objects.filter(module=module, inscription_id__in=ids,
                                                                           present=True)
                                          .values_list("inscription_id", flat=True))})

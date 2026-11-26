"""Vie spirituelle — administration : plans de lecture (contenu éditorial, permission `mediatheque.*`) et
salons de prière (rencontres programmées, permission `evenements.*`).

Les plans sont générés à partir des livres et chapitres de la Bible enregistrée (aucun contenu inventé) ;
les méditations quotidiennes sont rédigées par l'équipe. La console ne voit **jamais** la progression d'une
personne, seulement le nombre d'inscrits."""
from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Max, Min, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from fidele.models import BibleVerse, BibleVersion, Eglise
from spiritualite.models import JourPlan, PlanLecture, SalonPriere

from .listes import ConsolePagination, tracer
from .views import ConsoleAPIView

MAX_JOURS = 400


def _peut(grants, module, action, eglise_id):
    return grants.has(f"{module}.{action}", eglise_id) if eglise_id else grants.is_national(f"{module}.{action}")


def livres_bible(version):
    """Livres dans l'ordre canonique (ordre d'import) avec leur nombre de chapitres."""
    return [{"livre": r["book"], "chapitres": r["chapitres"]} for r in
            BibleVerse.objects.filter(version__code=version).values("book")
            .annotate(premier=Min("id"), chapitres=Max("chapter")).order_by("premier")]


def generer_jours(version, livres, chapitres_par_jour):
    """Découpe les livres choisis en journées de `chapitres_par_jour` chapitres (sans couper entre deux livres)."""
    connus = {l["livre"]: l["chapitres"] for l in livres_bible(version)}
    jours = []
    for livre in livres:
        if livre not in connus:
            raise serializers.ValidationError({"livres": [f"Livre inconnu dans la version {version} : {livre}."]})
        for debut in range(1, connus[livre] + 1, chapitres_par_jour):
            jours.append([{"livre": livre, "debut": debut, "fin": min(debut + chapitres_par_jour - 1, connus[livre])}])
    if len(jours) > MAX_JOURS:
        raise serializers.ValidationError({"livres": [f"Plan trop long ({len(jours)} jours, {MAX_JOURS} au plus)."]})
    return jours


class Base(ConsoleAPIView):
    required_permission = "mediatheque.view"

    def exiger(self, action, eglise_id, module="mediatheque"):
        if not _peut(self.request.grants, module, action, eglise_id):
            raise PermissionDenied("Action non autorisée (portée nationale requise pour un contenu commun).")

    def plans(self):
        scope = self.request.grants.eglises_for("mediatheque.view")
        qs = PlanLecture.objects.select_related("eglise")
        return qs if scope is None else qs.filter(Q(eglise__isnull=True) | Q(eglise_id__in=scope))


class BibleLivresView(Base):
    def get(self, request):
        versions = list(BibleVersion.objects.order_by("code").values_list("code", flat=True))
        version = request.query_params.get("version") or ("LSG" if "LSG" in versions else (versions[0] if versions else ""))
        return Response({"versions": versions, "version": version, "livres": livres_bible(version) if version else []})


def _plan(request, p, detail=False):
    g = request.grants
    data = {"id": p.pk, "slug": p.slug, "titre": p.titre, "description": p.description, "version": p.version,
            "publie": p.publie, "eglise": {"id": p.eglise_id, "name": p.eglise.name} if p.eglise_id else None,
            "jours": getattr(p, "nb_jours", None), "inscrits": getattr(p, "nb_inscrits", None),
            "droits": {a: _peut(g, "mediatheque", a, p.eglise_id) for a in ("update", "delete")}}
    if detail:
        data["programme"] = [{"numero": j.numero, "libelle": j.libelle, "lectures": j.lectures,
                              "meditation": j.meditation} for j in p.jours.all()]
    return data


class PlanSerializer(serializers.Serializer):
    titre = serializers.CharField(max_length=160)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), allow_null=True, required=False, default=None)
    version = serializers.CharField(max_length=16, default="LSG")
    livres = serializers.ListField(child=serializers.CharField(max_length=64), min_length=1, max_length=80)
    chapitres_par_jour = serializers.IntegerField(min_value=1, max_value=10, default=1)
    publie = serializers.BooleanField(default=False)


class PlansView(Base):
    def get(self, request):
        qs = self.plans().annotate(nb_jours=Count("jours", distinct=True),
                                   nb_inscrits=Count("inscriptions", filter=Q(inscriptions__active=True), distinct=True))
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs.order_by("titre"), request, view=self)
        resp = pagination.get_paginated_response([_plan(request, p) for p in page])
        resp.data["droits"] = {"national": request.grants.is_national("mediatheque.create"),
                               "create": request.grants.has("mediatheque.create")}
        return resp

    def post(self, request):
        ser = PlanSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        self.exiger("create", v["eglise"].pk if v["eglise"] else None)
        jours = generer_jours(v["version"], v["livres"], v["chapitres_par_jour"])
        with transaction.atomic():
            p = PlanLecture.objects.create(titre=v["titre"].strip(), description=v["description"], eglise=v["eglise"],
                                           version=v["version"], publie=v["publie"], created_by=request.user)
            JourPlan.objects.bulk_create([JourPlan(plan=p, numero=i, lectures=l) for i, l in enumerate(jours, 1)])
        tracer(request, "creation_plan_lecture", p, jours=len(jours))
        p = self.plans().annotate(nb_jours=Count("jours")).get(pk=p.pk)
        return Response(_plan(request, p, detail=True), status=status.HTTP_201_CREATED)


class PlanView(Base):
    def objet(self, pk):
        return get_object_or_404(self.plans().annotate(nb_jours=Count("jours", distinct=True), nb_inscrits=Count(
            "inscriptions", filter=Q(inscriptions__active=True), distinct=True)), pk=pk)

    def get(self, request, pk):
        return Response(_plan(request, self.objet(pk), detail=True))

    def patch(self, request, pk):
        p = self.objet(pk)
        self.exiger("update", p.eglise_id)
        for champ, maxi in (("titre", 160), ("description", 5000)):
            if champ in request.data:
                valeur = str(request.data[champ] or "").strip()[:maxi]
                if champ == "titre" and not valeur:
                    return Response({"titre": ["Titre obligatoire."]}, status=400)
                setattr(p, champ, valeur)
        if "publie" in request.data:
            p.publie = bool(request.data["publie"])
        p.save()
        tracer(request, "modification_plan_lecture", p)
        return Response(_plan(request, self.objet(pk), detail=True))

    def delete(self, request, pk):
        p = self.objet(pk)
        self.exiger("delete", p.eglise_id)
        tracer(request, "suppression_plan_lecture", p, inscrits=p.nb_inscrits)
        p.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class JourView(Base):
    def patch(self, request, pk, numero):
        p = get_object_or_404(self.plans(), pk=pk)
        self.exiger("update", p.eglise_id)
        j = get_object_or_404(JourPlan, plan=p, numero=numero)
        j.meditation = str(request.data.get("meditation") or "")[:10000]
        j.save(update_fields=["meditation"])
        return Response({"numero": j.numero, "libelle": j.libelle, "lectures": j.lectures, "meditation": j.meditation})


# ---- Salons de prière -------------------------------------------------------------------------------------
class SalonSerializer(serializers.Serializer):
    titre = serializers.CharField(max_length=160)
    sujets = serializers.CharField(required=False, allow_blank=True, default="")
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), allow_null=True, required=False, default=None)
    visibilite = serializers.ChoiceField(choices=SalonPriere.Visibilite.choices, default=SalonPriere.Visibilite.TOUS)
    debut = serializers.DateTimeField()
    duree_minutes = serializers.IntegerField(min_value=15, max_value=480, default=60)
    lien_audio = serializers.URLField()
    moderateurs = serializers.ListField(child=serializers.IntegerField(), required=False, default=list, max_length=10)
    moderateurs_fideles = serializers.ListField(child=serializers.IntegerField(), required=False, default=list,
                                                max_length=10, help_text="Fiches fidèles (sélecteur de la console)")
    repetition_semaines = serializers.IntegerField(min_value=0, max_value=12, default=0)

    def validate_lien_audio(self, v):
        if not v.startswith("https://"):
            raise serializers.ValidationError("Lien https attendu.")
        return v

    def validate(self, data):
        if data["visibilite"] == SalonPriere.Visibilite.ASSEMBLEE and not data.get("eglise"):
            raise serializers.ValidationError({"eglise": "Précisez l'assemblée."})
        if data["debut"] < timezone.now():
            raise serializers.ValidationError({"debut": "Le salon doit être programmé dans le futur."})
        return data


def _salon(request, s):
    g = request.grants
    return {"id": s.pk, "serie": str(s.serie), "titre": s.titre, "sujets": s.sujets, "debut": s.debut,
            "duree_minutes": s.duree_minutes, "lien_audio": s.lien_audio, "visibilite": s.visibilite,
            "eglise": {"id": s.eglise_id, "name": s.eglise.name} if s.eglise_id else None, "annule": s.annule,
            "moderateurs": [{"id": m.pk, "nom": (m.get_full_name() or m.username).strip()} for m in s.moderateurs.all()],
            "inscrits": getattr(s, "nb_inscrits", None),
            "droits": {a: _peut(g, "evenements", a, s.eglise_id) for a in ("update", "delete")}}


class SalonsBase(ConsoleAPIView):
    required_permission = "evenements.view"

    def visibles(self):
        scope = self.request.grants.eglises_for("evenements.view")
        qs = SalonPriere.objects.select_related("eglise").prefetch_related("moderateurs")
        return qs if scope is None else qs.filter(Q(eglise__isnull=True) | Q(eglise_id__in=scope))

    def exiger(self, action, eglise_id):
        if not _peut(self.request.grants, "evenements", action, eglise_id):
            raise PermissionDenied("Action non autorisée pour ce salon.")


class SalonsView(SalonsBase):
    def get(self, request):
        qs = self.visibles().annotate(nb_inscrits=Count("inscriptions"))
        if request.query_params.get("periode") != "passes":
            qs = qs.filter(debut__gte=timezone.now() - timedelta(hours=8))
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs.order_by("debut"), request, view=self)
        return pagination.get_paginated_response([_salon(request, s) for s in page])

    def post(self, request):
        ser = SalonSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        self.exiger("create", v["eglise"].pk if v["eglise"] else None)
        from django.contrib.auth import get_user_model
        moderateurs = list(get_user_model().objects.filter(Q(pk__in=v["moderateurs"]) | Q(fidele__pk__in=v["moderateurs_fideles"]),
                                                           is_active=True).distinct())
        crees = []
        with transaction.atomic():
            premier = None
            for semaine in range(v["repetition_semaines"] + 1):
                s = SalonPriere.objects.create(
                    titre=v["titre"].strip(), sujets=v["sujets"], eglise=v["eglise"], visibilite=v["visibilite"],
                    debut=v["debut"] + timedelta(weeks=semaine), duree_minutes=v["duree_minutes"],
                    lien_audio=v["lien_audio"], created_by=request.user, **({"serie": premier.serie} if premier else {}))
                s.moderateurs.set(moderateurs)
                premier = premier or s
                crees.append(s)
        tracer(request, "creation_salons_priere", premier, nombre=len(crees))
        return Response({"crees": len(crees)}, status=status.HTTP_201_CREATED)


class SalonView(SalonsBase):
    def patch(self, request, pk):
        s = get_object_or_404(self.visibles(), pk=pk)
        self.exiger("update", s.eglise_id)
        if "annule" in request.data:
            s.annule = bool(request.data["annule"])
        if "lien_audio" in request.data:
            lien = str(request.data["lien_audio"] or "")
            if not lien.startswith("https://"):
                return Response({"lien_audio": ["Lien https attendu."]}, status=400)
            s.lien_audio = lien
        if "sujets" in request.data:
            s.sujets = str(request.data["sujets"] or "")[:5000]
        s.save()
        tracer(request, "modification_salon_priere", s)
        return Response(_salon(request, self.visibles().annotate(nb_inscrits=Count("inscriptions")).get(pk=pk)))

    def delete(self, request, pk):
        s = get_object_or_404(self.visibles(), pk=pk)
        self.exiger("delete", s.eglise_id)
        tracer(request, "suppression_salon_priere", s)
        s.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

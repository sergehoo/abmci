"""Vie spirituelle — administration : plans de lecture (contenu éditorial, permission `mediatheque.*`) et
salons de prière (rencontres programmées, permission `evenements.*`).

Les plans sont générés à partir des livres et chapitres de la Bible enregistrée (aucun contenu inventé) ;
les méditations quotidiennes sont rédigées par l'équipe. La console ne voit **jamais** la progression d'une
personne, seulement le nombre d'inscrits."""
import json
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


PASTORAL = ("meditation", "priere", "question", "application")


def _plan(request, p, detail=False):
    g = request.grants
    data = {"id": p.pk, "slug": p.slug, "titre": p.titre, "description": p.description, "version": p.version,
            "publie": p.publie, "eglise": {"id": p.eglise_id, "name": p.eglise.name} if p.eglise_id else None,
            "jours": getattr(p, "nb_jours", None), "inscrits": getattr(p, "nb_inscrits", None),
            "categorie": p.categorie, "theme": p.theme, "public": p.public, "modele": p.modele,
            "publication_le": p.publication_le, "campagne": p.campagne, "campagne_debut": p.campagne_debut,
            "statut_pastoral": p.statut_pastoral, "statut_pastoral_label": p.get_statut_pastoral_display(),
            "soumis_par": (p.soumis_par.get_full_name() or p.soumis_par.username) if p.soumis_par_id else None,
            "valide_par": (p.valide_par.get_full_name() or p.valide_par.username) if p.valide_par_id else None,
            "valide_le": p.valide_le,
            "droits": {**{a: _peut(g, "mediatheque", a, p.eglise_id) for a in ("update", "delete")},
                       "valider": _peut(g, "pastorale", "manage", p.eglise_id)}}
    if detail:
        data["programme"] = [{"numero": j.numero, "titre": j.titre, "libelle": j.libelle, "lectures": j.lectures,
                              **{k: getattr(j, k) for k in PASTORAL}} for j in p.jours.all()]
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


class CiblageSerializer(serializers.Serializer):
    categorie = serializers.ChoiceField(choices=PlanLecture.Categorie.choices)
    theme = serializers.CharField(max_length=60, allow_blank=True)
    public = serializers.ChoiceField(choices=PlanLecture.Public.choices)
    publication_le = serializers.DateTimeField(allow_null=True)
    campagne = serializers.BooleanField()
    campagne_debut = serializers.DateField(allow_null=True)
    version = serializers.CharField(max_length=16)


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
        ser = CiblageSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        for champ, valeur in ser.validated_data.items():
            setattr(p, champ, valeur)
        if p.campagne and not p.campagne_debut:
            return Response({"campagne_debut": ["Date de début de la campagne requise."]}, status=400)
        if p.campagne and p.eglise_id is None and not request.grants.is_national("mediatheque.update"):
            raise PermissionDenied("Une campagne nationale requiert une portée nationale.")
        p.save()
        tracer(request, "modification_plan_lecture", p, champs=sorted(request.data.keys()))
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
        modifies = []
        if "titre" in request.data:
            j.titre = str(request.data.get("titre") or "").strip()[:160]
            modifies.append("titre")
        for champ in PASTORAL:
            if champ in request.data:
                setattr(j, champ, str(request.data.get(champ) or "").strip()[:10000])
                modifies.append(champ)
        j.save(update_fields=modifies or None)
        if any(c in PASTORAL for c in modifies):
            # tout enseignement modifié repasse par la validation pastorale avant d'être de nouveau exposé
            if p.statut_pastoral in (PlanLecture.StatutPastoral.AUCUN, PlanLecture.StatutPastoral.VALIDE,
                                     PlanLecture.StatutPastoral.EN_VALIDATION):
                p.statut_pastoral = PlanLecture.StatutPastoral.BROUILLON
                p.valide_par, p.valide_le = None, None
                p.save(update_fields=["statut_pastoral", "valide_par", "valide_le", "updated_at"])
            tracer(request, "redaction_enseignement_plan", p, jour=j.numero)
        return Response({"numero": j.numero, "titre": j.titre, "libelle": j.libelle, "lectures": j.lectures,
                         **{k: getattr(j, k) for k in PASTORAL}, "statut_pastoral": p.statut_pastoral})


class PastoralView(Base):
    """Validation pastorale des enseignements (méditations, prières, questions, applications) :
    soumission par l'équipe éditoriale, validation ou renvoi par une autre personne habilitée
    (`pastorale.manage` sur la portée du plan). Rien n'est exposé aux membres avant la validation."""
    required_permission = None  # éditeurs (médiathèque) ou responsables pastoraux : contrôle par action

    def visibles(self):
        """Plans de la portée médiathèque ou de la portée pastorale (le valideur relit sans droit médiathèque)."""
        g = self.request.grants
        qs = PlanLecture.objects.select_related("eglise", "soumis_par", "valide_par")
        perms = ("mediatheque.view", "pastorale.manage")
        if any(g.is_national(x) for x in perms):
            return qs
        ids = set().union(*[set(g.eglises_for(x)) for x in perms])
        if not ids:
            raise PermissionDenied("Accès réservé à l'équipe éditoriale et aux responsables pastoraux.")
        return qs.filter(Q(eglise__isnull=True) | Q(eglise_id__in=ids))

    def get(self, request, pk):
        p = get_object_or_404(self.visibles().annotate(nb_jours=Count("jours")), pk=pk)
        return Response(_plan(request, p, detail=True))

    def post(self, request, pk):
        p = get_object_or_404(self.visibles(), pk=pk)
        action = request.data.get("action")
        S = PlanLecture.StatutPastoral
        if action == "soumettre":
            self.exiger("update", p.eglise_id)
            if not any(p.jours.exclude(**{k: ""}).exists() for k in PASTORAL):
                return Response({"detail": "Aucun enseignement rédigé à valider."}, status=400)
            p.statut_pastoral, p.soumis_par = S.EN_VALIDATION, request.user
            p.save(update_fields=["statut_pastoral", "soumis_par", "updated_at"])
        elif action in ("valider", "renvoyer"):
            if not _peut(request.grants, "pastorale", "manage", p.eglise_id):
                raise PermissionDenied("Validation pastorale réservée aux responsables pastoraux habilités.")
            if p.statut_pastoral != S.EN_VALIDATION:
                return Response({"detail": "Le plan n'est pas en validation."}, status=400)
            if p.soumis_par_id == request.user.pk:
                raise PermissionDenied("La validation doit être faite par une autre personne que l'auteur.")
            if action == "valider":
                p.statut_pastoral, p.valide_par, p.valide_le = S.VALIDE, request.user, timezone.now()
            else:
                p.statut_pastoral = S.BROUILLON
            p.save(update_fields=["statut_pastoral", "valide_par", "valide_le", "updated_at"])
        else:
            return Response({"action": ["soumettre, valider ou renvoyer."]}, status=400)
        tracer(request, f"pastoral_{action}_plan_lecture", p, motif=str(request.data.get("motif") or "")[:300])
        return Response(_plan(request, self.visibles().annotate(nb_jours=Count("jours")).get(pk=p.pk), detail=True))


class ValidationPastoraleView(Base):
    """File des plans dont les enseignements attendent une validation pastorale (portée du valideur)."""
    required_permission = "pastorale.manage"

    def get(self, request):
        g = request.grants
        qs = PlanLecture.objects.filter(statut_pastoral=PlanLecture.StatutPastoral.EN_VALIDATION).select_related(
            "eglise", "soumis_par", "valide_par").annotate(nb_jours=Count("jours"))
        if not g.is_national("pastorale.manage"):
            qs = qs.filter(eglise_id__in=g.eglises_for("pastorale.manage") or [])
        return Response([_plan(request, p) for p in qs.order_by("updated_at")])


class CatalogueView(Base):
    """Import (idempotent, non publié) du catalogue officiel des plans de lecture biblique."""

    def get(self, request):
        from spiritualite.catalogue import PLANS
        presents = dict(PlanLecture.objects.filter(modele__in=list(PLANS)).values_list("modele", "pk"))
        return Response([{"code": c, "titre": d["titre"], "categorie": d["categorie"], "importe": c in presents,
                          "id": presents.get(c)} for c, d in PLANS.items()])

    def post(self, request):
        import io
        from django.core.management import call_command
        if not request.grants.is_national("mediatheque.create"):
            raise PermissionDenied("Import du catalogue national : portée nationale requise.")
        sortie = io.StringIO()
        call_command("importer_plans_lecture", stdout=sortie)
        tracer(request, "import_catalogue_plans_lecture", None)
        return Response({"rapport": sortie.getvalue().strip().splitlines()[-1:]})


class StatistiquesPlanView(Base):
    """Indicateurs agrégés : aucune progression ni note individuelle n'est exposée."""

    def get(self, request, pk):
        from spiritualite.models import GroupeLecture, InscriptionPlan, JourLu, MessageGroupeLecture
        p = get_object_or_404(self.plans(), pk=pk)
        total = p.jours.count()
        inscriptions = InscriptionPlan.objects.filter(plan=p, active=True)
        lus = (JourLu.objects.filter(inscription__in=inscriptions).values("inscription")
               .annotate(n=Count("id")))
        termines = sum(1 for x in lus if total and x["n"] >= total)
        actifs_7j = JourLu.objects.filter(inscription__in=inscriptions,
                                          lu_le__gte=timezone.now() - timedelta(days=7)).values("inscription").distinct().count()
        par_jour = dict(JourLu.objects.filter(inscription__in=inscriptions).values_list("numero").annotate(n=Count("id")))
        return Response({"inscrits": inscriptions.count(), "actifs_7_jours": actifs_7j, "termines": termines,
                         "groupes": GroupeLecture.objects.filter(plan=p, archive=False).count(),
                         "messages": MessageGroupeLecture.objects.filter(groupe__plan=p).count(),
                         "lectures_par_jour": [{"numero": n, "lectures": par_jour.get(n, 0)} for n in range(1, total + 1)]})


# ---- Salons de prière -------------------------------------------------------------------------------------
class SalonSerializer(serializers.Serializer):
    titre = serializers.CharField(max_length=160)
    sujets = serializers.CharField(required=False, allow_blank=True, default="")
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), allow_null=True, required=False, default=None)
    visibilite = serializers.ChoiceField(choices=SalonPriere.Visibilite.choices, default=SalonPriere.Visibilite.TOUS)
    debut = serializers.DateTimeField()
    duree_minutes = serializers.IntegerField(min_value=15, max_value=480, default=60)
    lien_audio = serializers.URLField(required=False, allow_blank=True, default="")
    mode = serializers.ChoiceField(choices=SalonPriere.Mode.choices, default=SalonPriere.Mode.EXTERNE)
    video = serializers.BooleanField(default=False)
    partage_ecran = serializers.BooleanField(default=False)
    parole_libre = serializers.BooleanField(default=True)
    capacite = serializers.IntegerField(min_value=2, max_value=500, default=100)
    annonce = serializers.BooleanField(default=False)
    moderateurs = serializers.ListField(child=serializers.IntegerField(), required=False, default=list, max_length=10)
    moderateurs_fideles = serializers.ListField(child=serializers.IntegerField(), required=False, default=list,
                                                max_length=10, help_text="Fiches fidèles (sélecteur de la console)")
    repetition_semaines = serializers.IntegerField(min_value=0, max_value=12, default=0)

    def validate_lien_audio(self, v):
        if v and not v.startswith("https://"):
            raise serializers.ValidationError("Lien https attendu.")
        return v

    def validate(self, data):
        if data["mode"] == SalonPriere.Mode.EXTERNE and not data.get("lien_audio"):
            raise serializers.ValidationError({"lien_audio": "Lien https attendu (ou salle intégrée)."})
        if data["visibilite"] in (SalonPriere.Visibilite.GROUPE, SalonPriere.Visibilite.PRIVE):
            raise serializers.ValidationError({"visibilite": "La console programme des salons publics ou d'assemblée."})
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
            "mode": s.mode, "statut": s.statut, "annonce": s.annonce, "video": s.video, "capacite": s.capacite,
            "organisateur": (s.organisateur.get_full_name() or s.organisateur.username).strip() if s.organisateur_id else None,
            "connectes": getattr(s, "nb_connectes", None),
            "droits": {a: _peut(g, "evenements", a, s.eglise_id) for a in ("update", "delete")},
            "acces": _acces(request, s)}


def _acces(request, s):
    """Entrée dans la salle depuis la console (par le portail, sous l'identité de l'utilisateur, visible de tous) :
    animateurs, ou salons non privés. Un salon privé n'est jamais ouvert à la supervision : métadonnées seulement."""
    if s.mode != SalonPriere.Mode.INTEGRE or s.annule or s.statut == SalonPriere.Statut.TERMINE:
        return {"rejoindre": False, "animateur": False, "url": None}
    animateur = s.est_animateur(request.user)
    invite = s.inscriptions.filter(user=request.user, exclu=False, statut__in=["inscrit", "accepte"]).exists()
    ok = animateur or invite or s.visibilite != SalonPriere.Visibilite.PRIVE
    return {"rejoindre": ok, "animateur": animateur, "url": f"/portail/espace/salons/{s.pk}" if ok else None}


class SalonsBase(ConsoleAPIView):
    required_permission = "evenements.view"

    def visibles(self):
        scope = self.request.grants.eglises_for("evenements.view")
        qs = SalonPriere.objects.select_related("eglise", "organisateur").prefetch_related("moderateurs")
        # Salons privés et de groupe organisés par les membres : supervision au niveau national seulement
        qs = qs if scope is None else qs.filter(Q(eglise__isnull=True) | Q(eglise_id__in=scope)).exclude(
            visibilite__in=[SalonPriere.Visibilite.PRIVE, SalonPriere.Visibilite.GROUPE])
        return qs.annotate(nb_connectes=Count("inscriptions", filter=Q(inscriptions__connecte_depuis__isnull=False),
                                              distinct=True))

    def exiger(self, action, eglise_id):
        if not _peut(self.request.grants, "evenements", action, eglise_id):
            raise PermissionDenied("Action non autorisée pour ce salon.")


class SalonsView(SalonsBase):
    def get(self, request):
        qs = self.visibles().annotate(nb_inscrits=Count("inscriptions", distinct=True))
        if request.query_params.get("statut") in ("programme", "en_direct", "termine"):
            qs = qs.filter(statut=request.query_params["statut"])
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
                    lien_audio=v["lien_audio"], created_by=request.user, mode=v["mode"], video=v["video"],
                    partage_ecran=v["partage_ecran"], parole_libre=v["parole_libre"], capacite=v["capacite"],
                    annonce=v["annonce"], organisateur=request.user if v["mode"] == SalonPriere.Mode.INTEGRE else None,
                    **({"serie": premier.serie} if premier else {}))
                s.moderateurs.set(moderateurs)
                premier = premier or s
                crees.append(s)
            if v["annonce"]:
                from spiritualite.tasks import annoncer_salon
                transaction.on_commit(lambda: annoncer_salon.delay(premier.pk))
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
        if request.data.get("demarrer"):
            # Avance le début à maintenant (salle intégrée programmée) : participants prévenus une seule fois
            if s.mode != SalonPriere.Mode.INTEGRE or s.statut != SalonPriere.Statut.PROGRAMME or s.annule:
                return Response({"detail": "Seule une séance intégrée programmée peut être démarrée."}, status=400)
            if s.debut > timezone.now():
                from spiritualite.models import InscriptionSalon
                from spiritualite.salons import notifier, participants_ids
                from spiritualite.tasks import FENETRES_SALON
                s.debut = timezone.now()
                # Participants prévenus ci-dessous : aucun rappel (dont « debut ») ne doit plus partir pour cette séance
                InscriptionSalon.objects.filter(salon=s).update(rappels=[c for c, _a, _b in FENETRES_SALON], rappel_envoye=True)
                notifier(participants_ids(s) - {request.user.pk}, f"Salon de prière : {s.titre}", "La séance commence maintenant.",
                         {"type": "SALON_PRIERE", "salon_id": str(s.pk), "action": "demarrage"})
        if request.data.get("terminer") and s.mode == SalonPriere.Mode.INTEGRE:
            from spiritualite import livekit
            try:
                livekit.fermer(s.salle)
            except livekit.ServiceIndisponible as e:
                return Response({"detail": str(e)}, status=503)
            s.statut, s.termine_le = SalonPriere.Statut.TERMINE, timezone.now()
        s.save()
        tracer(request, "modification_salon_priere", s, champs=sorted(request.data.keys()))
        return Response(_salon(request, self.visibles().annotate(nb_inscrits=Count("inscriptions")).get(pk=pk)))

    def delete(self, request, pk):
        s = get_object_or_404(self.visibles(), pk=pk)
        self.exiger("delete", s.eglise_id)
        tracer(request, "suppression_salon_priere", s)
        s.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


INCIDENTS = ("moderation_exclure", "moderation_retirer", "moderation_couper_micro", "moderation_couper_camera",
             "moderation_terminer", "livekit_room_finished")


def _participants_salle(s):
    """Personnes réellement dans la salle, vues par LiveKit (micro, qualité réseau signalée par leur application).
    Repli sur les présences enregistrées par les webhooks si le serveur de salle ne répond pas."""
    from spiritualite import livekit
    from spiritualite.models import InscriptionSalon
    try:
        brut = livekit.service("ListParticipants", s.salle, {"room": s.salle}).get("participants", []) if s.salle else []
        liste = []
        for p in brut:
            try:
                meta = json.loads(p.get("metadata") or "{}")
            except ValueError:
                meta = {}
            micro = next((t for t in p.get("tracks", []) if str(t.get("source", "")).upper() == "MICROPHONE"), None)
            attributs = p.get("attributes") or {}
            liste.append({"nom": p.get("name") or "Participant", "role": meta.get("role", "participant"),
                          "micro": "ouvert" if micro and not micro.get("muted") else "coupe",
                          "main_levee": attributs.get("main") == "1", "qualite": attributs.get("q") or None,
                          "depuis": int(p["joined_at"]) if str(p.get("joined_at", "")).isdigit() else None})
        return liste, True
    except livekit.ServiceIndisponible:
        nom = lambda u: (u.get_full_name() or u.username).strip()  # noqa: E731
        return [{"nom": nom(i.user), "role": "participant", "micro": None, "main_levee": False, "qualite": None,
                 "depuis": int(i.connecte_depuis.timestamp())}
                for i in InscriptionSalon.objects.filter(salon=s, connecte_depuis__isnull=False).select_related("user")[:200]], False


class SalonsDirectView(SalonsBase):
    """Supervision temps réel des salons ouverts ou en direct du périmètre. Lecture seule : la supervision n'entre
    jamais dans une salle et ne voit aucun contenu (ni audio, ni discussion) ; seulement présences et incidents."""

    def get(self, request):
        maintenant = timezone.now()
        qs = (self.visibles().filter(mode=SalonPriere.Mode.INTEGRE, annule=False, debut__gte=maintenant - timedelta(hours=8),
                                     debut__lte=maintenant + timedelta(minutes=15))
              .exclude(statut=SalonPriere.Statut.TERMINE).annotate(nb_inscrits=Count("inscriptions", distinct=True))
              .order_by("debut"))
        rangs = {"lost": 0, "poor": 1, "good": 2, "excellent": 3}
        salons = []
        for s in qs[:30]:
            if s.statut != SalonPriere.Statut.EN_DIRECT and s.fin < maintenant:
                continue
            participants, temps_reel = _participants_salle(s) if s.statut == SalonPriere.Statut.EN_DIRECT else ([], True)
            qualites = [p["qualite"] for p in participants if p["qualite"] in rangs]
            nom = lambda u: (u.get_full_name() or u.username).strip() if u else None  # noqa: E731
            incidents = [{"type": e.type, "acteur": nom(e.acteur), "cible": nom(e.cible), "date": e.created_at}
                         for e in s.evenements.filter(type__in=INCIDENTS, created_at__gte=maintenant - timedelta(hours=8))
                         .select_related("acteur", "cible").order_by("-created_at")[:5]]
            # Salons privés ou de groupe : chiffres agrégés seulement (aucun nom), sauf pour leurs animateurs
            masque = s.visibilite in (SalonPriere.Visibilite.PRIVE, SalonPriere.Visibilite.GROUPE) and not s.est_animateur(request.user)
            salons.append(_salon(request, s) | {
                "participants_masques": masque,
                "demarre_le": s.demarre_le, "fin": s.fin,
                "duree_secondes": int((maintenant - (s.demarre_le or s.debut)).total_seconds()) if s.statut == SalonPriere.Statut.EN_DIRECT else 0,
                "participants": participants, "temps_reel": temps_reel, "connectes": len(participants) if temps_reel else s.nb_connectes,
                "micros_ouverts": sum(1 for p in participants if p["micro"] == "ouvert"),
                "mains_levees": sum(1 for p in participants if p["main_levee"]),
                "qualite": min(qualites, key=rangs.get) if qualites else None,
                "incidents": [] if masque else incidents,
            })
            if masque:
                salons[-1]["participants"] = []
        return Response({"salons": salons, "maintenant": maintenant})


class SalonJournalView(SalonsBase):
    """Journal du salon (modération, délégations de lecture, démarrage, fin) pour la supervision."""

    def get(self, request, pk):
        s = get_object_or_404(self.visibles(), pk=pk)
        nom = lambda u: (u.get_full_name() or u.username).strip() if u else None  # noqa: E731
        return Response([{"type": e.type, "acteur": nom(e.acteur), "cible": nom(e.cible), "date": e.created_at}
                         for e in s.evenements.exclude(type="jeton").select_related("acteur", "cible")[:300]])


class SalonsStatistiquesView(SalonsBase):
    """Indicateurs agrégés des 30 derniers jours (aucune donnée individuelle)."""

    def get(self, request):
        from django.db.models import Avg, Sum

        from spiritualite import livekit
        from spiritualite.models import InscriptionSalon
        depuis = timezone.now() - timedelta(days=30)
        qs = self.visibles().filter(debut__gte=depuis)
        presences = InscriptionSalon.objects.filter(salon__in=qs, present_le__isnull=False)
        return Response({
            "salons": qs.count(), "integres": qs.filter(mode=SalonPriere.Mode.INTEGRE).count(),
            "en_direct": self.visibles().filter(statut=SalonPriere.Statut.EN_DIRECT).count(),
            "annules": qs.filter(annule=True).count(),
            "participants_uniques": presences.values("user").distinct().count(),
            "presence_moyenne_minutes": round((presences.aggregate(m=Avg("duree_presence"))["m"] or 0) / 60, 1),
            "heures_de_priere": round((presences.aggregate(t=Sum("duree_presence"))["t"] or 0) / 3600, 1),
            "salle_integree_configuree": livekit.configure(),
        })

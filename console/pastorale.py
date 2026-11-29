"""Pastorale dans la console : modération des prières et parcours Eden (fiançailles, mariages).

Données sensibles : droits « pastorale.* » uniquement (un rôle technique n'y a pas accès), cloisonnés
par l'assemblée des personnes concernées. L'auteur d'une prière anonyme n'est jamais affiché."""
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from eden.models import Fiancailles, Mariage
from fidele.models import Fidele, PrayerCategory, PrayerComment, PrayerRequest

from .listes import ConsolePagination, ordonner, tracer
from .views import ConsoleAPIView


def _nom(u):
    return (u.get_full_name() or u.username).strip() if u else None


def _fidele(f):
    return {"id": f.pk, "name": _nom(f.user), "eglise": f.eglise.name if f.eglise_id else None} if f else None


class PastoraleBase(ConsoleAPIView):
    required_permission = "pastorale.view"

    def peut(self, action, eglise_id):
        g = self.request.grants
        return g.has(f"pastorale.{action}", eglise_id) if eglise_id else g.is_national(f"pastorale.{action}")

    def exiger(self, action, eglise_id):
        if not self.peut(action, eglise_id):
            raise PermissionDenied("Action pastorale non autorisée pour cette assemblée.")


# ---- Prières ----------------------------------------------------------------------------------------
class ModerationSerializer(serializers.Serializer):
    masque = serializers.BooleanField()
    motif = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")

    def validate(self, data):
        if data["masque"] and len(data["motif"].strip()) < 3:
            raise serializers.ValidationError({"motif": "Indiquez le motif du masquage."})
        return data


def _moderer(obj, data, user):
    obj.masque = data["masque"]
    obj.masque_motif = data["motif"].strip() if data["masque"] else ""
    obj.masque_par = user if data["masque"] else None
    obj.masque_le = timezone.now() if data["masque"] else None
    obj.save(update_fields=["masque", "masque_motif", "masque_par", "masque_le"])


def _priere(p, detail=False):
    data = {"id": p.pk, "titre": p.title, "type": p.get_prayer_type_display(), "categorie": p.category.name
            if p.category_id else None, "anonyme": p.is_anonymous, "prive": p.prive,
            "auteur": None if p.is_anonymous else _nom(p.user),
            "eglise": p.user.fidele.eglise.name if getattr(p.user, "fidele", None) and p.user.fidele.eglise_id else None,
            "date": p.created_at, "commentaires": getattr(p, "nb_commentaires", None),
            "soutiens": getattr(p, "nb_soutiens", None), "audio": bool(p.audio_note),
            "masque": p.masque, "masque_motif": p.masque_motif, "masque_par": _nom(p.masque_par),
            "exaucee": p.exaucee}
    if detail:
        data["contenu"] = p.content
        data["temoignage"] = p.temoignage
        data["fil"] = [{"id": c.pk, "auteur": _nom(c.user), "contenu": c.content, "date": c.created_at,
                        "masque": c.masque, "masque_motif": c.masque_motif}
                       for c in p.comments.select_related("user").order_by("created_at")]
    return data


class PrieresBase(PastoraleBase):
    def visibles(self):
        return self.request.grants.filter(PrayerRequest.objects.all(), "pastorale.view", "user__fidele__eglise")

    def eglise_de(self, priere):
        f = getattr(priere.user, "fidele", None)
        return f.eglise_id if f else None


class PrieresListeView(PrieresBase):
    def get(self, request):
        p = request.query_params
        qs = self.visibles().select_related("user__fidele__eglise", "category", "masque_par").annotate(
            nb_commentaires=Count("comments", distinct=True), nb_soutiens=Count("likes", distinct=True))
        if p.get("q"):
            qs = qs.filter(Q(title__icontains=p["q"]) | Q(content__icontains=p["q"]))
        if p.get("type") in dict(PrayerRequest.TYPE_CHOICES):
            qs = qs.filter(prayer_type=p["type"])
        if (p.get("categorie") or "").isdigit():
            qs = qs.filter(category_id=int(p["categorie"]))
        if p.get("masque") in ("0", "1"):
            qs = qs.filter(masque=p["masque"] == "1")
        if p.get("prive") in ("0", "1"):
            qs = qs.filter(prive=p["prive"] == "1")
        if p.get("signalement") == "1":  # commentaires masqués à revoir
            qs = qs.filter(comments__masque=True).distinct()
        qs = ordonner(qs, request, {"date": ("created_at",), "commentaires": ("nb_commentaires",),
                                    "soutiens": ("nb_soutiens",)}, "-date")
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        resp = pagination.get_paginated_response([_priere(x) for x in page])
        resp.data["types"] = [{"id": k, "name": v} for k, v in PrayerRequest.TYPE_CHOICES]
        resp.data["categories"] = [{"id": c.pk, "name": c.name} for c in PrayerCategory.objects.order_by("name")]
        return resp


class PriereDetailView(PrieresBase):
    def get(self, request, pk):
        priere = get_object_or_404(self.visibles().select_related("user__fidele", "category", "masque_par"), pk=pk)
        data = _priere(priere, detail=True)
        data["droits"] = {"moderer": self.peut("manage", self.eglise_de(priere))}
        return Response(data)

    def patch(self, request, pk):
        """Masquer / rétablir une demande (réversible, motif obligatoire pour masquer)."""
        priere = get_object_or_404(self.visibles().select_related("user__fidele"), pk=pk)
        self.exiger("manage", self.eglise_de(priere))
        ser = ModerationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        _moderer(priere, ser.validated_data, request.user)
        tracer(request, "moderation_priere", priere, masque=priere.masque)
        return self.get(request, pk)


class CommentaireModerationView(PrieresBase):
    def patch(self, request, pk, commentaire):
        priere = get_object_or_404(self.visibles().select_related("user__fidele"), pk=pk)
        self.exiger("manage", self.eglise_de(priere))
        c = get_object_or_404(PrayerComment, pk=commentaire, prayer=priere)
        ser = ModerationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        _moderer(c, ser.validated_data, request.user)
        tracer(request, "moderation_commentaire", c, masque=c.masque)
        return Response({"id": c.pk, "masque": c.masque, "masque_motif": c.masque_motif})


# ---- Eden : fiançailles et mariages ------------------------------------------------------------------
STATUTS_FIANCAILLES = ["En cours", "Terminé", "Suspendu", "Annulé"]


class FiancaillesSerializer(serializers.ModelSerializer):
    homme = serializers.PrimaryKeyRelatedField(queryset=Fidele.objects.all())
    femme = serializers.PrimaryKeyRelatedField(queryset=Fidele.objects.all())
    statut = serializers.ChoiceField(STATUTS_FIANCAILLES, required=False)

    class Meta:
        model = Fiancailles
        fields = ["homme", "femme", "date_demande", "date_ceremonie", "lieu_ceremonie", "sessions_conseil",
                  "sessions_terminees", "statut"]

    def validate(self, data):
        homme = data.get("homme", getattr(self.instance, "homme", None))
        femme = data.get("femme", getattr(self.instance, "femme", None))
        if homme and femme and homme.pk == femme.pk:
            raise serializers.ValidationError({"femme": "Deux personnes différentes sont attendues."})
        prevues = data.get("sessions_conseil", getattr(self.instance, "sessions_conseil", 3))
        faites = data.get("sessions_terminees", getattr(self.instance, "sessions_terminees", 0))
        if faites > prevues:
            raise serializers.ValidationError({"sessions_terminees": "Plus de sessions faites que prévues."})
        debut = data.get("date_demande", getattr(self.instance, "date_demande", None))
        ceremonie = data.get("date_ceremonie", getattr(self.instance, "date_ceremonie", None))
        if debut and ceremonie and ceremonie < debut:
            raise serializers.ValidationError({"date_ceremonie": "La cérémonie suit la demande."})
        return data


def _fiancailles(f, grants_peut):
    return {"id": f.pk, "homme": _fidele(f.homme), "femme": _fidele(f.femme), "date_demande": f.date_demande,
            "date_ceremonie": f.date_ceremonie, "lieu_ceremonie": f.lieu_ceremonie,
            "conseiller": _nom(f.conseiller), "sessions_conseil": f.sessions_conseil,
            "sessions_terminees": f.sessions_terminees, "statut": f.statut,
            "modifiable": grants_peut(f)}


class EdenBase(PastoraleBase):
    def fiancailles(self):
        scope = self.request.grants.eglises_for("pastorale.view")
        qs = Fiancailles.objects.select_related("homme__user", "homme__eglise", "femme__user", "femme__eglise",
                                                "conseiller")
        return qs if scope is None else qs.filter(Q(homme__eglise__in=scope) | Q(femme__eglise__in=scope))

    def mariages(self):
        scope = self.request.grants.eglises_for("pastorale.view")
        qs = Mariage.objects.select_related("officiant").prefetch_related("couple__user", "couple__eglise")
        return qs if scope is None else qs.filter(couple__eglise__in=scope).distinct()

    def peut_couple(self, action, *fideles):
        """Gestion autorisée si l'utilisateur a le droit sur l'assemblée d'au moins un des conjoints."""
        return any(self.peut(action, f.eglise_id) for f in fideles if f is not None)

    def fidele_visible(self, f):
        return self.request.grants.filter(Fidele.objects.filter(pk=f.pk), "fideles.view").exists() or \
            self.request.grants.filter(Fidele.objects.filter(pk=f.pk), "pastorale.view").exists()


class FiancaillesListeView(EdenBase):
    def get(self, request):
        qs = self.fiancailles()
        if request.query_params.get("statut") in STATUTS_FIANCAILLES:
            qs = qs.filter(statut=request.query_params["statut"])
        qs = ordonner(qs, request, {"date_ceremonie": ("date_ceremonie",), "date_demande": ("date_demande",)},
                      "date_ceremonie")
        peut = lambda f: self.peut_couple("update", f.homme, f.femme)  # noqa: E731
        return Response({"statuts": STATUTS_FIANCAILLES, "results": [_fiancailles(f, peut) for f in qs[:500]],
                         "creer": request.grants.has("pastorale.create")})

    def post(self, request):
        ser = FiancaillesSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        homme, femme = ser.validated_data["homme"], ser.validated_data["femme"]
        if not (self.fidele_visible(homme) and self.fidele_visible(femme)):
            return Response({"detail": "Les deux fiancés doivent être dans votre périmètre."}, status=400)
        if not self.peut_couple("create", homme, femme):
            raise PermissionDenied("Création non autorisée pour ces assemblées.")
        f = ser.save(conseiller=request.user)
        tracer(request, "creation_fiancailles", f)
        return Response(_fiancailles(f, lambda x: True), status=status.HTTP_201_CREATED)


class FiancaillesDetailView(EdenBase):
    def patch(self, request, pk):
        f = get_object_or_404(self.fiancailles(), pk=pk)
        if not self.peut_couple("update", f.homme, f.femme):
            raise PermissionDenied("Modification non autorisée.")
        data = {k: v for k, v in request.data.items() if k not in ("homme", "femme")}  # couple non modifiable
        ser = FiancaillesSerializer(f, data=data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        tracer(request, "modification_fiancailles", f, champs=sorted(ser.validated_data))
        return Response(_fiancailles(f, lambda x: True))


class MariagesListeView(EdenBase):
    def get(self, request):
        qs = ordonner(self.mariages(), request, {"date_mariage": ("date_mariage",)}, "-date_mariage")
        return Response({"results": [{
            "id": m.pk, "couple": [_fidele(f) for f in m.couple.all()], "date_mariage": m.date_mariage,
            "lieu_mariage": m.lieu_mariage, "officiant": _nom(m.officiant), "numero_acte": m.numero_acte,
            "temoins": m.temoins.count(), "notes": m.notes} for m in qs[:500]]})


# ---- Signalements de besoins (ex-ancienne interface « problèmes ») ---------------------------------------------
# Décès, maladie, voyage, aide sociale, conseil : signalés depuis l'application, traités par la pastorale
# (accès confidentiel, droit pastorale.*). Mêmes règles que l'ancien back-office : assignation à un fidèle actif de
# l'assemblée, date de résolution posée au passage à « Résolu », historique dans ProblemAction.
from fidele.models import ProblemAction, ProblemCategory, ProblemReport  # noqa: E402

OUVERTS = (ProblemReport.Status.OPEN, ProblemReport.Status.IN_PROGRESS, ProblemReport.Status.ON_HOLD)


def _besoin(b, detail=False):
    data = {"id": b.pk, "titre": b.title, "categorie": b.category.name if b.category_id else None,
            "gravite": b.severity, "gravite_label": b.get_severity_display(),
            "statut": b.status, "statut_label": b.get_status_display(),
            "eglise": b.eglise.name if b.eglise_id else None, "auteur": _fidele(b.reporter),
            "assigne": _fidele(b.assignee) if b.assignee_id else None,
            "echeance": b.due_date, "en_retard": b.is_overdue, "date": b.created_at, "resolu_le": b.resolved_at}
    if detail:
        data["description"] = b.description
        data["notes"] = b.resolution_notes or ""
        data["historique"] = [
            {"id": a.pk, "type": a.type, "type_label": a.get_type_display(), "auteur": _fidele(a.author),
             "message": a.message, "meta": a.meta, "date": a.created_at}
            for a in b.actions.select_related("author__user").order_by("-created_at")[:50]]
    return data


class BesoinSerializer(serializers.Serializer):
    statut = serializers.ChoiceField(choices=ProblemReport.Status.choices, required=False)
    notes = serializers.CharField(max_length=4000, required=False, allow_blank=True)
    assigne = serializers.IntegerField(required=False, allow_null=True)
    echeance = serializers.DateField(required=False, allow_null=True)
    commentaire = serializers.CharField(max_length=2000, required=False, allow_blank=True)


class BesoinsBase(PastoraleBase):
    def visibles(self):
        return self.request.grants.filter(ProblemReport.objects.filter(is_deleted=False), "pastorale.view", "eglise")


class BesoinsListeView(BesoinsBase):
    def get(self, request):
        p = request.query_params
        base = self.visibles()
        qs = base.select_related("eglise", "category", "reporter__user", "reporter__eglise", "assignee__user",
                                 "assignee__eglise")
        if p.get("q"):
            qs = qs.filter(Q(title__icontains=p["q"]) | Q(description__icontains=p["q"]))
        if p.get("statut") == "ouverts":
            qs = qs.filter(status__in=OUVERTS)
        elif p.get("statut") in ProblemReport.Status.values:
            qs = qs.filter(status=p["statut"])
        if p.get("gravite") in ProblemReport.Severity.values:
            qs = qs.filter(severity=p["gravite"])
        if (p.get("categorie") or "").isdigit():
            qs = qs.filter(category_id=int(p["categorie"]))
        if p.get("retard") == "1":
            qs = qs.filter(status__in=OUVERTS, due_date__lt=timezone.localdate())
        if p.get("assigne") == "moi":
            qs = qs.filter(assignee__user=request.user)
        elif p.get("assigne") == "aucun":
            qs = qs.filter(assignee__isnull=True)
        qs = ordonner(qs, request, {"date": ("created_at",), "echeance": ("due_date",), "gravite": ("severity",)},
                      "-date")
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        resp = pagination.get_paginated_response([_besoin(x) for x in page])
        resp.data["compteurs"] = {
            "ouverts": base.filter(status__in=OUVERTS).count(),
            "en_retard": base.filter(status__in=OUVERTS, due_date__lt=timezone.localdate()).count(),
            "critiques": base.filter(status__in=OUVERTS, severity=ProblemReport.Severity.CRITICAL).count(),
            "non_assignes": base.filter(status__in=OUVERTS, assignee__isnull=True).count(),
        }
        resp.data["statuts"] = [{"id": k, "name": v} for k, v in ProblemReport.Status.choices]
        resp.data["gravites"] = [{"id": k, "name": v} for k, v in ProblemReport.Severity.choices]
        resp.data["categories"] = [{"id": c.pk, "name": c.name}
                                   for c in ProblemCategory.objects.filter(is_active=True).order_by("name")]
        return resp


class BesoinDetailView(BesoinsBase):
    def objet(self, pk):
        return get_object_or_404(self.visibles().select_related(
            "eglise", "category", "reporter__user", "reporter__eglise", "assignee__user", "assignee__eglise"), pk=pk)

    def get(self, request, pk):
        b = self.objet(pk)
        data = _besoin(b, detail=True)
        data["droits"] = {"traiter": self.peut("update", b.eglise_id)}
        return Response(data)

    def patch(self, request, pk):
        """Traitement : statut (et notes), assignation, échéance, commentaire. Chaque changement est historisé."""
        b = self.objet(pk)
        self.exiger("update", b.eglise_id)
        ser = BesoinSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        auteur = Fidele.objects.filter(user=request.user).first()
        champs = set()
        if "assigne" in d and d["assigne"] != b.assignee_id:
            cible = None
            if d["assigne"] is not None:
                cible = Fidele.objects.filter(pk=d["assigne"], eglise_id=b.eglise_id, user__is_active=True).first()
                if cible is None:
                    raise serializers.ValidationError({"assigne": "Choisissez un fidèle actif de cette assemblée."})
            ProblemAction.objects.create(problem=b, author=auteur, type=ProblemAction.Type.ASSIGN,
                                         meta={"old": b.assignee_id, "new": cible.pk if cible else None})
            b.assignee = cible
            champs.add("assignee")
        if "echeance" in d and d["echeance"] != b.due_date:
            b.due_date = d["echeance"]
            champs.add("due_date")
        if "notes" in d:
            b.resolution_notes = d["notes"].strip() or None
            champs.add("resolution_notes")
        if "statut" in d and d["statut"] != b.status:
            ProblemAction.objects.create(problem=b, author=auteur, type=ProblemAction.Type.STATUS,
                                         meta={"old": b.status, "new": d["statut"]})
            b.status = d["statut"]
            b.resolved_at = timezone.now() if b.status == ProblemReport.Status.RESOLVED else None
            champs |= {"status", "resolved_at"}
        if (d.get("commentaire") or "").strip():
            ProblemAction.objects.create(problem=b, author=auteur, type=ProblemAction.Type.COMMENT,
                                         message=d["commentaire"].strip())
        if champs:
            b.save(update_fields=[*champs, "updated_at"])
        tracer(request, "traitement_besoin", b, statut=b.status)
        return self.get(request, pk)

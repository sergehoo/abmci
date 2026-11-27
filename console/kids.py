"""Formation → Alliance Kids (`formation.*`) : contenus pour enfants (rédaction `formation.update`, validation
`formation.manage`) et statistiques agrégées. Aucune donnée personnelle d'enfant n'est exposée en console."""
from datetime import timedelta

from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from abmci.services.acces import nom
from kids.models import TRANCHES, TYPES, Activite, Contenu, Enfant, tranche_pour
from mediatheque.api import id_youtube
from quiz.livres import LIVRES

from .listes import ConsolePagination, tracer
from .views import ConsoleAPIView


class Base(ConsoleAPIView):
    required_permission = "formation.view"
    parser_classes = [JSONParser, MultiPartParser, FormParser]


class ContenuSerializer(serializers.ModelSerializer):
    tranches = serializers.ListField(child=serializers.ChoiceField(choices=[t for t, _ in TRANCHES]), required=False)
    youtube = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = Contenu
        fields = ["titre", "type", "tranches", "resume", "texte", "youtube", "fichier", "image", "jeu", "livre", "chapitre",
                  "verset_debut", "verset_fin", "duree_minutes"]

    def to_internal_value(self, data):
        # Multipart : les tranches arrivent en liste répétée ou séparées par des virgules
        if hasattr(data, "getlist"):
            data = data.copy()
            tranches = data.getlist("tranches")
            if len(tranches) == 1 and "," in tranches[0]:
                data.setlist("tranches", tranches[0].split(","))
        return super().to_internal_value(data)

    def validate(self, data):
        if "youtube" in data:
            valeur = data.pop("youtube")
            data["youtube_id"] = id_youtube(valeur)
            if valeur and not data["youtube_id"]:
                raise serializers.ValidationError({"youtube": "Adresse ou identifiant YouTube invalide."})
        type_ = data.get("type", getattr(self.instance, "type", ""))
        get = lambda k: data.get(k, getattr(self.instance, k, None))  # noqa: E731
        if type_ == "video" and not get("youtube_id"):
            raise serializers.ValidationError({"youtube": "Indiquez la vidéo YouTube (lecture sans cookie)."})
        if type_ == "histoire" and not (get("texte") or "").strip():
            raise serializers.ValidationError({"texte": "Rédigez l'histoire."})
        if type_ == "chant" and not ((get("texte") or "").strip() or get("fichier") or get("youtube_id")):
            raise serializers.ValidationError({"texte": "Paroles, fichier audio ou vidéo attendus."})
        if type_ == "jeu":
            jeu = get("jeu")
            if jeu not in Contenu.Jeu.values:
                raise serializers.ValidationError({"jeu": "Choisissez le type de jeu."})
            if jeu == Contenu.Jeu.VERSET and (len((get("texte") or "").split()) < 3 or not get("livre") or not get("chapitre")):
                raise serializers.ValidationError({"texte": "Saisissez le verset (3 mots au moins) et sa référence."})
        return data


def _contenu(request, c):
    def url(f):
        try:
            return request.build_absolute_uri(f.url) if f else None
        except ValueError:
            return None
    return {"id": c.pk, "titre": c.titre, "type": c.type, "type_label": c.get_type_display(), "tranches": c.tranches,
            "resume": c.resume, "texte": c.texte, "youtube_id": c.youtube_id, "audio": url(c.fichier), "image": url(c.image),
            "jeu": c.jeu, "reference": c.reference, "livre": c.livre, "chapitre": c.chapitre, "verset_debut": c.verset_debut,
            "verset_fin": c.verset_fin, "duree_minutes": c.duree_minutes, "statut": c.statut, "statut_label": c.get_statut_display(),
            "auteur": nom(c.auteur), "valide_par": nom(c.valide_par), "vues": getattr(c, "vues", None)}


class ContenusView(Base):
    def get(self, request):
        qs = Contenu.objects.select_related("auteur", "valide_par").annotate(vues=Count("activites"))
        p = request.query_params
        if p.get("statut") in Contenu.Statut.values:
            qs = qs.filter(statut=p["statut"])
        if p.get("type") in dict(TYPES):
            qs = qs.filter(type=p["type"])
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs.order_by("-created_at"), request, view=self)
        resp = pagination.get_paginated_response([_contenu(request, c) for c in page])
        resp.data.update({"compteurs": dict(Contenu.objects.values_list("statut").annotate(n=Count("id"))),
                          "types": [{"code": c, "label": lbl} for c, lbl in TYPES],
                          "tranches": [{"code": c, "label": lbl} for c, lbl in TRANCHES], "livres": LIVRES,
                          "droits": {"update": request.grants.has("formation.update"), "manage": request.grants.has("formation.manage")}})
        return resp

    def post(self, request):
        if not request.grants.has("formation.update"):
            raise PermissionDenied("Rédaction réservée à l'équipe formation.")
        ser = ContenuSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        c = ser.save(auteur=request.user)
        tracer(request, "creation_contenu_kids", c)
        return Response(_contenu(request, c), status=status.HTTP_201_CREATED)


class ContenuView(Base):
    def patch(self, request, pk):
        if not request.grants.has("formation.update"):
            raise PermissionDenied("Rédaction réservée à l'équipe formation.")
        c = get_object_or_404(Contenu, pk=pk)
        ser = ContenuSerializer(c, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save(statut=Contenu.Statut.PROPOSE, valide_par=None, valide_le=None)  # toute modification est relue
        tracer(request, "modification_contenu_kids", c)
        return Response(_contenu(request, c))

    def post(self, request, pk):
        if not request.grants.has("formation.manage"):
            raise PermissionDenied("Validation réservée aux responsables (formation.manage).")
        c = get_object_or_404(Contenu, pk=pk)
        action = request.data.get("action")
        if action == "valider":
            c.statut, c.valide_par, c.valide_le = Contenu.Statut.VALIDE, request.user, timezone.now()
        elif action == "retirer":
            c.statut = Contenu.Statut.RETIRE
        else:
            return Response({"action": ["valider ou retirer."]}, status=400)
        c.save()
        tracer(request, f"contenu_kids_{action}", c)
        return Response(_contenu(request, c))


class StatistiquesView(Base):
    """Agrégats anonymes : profils par tranche, temps et activités par type sur 30 jours."""

    def get(self, request):
        depuis = timezone.now() - timedelta(days=30)
        tranches = {}
        for annee in Enfant.objects.values_list("annee_naissance", flat=True):
            t = tranche_pour(annee)
            tranches[t] = tranches.get(t, 0) + 1
        par_type = Activite.objects.filter(created_at__gte=depuis).values("type").annotate(n=Count("id"), s=Sum("duree_secondes"))
        return Response({"profils": sum(tranches.values()), "par_tranche": tranches,
                         "familles": Enfant.objects.values("parent").distinct().count(),
                         "activites": [{"type": dict(TYPES)[r["type"]], "activites": r["n"], "minutes": (r["s"] or 0) // 60} for r in par_type]})

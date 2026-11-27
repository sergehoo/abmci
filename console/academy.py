"""Formation → Alliance Academy (`formation.*`) : mise en ligne d'un parcours du catalogue, formateurs,
publication, statistiques. Les contenus se gèrent via l'API de gestion (`academy/gestion/…`), commune à
l'espace formateur du portail."""
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from academy.models import Cours, Inscription
from abmci.services.acces import nom
from fidele.models import Eglise, Fidele
from formation.models import Formation

from .listes import tracer
from .views import ConsoleAPIView


def _peut(g, action, eglise_id):
    return g.has(f"formation.{action}", eglise_id) if eglise_id else g.is_national(f"formation.{action}")


class Base(ConsoleAPIView):
    required_permission = "formation.view"

    def cours(self):
        scope = self.request.grants.eglises_for("formation.view")
        qs = (Cours.objects.select_related("formation", "eglise").prefetch_related("formateurs")
              .annotate(inscrits=Count("inscriptions", filter=~Q(inscriptions__statut="abandonnee"), distinct=True),
                        certifies=Count("inscriptions__certificat", distinct=True),
                        nb_chapitres=Count("chapitres", distinct=True),
                        nb_ressources=Count("chapitres__ressources", distinct=True)))
        return qs if scope is None else qs.filter(Q(eglise__isnull=True) | Q(eglise_id__in=scope))

    def exiger(self, action, eglise_id):
        if not _peut(self.request.grants, action, eglise_id):
            raise PermissionDenied("Action réservée aux responsables de la formation (nationale pour un cours national).")


def _cours(request, c):
    return {"id": c.pk, "formation": {"id": c.formation_id, "nom": c.formation.nom, "slug": c.formation.slug,
                                      "theme": c.formation.get_theme_display()},
            "resume": c.resume, "niveau": c.niveau, "niveau_label": c.get_niveau_display(), "publie": c.publie,
            "ouvert_a_tous": c.ouvert_a_tous, "seuil_reussite": c.seuil_reussite,
            "eglise": {"id": c.eglise_id, "name": c.eglise.name} if c.eglise_id else None,
            "formateurs": [{"id": u.pk, "name": nom(u), "fidele": getattr(getattr(u, "fidele", None), "pk", None)}
                           for u in c.formateurs.all()],
            "inscrits": c.inscrits, "certifies": c.certifies, "chapitres": c.nb_chapitres, "ressources": c.nb_ressources,
            "droits": {"update": _peut(request.grants, "update", c.eglise_id)}}


class CoursSerializer(serializers.ModelSerializer):
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), allow_null=True, required=False)
    formateurs = serializers.ListField(child=serializers.IntegerField(), required=False, max_length=10,
                                       help_text="Fidèles (identifiants) formateurs du cours")

    class Meta:
        model = Cours
        fields = ["formation", "resume", "niveau", "eglise", "ouvert_a_tous", "publie", "seuil_reussite", "formateurs", "image"]
        extra_kwargs = {"formation": {"queryset": Formation.objects.filter(actif=True)}}


class CoursListeView(Base):
    def get(self, request):
        cours = [_cours(request, c) for c in self.cours().order_by("formation__nom")]
        en_ligne = Cours.objects.values_list("formation_id", flat=True)
        return Response({"cours": cours,
                         "formations_disponibles": [{"id": f.pk, "nom": f.nom} for f in
                                                    Formation.objects.filter(actif=True).exclude(pk__in=en_ligne).order_by("nom")],
                         "droits": {"create": request.grants.has("formation.create"),
                                    "national": request.grants.is_national("formation.create")}})

    def post(self, request):
        ser = CoursSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        eglise = ser.validated_data.get("eglise")
        self.exiger("create", eglise.pk if eglise else None)
        fideles = ser.validated_data.pop("formateurs", [])
        c = ser.save()
        self.formateurs(c, fideles)
        tracer(request, "creation_cours_academy", c)
        return Response(_cours(request, self.cours().get(pk=c.pk)), status=status.HTTP_201_CREATED)

    def formateurs(self, c, fideles):
        users = (self.request.grants.filter(Fidele.objects.filter(pk__in=fideles, user__isnull=False), "fideles.view")
                 .values_list("user_id", flat=True))
        c.formateurs.set(list(users))


class CoursView(CoursListeView):
    def get(self, request, pk):
        c = get_object_or_404(self.cours(), pk=pk)
        par_statut = dict(Inscription.objects.filter(cours=c).values_list("statut").annotate(n=Count("id")))
        return Response({**_cours(request, c), "inscriptions": par_statut,
                         "duree_minutes": c.chapitres.aggregate(t=Sum("ressources__duree_minutes"))["t"] or 0})

    def patch(self, request, pk):
        c = get_object_or_404(self.cours(), pk=pk)
        self.exiger("update", c.eglise_id)
        ser = CoursSerializer(c, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        if "formation" in ser.validated_data and ser.validated_data["formation"].pk != c.formation_id:
            return Response({"formation": ["Le parcours d'un cours ne change pas."]}, status=400)
        fideles = ser.validated_data.pop("formateurs", None)
        ser.save()
        if fideles is not None:
            self.formateurs(c, fideles)
        tracer(request, "modification_cours_academy", c, champs=sorted(request.data))
        return self.get(request, pk)

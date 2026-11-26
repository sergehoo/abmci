"""API membre de la vie spirituelle (application en JWT ; portail en session via portail.membre).

Parcours (flag « parcours »), journal (flag « journal »), salons de prière (flag « salons_priere »).
Le suivi de lecture et le journal sont privés : chaque requête est limitée à l'utilisateur connecté."""
import json
from datetime import timedelta

from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rbac.services import flags_for

from .models import InscriptionPlan, InscriptionSalon, JourLu, JourPlan, NoteJournal, PlanLecture, SalonPriere

AVANT_OUVERTURE = timedelta(minutes=15)  # le lien du salon est communiqué 15 min avant le début


class Base(APIView):
    permission_classes = [IsAuthenticated]
    flag = None
    message_ferme = "Cette fonctionnalité n'est pas encore ouverte."

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if self.flag and not flags_for(request.user).get(self.flag):
            raise PermissionDenied(self.message_ferme)
        f = getattr(request.user, "fidele", None)
        self.eglise_id = f.eglise_id if f else None


# ---- Parcours spirituel -----------------------------------------------------------------------------------
class ParcoursBase(Base):
    flag = "parcours"
    message_ferme = "Le parcours spirituel n'est pas encore ouvert."

    def plans(self):
        return PlanLecture.objects.filter(publie=True).filter(Q(eglise__isnull=True) | Q(eglise_id=self.eglise_id))


def jour(j, lu=None):
    data = {"numero": j.numero, "libelle": j.libelle, "lectures": j.lectures, "meditation": j.meditation}
    if lu is not None:
        data["lu"] = lu
    return data


def suivi(inscription, total, aujourd_hui=None):
    """Progression privée : jour du calendrier, jours lus, retard."""
    aujourd_hui = aujourd_hui or timezone.localdate()
    lus = set(inscription.jours_lus.values_list("numero", flat=True))
    jour_calendrier = min(max((aujourd_hui - inscription.debut).days + 1, 1), total) if total else 0
    a_lire = next((n for n in range(1, total + 1) if n not in lus), None)
    du_jour = inscription.plan.jours.filter(numero=jour_calendrier).first() if total else None
    return {
        "debut": inscription.debut, "heure_rappel": inscription.heure_rappel.strftime("%H:%M") if inscription.heure_rappel else None,
        "total": total, "lus": len(lus), "termine": total > 0 and len(lus) >= total,
        "jour_calendrier": jour_calendrier, "prochain_a_lire": a_lire,
        "retard": max(jour_calendrier - len([n for n in lus if n <= jour_calendrier]), 0),
        "du_jour": jour(du_jour, du_jour.numero in lus) if du_jour else None,
        "jours_lus": sorted(lus),
    }


def plan_resume(p, inscrit=False):
    return {"slug": p.slug, "titre": p.titre, "description": p.description, "version": p.version,
            "jours": getattr(p, "nb_jours", None), "eglise": p.eglise.name if p.eglise_id else None, "inscrit": inscrit}


class PlansView(ParcoursBase):
    def get(self, request):
        mes = set(InscriptionPlan.objects.filter(user=request.user, active=True).values_list("plan_id", flat=True))
        qs = self.plans().select_related("eglise").annotate(nb_jours=Count("jours"))
        return Response([plan_resume(p, p.pk in mes) for p in qs])


class PlanView(ParcoursBase):
    def get(self, request, slug):
        p = get_object_or_404(self.plans().select_related("eglise").annotate(nb_jours=Count("jours")), slug=slug)
        insc = InscriptionPlan.objects.filter(user=request.user, plan=p, active=True).first()
        lus = set(insc.jours_lus.values_list("numero", flat=True)) if insc else set()
        return Response({**plan_resume(p, bool(insc)), "programme": [jour(j, j.numero in lus) for j in p.jours.all()],
                         "suivi": suivi(insc, p.nb_jours) if insc else None})


class InscriptionSerializer(serializers.Serializer):
    debut = serializers.DateField(required=False)
    heure_rappel = serializers.TimeField(required=False, allow_null=True)


class InscriptionPlanView(ParcoursBase):
    def post(self, request, slug):
        p = get_object_or_404(self.plans(), slug=slug)
        ser = InscriptionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        insc, cree = InscriptionPlan.objects.get_or_create(
            user=request.user, plan=p, defaults={"debut": v.get("debut") or timezone.localdate(),
                                                 "heure_rappel": v.get("heure_rappel")})
        if not cree:
            insc.active = True
            if "debut" in v:
                insc.debut = v["debut"]
            if "heure_rappel" in v:
                insc.heure_rappel = v["heure_rappel"]
            insc.save()
        return Response(suivi(insc, p.jours.count()), status=status.HTTP_201_CREATED if cree else 200)

    def delete(self, request, slug):
        """Se désinscrire efface la progression (données personnelles)."""
        InscriptionPlan.objects.filter(user=request.user, plan__slug=slug).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class JourLuView(ParcoursBase):
    def objet(self, request, slug, numero):
        insc = get_object_or_404(InscriptionPlan.objects.select_related("plan"), user=request.user, plan__slug=slug,
                                 active=True)
        get_object_or_404(JourPlan, plan=insc.plan, numero=numero)
        return insc

    def post(self, request, slug, numero):
        insc = self.objet(request, slug, numero)
        JourLu.objects.get_or_create(inscription=insc, numero=numero)
        return Response(suivi(insc, insc.plan.jours.count()))

    def delete(self, request, slug, numero):
        insc = self.objet(request, slug, numero)
        JourLu.objects.filter(inscription=insc, numero=numero).delete()
        return Response(suivi(insc, insc.plan.jours.count()))


class MonParcoursView(ParcoursBase):
    def get(self, request):
        qs = (InscriptionPlan.objects.filter(user=request.user, active=True, plan__publie=True)
              .select_related("plan").annotate(nb_jours=Count("plan__jours")))
        return Response([{"plan": {"slug": i.plan.slug, "titre": i.plan.titre, "version": i.plan.version},
                          **suivi(i, i.nb_jours)} for i in qs])


# ---- Journal spirituel ------------------------------------------------------------------------------------
class JournalBase(Base):
    flag = "journal"
    message_ferme = "Le journal spirituel n'est pas encore ouvert."


class NoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = NoteJournal
        fields = ["id", "titre", "texte", "references", "favori", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]
        extra_kwargs = {"texte": {"max_length": 20000}}


class Pagination(PageNumberPagination):
    page_size = 20
    max_page_size = 100
    page_size_query_param = "taille"

    def get_paginated_response(self, data):
        return Response({"count": self.page.paginator.count, "page": self.page.number,
                         "pages": self.page.paginator.num_pages, "results": data})


class JournalView(JournalBase):
    throttle_scope = "communaute-ecriture"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request):
        qs = NoteJournal.objects.filter(user=request.user)
        if request.query_params.get("favoris") == "1":
            qs = qs.filter(favori=True)
        q = (request.query_params.get("q") or "").strip()[:80]
        if q:
            qs = qs.filter(Q(titre__icontains=q) | Q(texte__icontains=q) | Q(references__icontains=q))
        pagination = Pagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        return pagination.get_paginated_response(NoteSerializer(page, many=True).data)

    def post(self, request):
        ser = NoteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ser.save(user=request.user)
        return Response(ser.data, status=status.HTTP_201_CREATED)


class NoteView(JournalBase):
    def objet(self, request, pk):
        return get_object_or_404(NoteJournal, pk=pk, user=request.user)

    def get(self, request, pk):
        return Response(NoteSerializer(self.objet(request, pk)).data)

    def patch(self, request, pk):
        ser = NoteSerializer(self.objet(request, pk), data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)

    def delete(self, request, pk):
        self.objet(request, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ExportJournalView(JournalBase):
    """Export personnel : JSON (réutilisable) ou texte (lisible) — `?export=json|texte`."""

    def get(self, request):
        notes = list(NoteJournal.objects.filter(user=request.user).order_by("created_at"))
        jour = timezone.localdate().isoformat()
        if request.query_params.get("export") == "texte":
            blocs = []
            for n in notes:
                entete = f"{timezone.localtime(n.created_at):%d/%m/%Y %H:%M}" + (f" — {n.titre}" if n.titre else "")
                blocs.append("\n".join(x for x in [entete, f"Références : {n.references}" if n.references else "",
                                                   "", n.texte] if x is not None))
            corps = (f"Journal spirituel — export du {jour}\n\n" + "\n\n" + ("\n\n" + "-" * 40 + "\n\n").join(blocs))
            resp = HttpResponse(corps, content_type="text/plain; charset=utf-8")
            resp["Content-Disposition"] = f'attachment; filename="journal-spirituel-{jour}.txt"'
        else:
            resp = HttpResponse(json.dumps(NoteSerializer(notes, many=True).data, ensure_ascii=False, indent=2,
                                           default=str), content_type="application/json; charset=utf-8")
            resp["Content-Disposition"] = f'attachment; filename="journal-spirituel-{jour}.json"'
        resp["Cache-Control"] = "no-store"
        return resp


# ---- Salons de prière -------------------------------------------------------------------------------------
class SalonsBase(Base):
    flag = "salons_priere"
    message_ferme = "Les salons de prière ne sont pas encore ouverts."

    def visibles(self):
        regles = Q(visibilite=SalonPriere.Visibilite.TOUS)
        if self.eglise_id:
            regles |= Q(visibilite=SalonPriere.Visibilite.ASSEMBLEE, eglise_id=self.eglise_id)
        return SalonPriere.objects.filter(regles, annule=False)


def salon(request, s, inscrits_ids):
    maintenant = timezone.now()
    fin = s.debut + timedelta(minutes=s.duree_minutes)
    inscrit = s.pk in inscrits_ids
    moderateur = any(m.pk == request.user.pk for m in s.moderateurs.all())
    ouvert = s.debut - AVANT_OUVERTURE <= maintenant <= fin
    return {
        "id": s.pk, "titre": s.titre, "sujets": s.sujets, "debut": s.debut, "fin": fin,
        "eglise": s.eglise.name if s.eglise_id else None, "visibilite": s.visibilite,
        "moderateurs": [(m.get_full_name() or m.username).strip() for m in s.moderateurs.all()],
        "inscrits": getattr(s, "nb_inscrits", None), "inscrit": inscrit, "en_cours": s.debut <= maintenant <= fin,
        # Lien communiqué aux inscrits (et aux modérateurs) seulement, et peu avant le début
        "lien": s.lien_audio if (inscrit or moderateur) and (ouvert or moderateur) else None,
        "ouverture": s.debut - AVANT_OUVERTURE,
    }


class SalonsView(SalonsBase):
    def get(self, request):
        maintenant = timezone.now()
        qs = [s for s in self.visibles().filter(debut__gte=maintenant - timedelta(hours=6), debut__lte=maintenant + timedelta(days=60))
              .select_related("eglise").prefetch_related("moderateurs").annotate(nb_inscrits=Count("inscriptions"))
              if s.debut + timedelta(minutes=s.duree_minutes) >= maintenant]
        mes = set(InscriptionSalon.objects.filter(user=request.user, salon__in=[s.pk for s in qs])
                  .values_list("salon_id", flat=True))
        return Response([salon(request, s, mes) for s in qs[:100]])


class InscriptionSalonView(SalonsBase):
    def post(self, request, pk):
        s = get_object_or_404(self.visibles(), pk=pk)
        if s.debut + timedelta(minutes=s.duree_minutes) < timezone.now():
            return Response({"detail": "Ce salon est terminé."}, status=400)
        InscriptionSalon.objects.get_or_create(salon=s, user=request.user)
        s = self.visibles().select_related("eglise").prefetch_related("moderateurs").annotate(
            nb_inscrits=Count("inscriptions")).get(pk=pk)
        return Response(salon(request, s, {s.pk}), status=status.HTTP_201_CREATED)

    def delete(self, request, pk):
        InscriptionSalon.objects.filter(salon_id=pk, user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

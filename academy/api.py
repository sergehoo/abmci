"""Alliance Academy (INN-22) — application (JWT) et portail (session) : catalogue, inscription, contenus,
progression, évaluations et certificats. Flag « academy »."""
from django.db.models import Count, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from abmci.services.acces import VueModule, nom

from . import services
from .certificats import certificat_pdf
from .models import Certificat, Cours, Evaluation, Inscription, Ressource, Tentative


class Base(VueModule):
    flag = "academy"
    permission_apercu = "formation.view"
    message_ferme = "Alliance Academy n'est pas encore ouverte."


def publies():
    return (Cours.objects.filter(publie=True, formation__actif=True).select_related("formation", "eglise")
            .prefetch_related("formateurs")
            .annotate(nb_chapitres=Count("chapitres", distinct=True),
                      duree=Sum("chapitres__ressources__duree_minutes")))


def url(request, f):
    try:
        return request.build_absolute_uri(f.url) if f else None
    except ValueError:
        return None


def mon_inscription(user, cours):
    if not user.is_authenticated:
        return None
    return Inscription.objects.filter(cours=cours, user=user).exclude(statut=Inscription.Statut.ABANDONNEE).first()


def inscription_data(i):
    if not i:
        return None
    cert = getattr(i, "certificat", None)
    return {"statut": i.statut, "statut_label": i.get_statut_display(), "progression": services.progression(i),
            "inscrit_le": i.created_at, "termine_le": i.termine_le,
            "certificat": cert.code if cert and not cert.revoque else None}


def cours_data(request, c, inscription=None, detail=False):
    f = c.formation
    data = {"id": c.pk, "slug": f.slug, "titre": f.nom, "theme": f.get_theme_display(), "resume": c.resume or (f.description or "")[:200],
            "image": url(request, c.image), "niveau": c.niveau, "niveau_label": c.get_niveau_display(),
            "ouvert_a_tous": c.ouvert_a_tous, "eglise": c.eglise.name if c.eglise_id else None,
            "formateurs": [nom(u) for u in c.formateurs.all()] or ([nom(f.formateur_principal)] if f.formateur_principal_id else []),
            "chapitres": getattr(c, "nb_chapitres", None), "duree_minutes": getattr(c, "duree", None) or 0,
            "mon_inscription": inscription_data(inscription), "accessible": services.peut_suivre(request.user, c)
            if request.user.is_authenticated else c.ouvert_a_tous}
    if detail:
        faites = set(inscription.progressions.values_list("ressource_id", flat=True)) if inscription else set()
        reussies = services.evaluations_reussies(inscription) if inscription else set()
        evaluations = list(c.evaluations.all())

        def ev(e):
            return {"id": e.pk, "titre": e.titre, "reussie": e.pk in reussies}
        data["description"] = f.description
        data["programme"] = [{
            "id": ch.pk, "titre": ch.titre, "resume": ch.resume,
            "ressources": [{"id": r.pk, "type": r.type, "type_label": r.get_type_display(), "titre": r.titre,
                            "duree_minutes": r.duree_minutes, "terminee": r.pk in faites} for r in ch.ressources.all()],
            "evaluations": [ev(e) for e in evaluations if e.chapitre_id == ch.pk],
        } for ch in c.chapitres.prefetch_related("ressources")]
        data["evaluation_finale"] = [ev(e) for e in evaluations if e.chapitre_id is None]
        data["seuil_reussite"] = c.seuil_reussite
    return data


class CoursListeView(Base):
    public = True

    def get(self, request):
        qs = publies()
        q = (request.query_params.get("q") or "").strip()[:80]
        if q:
            qs = qs.filter(Q(formation__nom__icontains=q) | Q(resume__icontains=q) | Q(formation__description__icontains=q))
        if request.query_params.get("theme"):
            qs = qs.filter(formation__theme=request.query_params["theme"])
        liste = list(qs.order_by("formation__theme", "formation__nom")[:100])
        mes = {}
        if request.user.is_authenticated:
            mes = {i.cours_id: i for i in Inscription.objects.filter(user=request.user, cours__in=liste)
                   .exclude(statut=Inscription.Statut.ABANDONNEE).select_related("certificat")}
        return Response([cours_data(request, c, mes.get(c.pk)) for c in liste])


class CoursView(Base):
    public = True

    def get(self, request, slug):
        c = get_object_or_404(publies(), formation__slug=slug)
        return Response(cours_data(request, c, mon_inscription(request.user, c), detail=True))


class InscriptionView(Base):
    def post(self, request, slug):
        c = get_object_or_404(publies(), formation__slug=slug)
        if not services.peut_suivre(request.user, c):
            raise PermissionDenied("Ce cours est réservé aux fidèles de l'assemblée.")
        i, cree = Inscription.objects.get_or_create(cours=c, user=request.user)
        if not cree and i.statut == Inscription.Statut.ABANDONNEE:
            i.statut = Inscription.Statut.ACTIVE
            i.save(update_fields=["statut"])
        return Response(cours_data(request, publies().get(pk=c.pk), i, detail=True), status=status.HTTP_201_CREATED)

    def delete(self, request, slug):
        Inscription.objects.filter(cours__formation__slug=slug, user=request.user, statut=Inscription.Statut.ACTIVE).update(
            statut=Inscription.Statut.ABANDONNEE)
        return Response(status=status.HTTP_204_NO_CONTENT)


def acces_contenu(request, cours):
    """Inscription active / terminée, ou gestionnaire du cours (prévisualisation)."""
    i = mon_inscription(request.user, cours)
    if i is None and not services.peut_gerer(request.user, cours):
        raise PermissionDenied("Inscrivez-vous au cours pour accéder à son contenu.")
    return i


class RessourceView(Base):
    def get(self, request, pk):
        r = get_object_or_404(Ressource.objects.select_related("chapitre__cours__formation"), pk=pk)
        cours = r.chapitre.cours
        if not cours.publie and not services.peut_gerer(request.user, cours):
            raise Http404()
        i = acces_contenu(request, cours)
        return Response({"id": r.pk, "type": r.type, "titre": r.titre, "contenu": r.contenu, "youtube_id": r.youtube_id,
                         "fichier": url(request, r.fichier), "duree_minutes": r.duree_minutes, "chapitre": r.chapitre.titre,
                         "terminee": bool(i and i.progressions.filter(ressource=r).exists())})

    def post(self, request, pk):
        """Ressource terminée ; renvoie la progression et le certificat éventuellement délivré."""
        r = get_object_or_404(Ressource.objects.select_related("chapitre__cours"), pk=pk, chapitre__cours__publie=True)
        i = mon_inscription(request.user, r.chapitre.cours)
        if not i:
            raise PermissionDenied("Inscrivez-vous au cours.")
        cert = services.marquer_terminee(i, r)
        return Response({"progression": services.progression(i), "certificat": cert.code if cert else None})


class ReponsesSerializer(serializers.Serializer):
    reponses = serializers.DictField(child=serializers.ListField(child=serializers.IntegerField(min_value=0, max_value=9),
                                                                   max_length=6), allow_empty=True)


class EvaluationView(Base):
    def objet(self, pk):
        e = get_object_or_404(Evaluation.objects.select_related("cours__formation", "chapitre"), pk=pk, cours__publie=True)
        return e, acces_contenu(self.request, e.cours)

    def etat(self, e, i):
        tentatives = list(Tentative.objects.filter(inscription=i, evaluation=e)) if i else []
        return {"tentatives": len(tentatives), "tentatives_restantes": max(e.tentatives_max - len(tentatives), 0),
                "meilleur_score": max((t.score for t in tentatives), default=None), "reussie": any(t.reussie for t in tentatives)}

    def get(self, request, pk):
        e, i = self.objet(pk)
        return Response({"id": e.pk, "titre": e.titre, "consigne": e.consigne, "seuil": e.cours.seuil_reussite,
                         "chapitre": e.chapitre.titre if e.chapitre_id else None,
                         "questions": [{"id": q.pk, "texte": q.texte, "choix": q.choix, "multiple": len(q.bonnes) > 1}
                                       for q in e.questions.all()], **self.etat(e, i)})

    def post(self, request, pk):
        e, i = self.objet(pk)
        if not i or i.statut == Inscription.Statut.ABANDONNEE:
            raise PermissionDenied("Inscrivez-vous au cours.")
        etat = self.etat(e, i)
        if etat["tentatives_restantes"] == 0:
            return Response({"detail": "Nombre maximal de tentatives atteint."}, status=400)
        ser = ReponsesSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        score, reussie, detail = services.corriger(e, ser.validated_data["reponses"], e.cours.seuil_reussite)
        Tentative.objects.create(inscription=i, evaluation=e, score=score, reussie=reussie, reponses=detail)
        cert = services.verifier_certificat(i) if reussie else None
        derniere = etat["tentatives_restantes"] == 1
        # Bonnes réponses dévoilées une fois l'évaluation réussie ou les tentatives épuisées
        devoiler = reussie or derniere or etat["reussie"]
        correction = [{"id": q.pk, "correcte": detail[str(q.pk)]["correcte"],
                       **({"bonnes": q.bonnes, "explication": q.explication} if devoiler else {})} for q in e.questions.all()]
        return Response({"score": score, "reussie": reussie, "correction": correction, "certificat": cert.code if cert else None,
                         **self.etat(e, i), "progression": services.progression(i)}, status=status.HTTP_201_CREATED)


class MesCoursView(Base):
    def get(self, request):
        qs = (Inscription.objects.filter(user=request.user).exclude(statut=Inscription.Statut.ABANDONNEE)
              .select_related("cours__formation", "cours__eglise", "certificat").order_by("-created_at"))
        return Response([{**cours_data(request, i.cours, i), "titre": i.cours.formation.nom} for i in qs])


class CertificatPdfView(Base):
    def get(self, request, code):
        cert = get_object_or_404(Certificat.objects.select_related("inscription__cours__formation", "inscription__user"),
                                 code=code, revoque=False)
        if cert.inscription.user_id != request.user.pk:
            raise Http404()
        return certificat_pdf(request, cert)

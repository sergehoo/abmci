"""Alliance Emploi (INN-18) — application (JWT) et portail (session) : offres publiques, profils candidat et
recruteur, CV privés, candidatures et suivi, favoris, alertes. Flag « emploi »."""
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from abmci.services.acces import Pagination, VueModule, entier, nom
from abmci.services.competences import liste, resoudre
from abmci.services.notifier import notifier_apres_commit
from rbac.services import utilisateurs_avec

from .models import CONTRATS, AlerteEmploi, Candidature, Offre, OffreFavorite, ProfilCandidat, ProfilRecruteur

TAILLE_CV = 5 * 1024 * 1024
MAX_ALERTES = 5
S = Offre.Statut


def notifier(ids, titre, corps, **data):
    notifier_apres_commit(ids, "EMPLOI", titre, corps, {k: str(v) for k, v in data.items()})


def offres_publiees():
    aujourd_hui = timezone.localdate()
    return (Offre.objects.filter(statut=S.PUBLIEE).filter(Q(date_limite__isnull=True) | Q(date_limite__gte=aujourd_hui))
            .prefetch_related("competences"))


def fiche_entreprise(recruteur_id):
    p = ProfilRecruteur.objects.select_related("entreprise").filter(user_id=recruteur_id).first()
    e = p.entreprise if p else None
    return {"slug": e.slug, "nom": e.nom} if e and e.statut == "verifiee" else None


def offre_data(o, favoris=(), candidatures=None, detail=False):
    data = {"id": o.pk, "titre": o.titre, "organisation": o.organisation, "metier": o.metier,
            "type_contrat": o.type_contrat, "type_contrat_label": o.get_type_contrat_display(),
            "localisation": o.localisation, "teletravail": o.teletravail, "experience_min": o.experience_min,
            "remuneration": o.remuneration, "date_limite": o.date_limite, "publie_le": o.publie_le,
            "competences": [c.nom for c in o.competences.all()], "favori": o.pk in favoris,
            "ma_candidature": (candidatures or {}).get(o.pk)}
    if detail:
        data["description"] = o.description
        data["entreprise"] = fiche_entreprise(o.recruteur_id)
    return data


def verifier_pdf(f):
    if f is None:
        return f
    if f.size > TAILLE_CV:
        raise serializers.ValidationError("CV limité à 5 Mo.")
    entete = f.read(5)
    f.seek(0)
    if entete != b"%PDF-":
        raise serializers.ValidationError("Le CV doit être un fichier PDF.")
    return f


def reponse_cv(fichier, nom_fichier):
    if not fichier:
        raise Http404("Aucun CV.")
    try:
        r = FileResponse(fichier.open("rb"), as_attachment=True, filename=nom_fichier, content_type="application/pdf")
    except FileNotFoundError:
        raise Http404("CV introuvable.")
    add_never_cache_headers(r)
    r["X-Content-Type-Options"] = "nosniff"
    return r


class Base(VueModule):
    flag = "emploi"
    permission_apercu = "emploi_business.view"
    message_ferme = "Alliance Emploi n'est pas encore ouvert."
    ecritures_limitees = "emploi-ecriture"

    def marques(self, ids):
        u = self.request.user
        if not u.is_authenticated:
            return set(), {}
        favoris = set(OffreFavorite.objects.filter(user=u, offre_id__in=ids).values_list("offre_id", flat=True))
        cands = dict(Candidature.objects.filter(candidat=u, offre_id__in=ids).values_list("offre_id", "statut"))
        return favoris, cands


# ----- Offres publiques -----

class OffresView(Base):
    public = True

    def get(self, request):
        p = request.query_params
        qs = offres_publiees()
        q = (p.get("q") or "").strip()[:80]
        if q:
            qs = qs.filter(Q(titre__icontains=q) | Q(metier__icontains=q) | Q(description__icontains=q)
                           | Q(organisation__icontains=q) | Q(competences__nom__icontains=q)).distinct()
        if p.get("metier"):
            qs = qs.filter(Q(metier__icontains=p["metier"][:80]) | Q(titre__icontains=p["metier"][:80]))
        if p.get("localisation"):
            loc = p["localisation"][:80]
            qs = qs.filter(Q(localisation__icontains=loc) | (Q(teletravail=True) if p.get("teletravail") == "1" else Q()))
        if p.get("contrat") in dict(CONTRATS):
            qs = qs.filter(type_contrat=p["contrat"])
        experience = entier(p.get("experience"), mini=0, maxi=60)
        if experience is not None:
            qs = qs.filter(experience_min__lte=experience)
        if p.get("teletravail") == "1" and not p.get("localisation"):
            qs = qs.filter(teletravail=True)
        pagination = Pagination()
        page = pagination.paginate_queryset(qs.order_by("-publie_le"), request, view=self)
        favoris, cands = self.marques([o.pk for o in page])
        resp = pagination.get_paginated_response([offre_data(o, favoris, cands) for o in page])
        resp.data["contrats"] = [{"code": c, "label": lbl} for c, lbl in CONTRATS]
        return resp


class OffreView(Base):
    public = True

    def get(self, request, pk):
        o = get_object_or_404(offres_publiees(), pk=pk)
        favoris, cands = self.marques([o.pk])
        return Response(offre_data(o, favoris, cands, detail=True))


class FavoriOffreView(Base):
    def post(self, request, pk):
        o = get_object_or_404(offres_publiees(), pk=pk)
        OffreFavorite.objects.get_or_create(user=request.user, offre=o)
        return Response({"favori": True})

    def delete(self, request, pk):
        OffreFavorite.objects.filter(user=request.user, offre_id=pk).delete()
        return Response({"favori": False})


class FavorisView(Base):
    def get(self, request):
        qs = Offre.objects.filter(favoris__user=request.user).prefetch_related("competences").order_by("-favoris__created_at")
        ids = [o.pk for o in qs[:100]]
        favoris, cands = self.marques(ids)
        return Response([{**offre_data(o, favoris, cands), "statut": o.statut, "ouverte": o.statut == S.PUBLIEE}
                         for o in qs[:100]])


# ----- Profil candidat et CV privé -----

class ProfilCandidatSerializer(serializers.ModelSerializer):
    competences = serializers.ListField(child=serializers.CharField(max_length=100), max_length=20, required=False)

    class Meta:
        model = ProfilCandidat
        fields = ["titre", "resume", "competences", "experience_annees", "localisation", "disponible"]
        extra_kwargs = {"experience_annees": {"max_value": 60}}


def profil_candidat_data(p):
    return {"titre": p.titre, "resume": p.resume, "competences": liste(p.competences.all()),
            "experience_annees": p.experience_annees, "localisation": p.localisation, "disponible": p.disponible,
            "cv": bool(p.cv), "updated_at": p.updated_at}


class ProfilCandidatView(Base):
    def profil(self):
        return ProfilCandidat.objects.get_or_create(user=self.request.user)[0]

    def get(self, request):
        return Response(profil_candidat_data(self.profil()))

    def put(self, request):
        p = self.profil()
        ser = ProfilCandidatSerializer(p, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        competences = ser.validated_data.pop("competences", None)
        ser.save()
        if competences is not None:
            p.competences.set(resoudre(competences))
        return Response(profil_candidat_data(p))

    patch = put


class CvView(Base):
    """CV du candidat : stockage privé (hors MEDIA public), téléchargement réservé au titulaire."""

    def get(self, request):
        p = ProfilCandidat.objects.filter(user=request.user).first()
        return reponse_cv(p.cv if p else None, "mon-cv.pdf")

    def post(self, request):
        f = request.FILES.get("cv")
        if not f:
            return Response({"cv": ["Fichier PDF attendu."]}, status=400)
        try:
            verifier_pdf(f)
        except serializers.ValidationError as e:
            return Response({"cv": e.detail}, status=400)
        p = ProfilCandidat.objects.get_or_create(user=request.user)[0]
        p.cv.save(f"cv-{timezone.now():%Y%m%d%H%M%S}.pdf", f, save=True)
        return Response(profil_candidat_data(p), status=status.HTTP_201_CREATED)

    def delete(self, request):
        p = ProfilCandidat.objects.filter(user=request.user).first()
        if p and p.cv:
            ancien = p.cv.name
            p.cv = None
            p.save(update_fields=["cv", "updated_at"])
            if not Candidature.objects.filter(cv=ancien).exists():  # encore joint à une candidature : conservé
                p.cv.storage.delete(ancien)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ----- Candidatures (côté candidat) -----

class CandidatureSerializer(serializers.Serializer):
    lettre = serializers.CharField(max_length=5000, required=False, allow_blank=True, default="")
    cv = serializers.FileField(required=False, allow_null=True, validators=[verifier_pdf])


def candidature_data(c, pour_recruteur=False):
    data = {"id": c.pk, "statut": c.statut, "statut_label": c.get_statut_display(), "lettre": c.lettre,
            "message": c.message_candidat, "cv": bool(c.cv), "created_at": c.created_at, "updated_at": c.updated_at}
    if pour_recruteur:
        u = c.candidat
        profil = getattr(u, "profil_candidat", None)
        data.update({"candidat": {"nom": nom(u), "email": u.email,
                                  "titre": profil.titre if profil else "",
                                  "experience_annees": profil.experience_annees if profil else None,
                                  "localisation": profil.localisation if profil else "",
                                  "competences": [x.nom for x in profil.competences.all()] if profil else []},
                     "note": c.note_recruteur})
    else:
        data["offre"] = {"id": c.offre_id, "titre": c.offre.titre, "organisation": c.offre.organisation,
                         "statut": c.offre.statut}
    return data


class PostulerView(Base):
    def post(self, request, pk):
        o = get_object_or_404(offres_publiees(), pk=pk)
        if o.recruteur_id == request.user.pk:
            return Response({"detail": "Vous ne pouvez pas postuler à votre propre offre."}, status=400)
        ser = CandidatureSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        profil = ProfilCandidat.objects.filter(user=request.user).first()
        if not v.get("cv") and not (profil and profil.cv):
            return Response({"cv": ["Joignez un CV (PDF) ou enregistrez-en un dans votre profil."]}, status=400)
        with transaction.atomic():
            c, cree = Candidature.objects.get_or_create(offre=o, candidat=request.user, defaults={"lettre": v["lettre"]})
            if not cree:
                if c.statut != Candidature.Statut.RETIREE:
                    return Response({"detail": "Vous avez déjà postulé à cette offre."}, status=409)
                c.statut, c.lettre, c.note_recruteur, c.message_candidat = Candidature.Statut.ENVOYEE, v["lettre"], "", ""
            if v.get("cv"):
                c.cv.save(f"candidature-{o.pk}-{timezone.now():%Y%m%d%H%M%S}.pdf", v["cv"], save=False)
            else:
                c.cv = profil.cv.name  # même fichier privé que le profil
            c.save()
        notifier({o.recruteur_id}, "Nouvelle candidature", f"{o.titre} — {nom(request.user)}", offre_id=o.pk)
        return Response(candidature_data(Candidature.objects.select_related("offre").get(pk=c.pk)),
                        status=status.HTTP_201_CREATED)


class MesCandidaturesView(Base):
    def get(self, request):
        qs = Candidature.objects.filter(candidat=request.user).select_related("offre")[:100]
        return Response([candidature_data(c) for c in qs])


class CandidatureView(Base):
    """Candidat : retrait. Recruteur de l'offre : suivi du statut, note privée, message au candidat."""

    def objet(self, pk):
        c = get_object_or_404(Candidature.objects.select_related("offre", "candidat"), pk=pk)
        if self.request.user.pk not in (c.candidat_id, c.offre.recruteur_id):
            raise Http404("Candidature introuvable.")
        return c

    def patch(self, request, pk):
        c = self.objet(pk)
        statut = request.data.get("statut")
        if c.candidat_id == request.user.pk and c.offre.recruteur_id != request.user.pk:
            if statut != Candidature.Statut.RETIREE:
                raise PermissionDenied("Vous pouvez seulement retirer votre candidature.")
            c.statut = statut
            c.save(update_fields=["statut", "updated_at"])
            return Response(candidature_data(c))
        avant = c.statut
        if statut:
            if statut not in Candidature.Statut.values or statut == Candidature.Statut.RETIREE:
                return Response({"statut": ["Statut invalide."]}, status=400)
            if avant == Candidature.Statut.RETIREE:
                return Response({"detail": "Candidature retirée par le candidat."}, status=400)
            c.statut = statut
        if "note" in request.data:
            c.note_recruteur = str(request.data.get("note") or "")[:500]
        if "message" in request.data:
            c.message_candidat = str(request.data.get("message") or "")[:500]
        c.save()
        if c.statut != avant and c.statut != Candidature.Statut.VUE:
            notifier({c.candidat_id}, "Votre candidature évolue", f"{c.offre.titre} : {c.get_statut_display()}",
                     candidature_id=c.pk)
        return Response(candidature_data(c, pour_recruteur=True))




class CvCandidatureView(Base):
    """CV joint : candidat ou recruteur de l'offre uniquement (jamais public, jamais la modération)."""

    def get(self, request, pk):
        c = get_object_or_404(Candidature.objects.select_related("offre", "candidat"), pk=pk)
        if request.user.pk not in (c.candidat_id, c.offre.recruteur_id):
            raise Http404("CV introuvable.")
        if request.user.pk == c.offre.recruteur_id and c.statut == Candidature.Statut.ENVOYEE:
            Candidature.objects.filter(pk=c.pk, statut=Candidature.Statut.ENVOYEE).update(statut=Candidature.Statut.VUE)
        return reponse_cv(c.cv, f"cv-{nom(c.candidat).replace(' ', '-').lower()[:40]}.pdf")


# ----- Recruteur : profil, offres, candidatures reçues -----

class ProfilRecruteurSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfilRecruteur
        fields = ["organisation", "secteur", "description", "email_contact", "telephone", "entreprise"]

    def validate_entreprise(self, e):
        if e and e.proprietaire_id != self.context["user"].pk:
            raise serializers.ValidationError("Choisissez l'une de vos fiches de l'annuaire.")
        return e


def profil_recruteur_data(p):
    if not p:
        return None
    return {"organisation": p.organisation, "secteur": p.secteur, "description": p.description,
            "email_contact": p.email_contact, "telephone": p.telephone,
            "entreprise": {"id": p.entreprise_id, "nom": p.entreprise.nom, "statut": p.entreprise.statut}
            if p.entreprise_id else None}


class ProfilRecruteurView(Base):
    def get(self, request):
        return Response(profil_recruteur_data(ProfilRecruteur.objects.filter(user=request.user).first()))

    def put(self, request):
        p = ProfilRecruteur.objects.filter(user=request.user).first()
        ser = ProfilRecruteurSerializer(p, data=request.data, partial=bool(p), context={"user": request.user})
        ser.is_valid(raise_exception=True)
        p = ser.save(user=request.user)
        return Response(profil_recruteur_data(p))


class OffreSerializer(serializers.ModelSerializer):
    competences = serializers.ListField(child=serializers.CharField(max_length=100), max_length=20, required=False)

    class Meta:
        model = Offre
        fields = ["titre", "metier", "type_contrat", "description", "localisation", "teletravail", "experience_min",
                  "remuneration", "date_limite", "competences"]
        extra_kwargs = {"experience_min": {"max_value": 40}}

    def validate_date_limite(self, d):
        if d and d < timezone.localdate():
            raise serializers.ValidationError("La date limite est passée.")
        return d


CONTENU = {"titre", "metier", "type_contrat", "description", "localisation", "teletravail", "experience_min",
           "remuneration", "competences"}


def mon_offre_data(o):
    return {**offre_data(o, detail=True), "statut": o.statut, "statut_label": o.get_statut_display(),
            "motif_moderation": o.motif_moderation, "candidatures": getattr(o, "nb_candidatures", None),
            "nouvelles": getattr(o, "nb_nouvelles", None), "created_at": o.created_at}


def soumettre(o):
    o.statut, o.motif_moderation = S.MODERATION, ""
    moderateurs = utilisateurs_avec("emploi_business.manage", o.eglise_id) - {o.recruteur_id}
    notifier(moderateurs, "Offre d'emploi à modérer", f"{o.titre} — {o.organisation}", offre_id=o.pk)


class OffresRecruteur(Base):
    def offres(self):
        return (Offre.objects.filter(recruteur=self.request.user).prefetch_related("competences")
                .annotate(nb_candidatures=Count("candidatures", filter=~Q(candidatures__statut="retiree")),
                          nb_nouvelles=Count("candidatures", filter=Q(candidatures__statut="envoyee"))))


class MesOffresView(OffresRecruteur):
    def get(self, request):
        return Response({"recruteur": profil_recruteur_data(ProfilRecruteur.objects.filter(user=request.user).first()),
                         "offres": [mon_offre_data(o) for o in self.offres().order_by("-created_at")[:100]]})

    def post(self, request):
        profil = ProfilRecruteur.objects.filter(user=request.user).first()
        if not profil:
            return Response({"detail": "Complétez d'abord votre profil recruteur."}, status=400)
        ser = OffreSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        competences = ser.validated_data.pop("competences", [])
        fidele = getattr(request.user, "fidele", None)
        with transaction.atomic():
            o = ser.save(recruteur=request.user, organisation=profil.organisation,
                         eglise_id=getattr(fidele, "eglise_id", None))
            o.competences.set(resoudre(competences))
            if str(request.data.get("soumettre", "")).lower() in ("1", "true"):
                soumettre(o)
                o.save(update_fields=["statut", "motif_moderation"])
        return Response(mon_offre_data(self.offres().get(pk=o.pk)), status=status.HTTP_201_CREATED)


class MonOffreView(OffresRecruteur):
    def objet(self, pk):
        return get_object_or_404(self.offres(), pk=pk)

    def get(self, request, pk):
        return Response(mon_offre_data(self.objet(pk)))

    def patch(self, request, pk):
        o = self.objet(pk)
        action = request.data.get("action")
        with transaction.atomic():
            if action == "soumettre":
                if o.statut not in (S.BROUILLON, S.REFUSEE):
                    return Response({"detail": "Offre déjà soumise ou publiée."}, status=400)
                soumettre(o)
            elif action in ("pourvue", "close"):
                if o.statut in (S.POURVUE, S.CLOSE):
                    return Response({"detail": "Offre déjà close."}, status=400)
                o.statut = S.POURVUE if action == "pourvue" else S.CLOSE
            elif action:
                return Response({"action": ["Action inconnue."]}, status=400)
            else:
                if o.statut in (S.POURVUE, S.CLOSE):
                    return Response({"detail": "Une offre close ne se modifie plus."}, status=400)
                ser = OffreSerializer(o, data=request.data, partial=True)
                ser.is_valid(raise_exception=True)
                competences = ser.validated_data.pop("competences", None)
                ser.save()
                if competences is not None:
                    o.competences.set(resoudre(competences))
                if o.statut == S.PUBLIEE and CONTENU & set(request.data):
                    soumettre(o)  # contenu modifié : nouvelle modération avant republication
            o.save()
        return Response(mon_offre_data(self.objet(pk)))

    def delete(self, request, pk):
        o = self.objet(pk)
        if o.nb_candidatures:
            return Response({"detail": "Des candidatures ont été reçues : clôturez l'offre plutôt."}, status=409)
        o.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CandidaturesRecuesView(Base):
    def get(self, request, pk):
        o = get_object_or_404(Offre, pk=pk, recruteur=request.user)
        qs = (Candidature.objects.filter(offre=o).exclude(statut=Candidature.Statut.RETIREE)
              .select_related("candidat__profil_candidat").prefetch_related("candidat__profil_candidat__competences"))
        statut = request.query_params.get("statut")
        if statut in Candidature.Statut.values:
            qs = qs.filter(statut=statut)
        return Response({"offre": {"id": o.pk, "titre": o.titre, "statut": o.statut},
                         "candidatures": [candidature_data(c, pour_recruteur=True) for c in qs[:200]]})


# ----- Alertes -----

class AlerteSerializer(serializers.ModelSerializer):
    class Meta:
        model = AlerteEmploi
        fields = ["id", "mots_cles", "localisation", "type_contrat", "experience_max", "active", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, data):
        if not any(data.get(k) for k in ("mots_cles", "localisation", "type_contrat")):
            raise serializers.ValidationError("Précisez au moins un critère (mots-clés, lieu ou contrat).")
        return data


class AlertesView(Base):
    def get(self, request):
        return Response(AlerteSerializer(AlerteEmploi.objects.filter(user=request.user).order_by("-created_at"),
                                         many=True).data)

    def post(self, request):
        if AlerteEmploi.objects.filter(user=request.user).count() >= MAX_ALERTES:
            return Response({"detail": f"{MAX_ALERTES} alertes au maximum."}, status=400)
        ser = AlerteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ser.save(user=request.user)
        return Response(ser.data, status=status.HTTP_201_CREATED)


class AlerteView(Base):
    def patch(self, request, pk):
        a = get_object_or_404(AlerteEmploi, pk=pk, user=request.user)
        a.active = bool(request.data.get("active", a.active))
        a.save(update_fields=["active"])
        return Response(AlerteSerializer(a).data)

    def delete(self, request, pk):
        AlerteEmploi.objects.filter(pk=pk, user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def correspond(alerte, o):
    texte = " ".join([o.titre, o.metier, o.description, o.organisation] + [c.nom for c in o.competences.all()]).lower()
    if alerte.mots_cles and not all(m in texte for m in alerte.mots_cles.lower().split()):
        return False
    if alerte.localisation and alerte.localisation.lower() not in o.localisation.lower() and not o.teletravail:
        return False
    if alerte.type_contrat and alerte.type_contrat != o.type_contrat:
        return False
    if alerte.experience_max is not None and o.experience_min > alerte.experience_max:
        return False
    return True


def alerter(o):
    """À la publication : prévient les personnes dont une alerte active correspond à l'offre."""
    ids = {a.user_id for a in AlerteEmploi.objects.filter(active=True, user__is_active=True).exclude(user_id=o.recruteur_id)
           if correspond(a, o)}
    notifier(ids, "Nouvelle offre pour vous", f"{o.titre} — {o.localisation}", offre_id=o.pk)
    return len(ids)

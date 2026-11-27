"""Alliance Business (INN-19) — application (JWT) et portail (session) : annuaire public des fiches vérifiées
(recherche, catégories, proximité), fiches professionnelles (photos, catalogue de services, contacts,
localisation), favoris et mise en relation. Flag « business »."""
from datetime import timedelta

from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response

from abmci.services.acces import Pagination, VueModule, entier, nom
from abmci.services.competences import liste, resoudre
from abmci.services.notifier import notifier_apres_commit
from fidele.models import Competence
from rbac.services import utilisateurs_avec

from .models import Entreprise, Favori, MiseEnRelation, Photo, Prestation

MAX_PHOTOS = 6
MAX_FICHES = 3
TAILLE_IMAGE = 5 * 1024 * 1024
E = Entreprise.Statut


def notifier(ids, titre, corps, **data):
    notifier_apres_commit(ids, "BUSINESS", titre, corps, {k: str(v) for k, v in data.items()})


def url(request, f):
    try:
        return request.build_absolute_uri(f.url) if f else None
    except ValueError:
        return None


def verifiees():
    return Entreprise.objects.filter(statut=E.VERIFIEE).prefetch_related("activites")


def fiche_data(request, e, favoris=(), detail=False, prive=False):
    data = {"id": e.pk, "slug": e.slug, "nom": e.nom, "type": e.type, "type_label": e.get_type_display(),
            "activites": [a.nom for a in e.activites.all()], "ville": e.ville, "logo": url(request, e.logo),
            "resume": (e.description or "")[:180], "favori": e.pk in favoris,
            "position": {"lat": e.location.y, "lng": e.location.x} if e.location else None,
            "distance_km": round(e.distance.km, 1) if getattr(e, "distance", None) is not None else None}
    if detail or prive:
        contacts = prive or e.afficher_contacts
        data.update({
            "description": e.description, "adresse": e.adresse, "site": e.site or None,
            "telephone": e.telephone if contacts else None, "whatsapp": e.whatsapp if contacts else None,
            "email": e.email if contacts else None, "contacts_visibles": e.afficher_contacts,
            "photos": [{"id": p.pk, "url": url(request, p.image)} for p in e.photos.all()],
            "prestations": [{"id": s.pk, "titre": s.titre, "description": s.description,
                             "prix_indicatif": s.prix_indicatif} for s in e.prestations.all()],
            "eglise": e.eglise.name if e.eglise_id else None, "verifiee_le": e.verifie_le,
        })
    if prive:
        data.update({"statut": e.statut, "statut_label": e.get_statut_display(), "motif": e.motif,
                     "afficher_contacts": e.afficher_contacts, "activites": liste(e.activites.all()),
                     "demandes": getattr(e, "nb_demandes", None)})
    return data


class Base(VueModule):
    flag = "business"
    permission_apercu = "emploi_business.view"
    message_ferme = "Alliance Business n'est pas encore ouvert."
    ecritures_limitees = "emploi-ecriture"

    def favoris(self):
        u = self.request.user
        return set(Favori.objects.filter(user=u).values_list("entreprise_id", flat=True)) if u.is_authenticated else set()


class CategoriesView(Base):
    """Catégories et activités réellement présentes dans l'annuaire (référentiel commun des compétences)."""
    public = True

    def get(self, request):
        qs = (Competence.objects.filter(entreprises__statut=E.VERIFIEE)
              .annotate(n=Count("entreprises", filter=Q(entreprises__statut=E.VERIFIEE), distinct=True))
              .order_by("categorie", "nom"))
        categories = {}
        for c in qs:
            categories.setdefault(c.categorie or "Autre", []).append({"id": c.pk, "nom": c.nom, "fiches": c.n})
        return Response({"types": [{"code": c, "label": lbl} for c, lbl in Entreprise.Type.choices],
                         "categories": [{"nom": k, "activites": v} for k, v in categories.items()]})


class EntreprisesView(Base):
    public = True

    def get(self, request):
        p = request.query_params
        qs = verifiees()
        q = (p.get("q") or "").strip()[:80]
        if q:
            qs = qs.filter(Q(nom__icontains=q) | Q(description__icontains=q) | Q(activites__nom__icontains=q)
                           | Q(prestations__titre__icontains=q)).distinct()
        if p.get("type") in Entreprise.Type.values:
            qs = qs.filter(type=p["type"])
        activite = entier(p.get("activite"))
        if activite:
            qs = qs.filter(activites=activite)
        if p.get("categorie"):
            qs = qs.filter(activites__categorie__iexact=p["categorie"][:50]).distinct()
        if p.get("ville"):
            qs = qs.filter(ville__icontains=p["ville"][:80])
        try:
            lat, lng = float(p["lat"]), float(p["lng"])
            if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                raise ValueError
            origine = Point(lng, lat, srid=4326)
            rayon = entier(p.get("rayon"), 50, 1, 500)
            qs = (qs.filter(location__isnull=False, location__distance_lte=(origine, D(km=rayon)))
                  .annotate(distance=Distance("location", origine)).order_by("distance"))
        except (KeyError, ValueError):
            qs = qs.order_by("nom")
        pagination = Pagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        favoris = self.favoris()
        return pagination.get_paginated_response([fiche_data(request, e, favoris) for e in page])


class EntrepriseView(Base):
    public = True

    def get(self, request, slug):
        e = get_object_or_404(verifiees().select_related("eglise").prefetch_related("photos", "prestations"), slug=slug)
        return Response(fiche_data(request, e, self.favoris(), detail=True))


class FavoriView(Base):
    def post(self, request, slug):
        Favori.objects.get_or_create(user=request.user, entreprise=get_object_or_404(verifiees(), slug=slug))
        return Response({"favori": True})

    def delete(self, request, slug):
        Favori.objects.filter(user=request.user, entreprise__slug=slug).delete()
        return Response({"favori": False})


class FavorisView(Base):
    def get(self, request):
        qs = verifiees().filter(favoris__user=request.user).order_by("nom")
        favoris = self.favoris()
        return Response([fiche_data(request, e, favoris) for e in qs[:200]])


class ContactSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=2000)
    telephone = serializers.CharField(max_length=30, required=False, allow_blank=True, default="")


def demande_data(d, pour_proprietaire=False):
    data = {"id": d.pk, "message": d.message, "statut": d.statut, "statut_label": d.get_statut_display(),
            "created_at": d.created_at}
    if pour_proprietaire:
        data["demandeur"] = {"nom": nom(d.demandeur), "email": d.demandeur.email, "telephone": d.telephone}
    else:
        data["entreprise"] = {"slug": d.entreprise.slug, "nom": d.entreprise.nom}
    return data


class MiseEnRelationView(Base):
    """Mise en relation : le message (et le téléphone choisi) n'est transmis qu'au titulaire de la fiche."""

    def post(self, request, slug):
        e = get_object_or_404(verifiees(), slug=slug)
        if e.proprietaire_id == request.user.pk:
            return Response({"detail": "C'est votre propre fiche."}, status=400)
        ser = ContactSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if MiseEnRelation.objects.filter(entreprise=e, demandeur=request.user,
                                         created_at__gte=timezone.now() - timedelta(hours=24)).exists():
            return Response({"detail": "Vous avez déjà contacté cette fiche aujourd'hui."}, status=429)
        d = MiseEnRelation.objects.create(entreprise=e, demandeur=request.user, **ser.validated_data)
        notifier({e.proprietaire_id}, "Nouvelle demande de contact", f"{e.nom} — {nom(request.user)}", entreprise=e.slug)
        return Response(demande_data(d), status=status.HTTP_201_CREATED)


class MesDemandesView(Base):
    def get(self, request):
        qs = MiseEnRelation.objects.filter(demandeur=request.user).select_related("entreprise")[:100]
        return Response([demande_data(d) for d in qs])


# ----- Mes fiches (titulaire) -----

class FicheSerializer(serializers.ModelSerializer):
    activites = serializers.ListField(child=serializers.CharField(max_length=100), max_length=10, required=False)
    lat = serializers.FloatField(min_value=-90, max_value=90, required=False, allow_null=True, write_only=True)
    lng = serializers.FloatField(min_value=-180, max_value=180, required=False, allow_null=True, write_only=True)

    class Meta:
        model = Entreprise
        fields = ["nom", "type", "activites", "description", "telephone", "whatsapp", "email", "site", "adresse", "ville",
                  "logo", "afficher_contacts", "lat", "lng"]

    def validate_logo(self, f):
        if f and f.size > TAILLE_IMAGE:
            raise serializers.ValidationError("Image limitée à 5 Mo.")
        return f

    def validate(self, data):
        lat, lng = data.pop("lat", None), data.pop("lng", None)
        if lat is not None and lng is not None:
            data["location"] = Point(lng, lat, srid=4326)
        elif "lat" in self.initial_data and not self.initial_data.get("lat"):
            data["location"] = None
        return data


class MesFichesBase(Base):
    def fiches(self):
        return (Entreprise.objects.filter(proprietaire=self.request.user).prefetch_related("activites", "photos", "prestations")
                .select_related("eglise").annotate(nb_demandes=Count("demandes_contact", distinct=True)))

    def objet(self, pk):
        return get_object_or_404(self.fiches(), pk=pk)


def soumettre(e):
    e.statut, e.motif = E.VERIFICATION, ""
    verificateurs = utilisateurs_avec("emploi_business.manage", e.eglise_id) - {e.proprietaire_id}
    notifier(verificateurs, "Fiche professionnelle à vérifier", e.nom, entreprise=e.slug)


class MesFichesView(MesFichesBase):
    def get(self, request):
        return Response([fiche_data(request, e, prive=True) for e in self.fiches().order_by("nom")])

    def post(self, request):
        if Entreprise.objects.filter(proprietaire=request.user).count() >= MAX_FICHES:
            return Response({"detail": f"{MAX_FICHES} fiches au maximum par compte."}, status=400)
        ser = FicheSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        activites = ser.validated_data.pop("activites", [])
        fidele = getattr(request.user, "fidele", None)
        with transaction.atomic():
            e = ser.save(proprietaire=request.user, eglise_id=getattr(fidele, "eglise_id", None))
            e.activites.set(resoudre(activites, categorie="Activité"))
            if str(request.data.get("soumettre", "")).lower() in ("1", "true"):
                soumettre(e)
                e.save(update_fields=["statut", "motif"])
        return Response(fiche_data(request, self.objet(e.pk), prive=True), status=status.HTTP_201_CREATED)


class MaFicheView(MesFichesBase):
    def get(self, request, pk):
        return Response(fiche_data(request, self.objet(pk), prive=True))

    def patch(self, request, pk):
        e = self.objet(pk)
        if e.statut == E.SUSPENDUE:
            return Response({"detail": "Fiche suspendue : contactez l'administration."}, status=400)
        with transaction.atomic():
            if request.data.get("action") == "soumettre":
                if e.statut not in (E.BROUILLON, E.REFUSEE):
                    return Response({"detail": "Fiche déjà soumise ou vérifiée."}, status=400)
                soumettre(e)
                e.save(update_fields=["statut", "motif"])
            else:
                ancien_nom = e.nom
                ser = FicheSerializer(e, data=request.data, partial=True)
                ser.is_valid(raise_exception=True)
                activites = ser.validated_data.pop("activites", None)
                e = ser.save()
                if activites is not None:
                    e.activites.set(resoudre(activites, categorie="Activité"))
                if e.statut == E.VERIFIEE and e.nom != ancien_nom:
                    soumettre(e)  # changement d'identité : nouvelle vérification
                    e.save(update_fields=["statut", "motif"])
        return Response(fiche_data(request, self.objet(pk), prive=True))

    def delete(self, request, pk):
        self.objet(pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PhotosView(MesFichesBase):
    def post(self, request, pk):
        e = self.objet(pk)
        f = request.FILES.get("image")
        if not f:
            return Response({"image": ["Image attendue."]}, status=400)
        if f.size > TAILLE_IMAGE:
            return Response({"image": ["Image limitée à 5 Mo."]}, status=400)
        if e.photos.count() >= MAX_PHOTOS:
            return Response({"detail": f"{MAX_PHOTOS} photos au maximum."}, status=400)
        p = Photo(entreprise=e, image=f, ordre=e.photos.count())
        try:
            p.full_clean()
        except Exception:
            return Response({"image": ["Format accepté : JPG, PNG ou WebP."]}, status=400)
        p.save()
        return Response(fiche_data(request, self.objet(pk), prive=True), status=status.HTTP_201_CREATED)


class PhotoView(MesFichesBase):
    def delete(self, request, pk, photo):
        p = get_object_or_404(Photo, pk=photo, entreprise=self.objet(pk))
        p.image.delete(save=False)
        p.delete()
        return Response(fiche_data(request, self.objet(pk), prive=True))


class PrestationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Prestation
        fields = ["titre", "description", "prix_indicatif", "ordre"]


class PrestationsView(MesFichesBase):
    def post(self, request, pk):
        e = self.objet(pk)
        if e.prestations.count() >= 30:
            return Response({"detail": "30 prestations au maximum."}, status=400)
        ser = PrestationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ser.save(entreprise=e)
        return Response(fiche_data(request, self.objet(pk), prive=True), status=status.HTTP_201_CREATED)


class PrestationView(MesFichesBase):
    def patch(self, request, pk, prestation):
        s = get_object_or_404(Prestation, pk=prestation, entreprise=self.objet(pk))
        ser = PrestationSerializer(s, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(fiche_data(request, self.objet(pk), prive=True))

    def delete(self, request, pk, prestation):
        Prestation.objects.filter(pk=prestation, entreprise=self.objet(pk)).delete()
        return Response(fiche_data(request, self.objet(pk), prive=True))


class DemandesRecuesView(MesFichesBase):
    def get(self, request, pk):
        e = self.objet(pk)
        qs = e.demandes_contact.select_related("demandeur")[:200]
        MiseEnRelation.objects.filter(entreprise=e, statut=MiseEnRelation.Statut.ENVOYEE).update(
            statut=MiseEnRelation.Statut.LUE)
        return Response([demande_data(d, pour_proprietaire=True) for d in qs])

    def patch(self, request, pk):
        e = self.objet(pk)
        d = get_object_or_404(MiseEnRelation, pk=entier(request.data.get("demande")), entreprise=e)
        d.statut = MiseEnRelation.Statut.REPONDUE
        d.save(update_fields=["statut"])
        notifier({d.demandeur_id}, "Réponse à votre demande", f"{e.nom} a pris en compte votre demande.",
                 entreprise=e.slug)
        return Response(demande_data(d, pour_proprietaire=True))

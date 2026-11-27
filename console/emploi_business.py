"""Emploi et Business (`emploi_business.*`) : modération des offres d'emploi, vérification administrative des
fiches de l'annuaire et référentiel unique des compétences / activités (fusion des doublons).

Portée : une offre ou une fiche relève de l'assemblée de son auteur ; sans assemblée (non-fidèle), elle relève
de l'échelon national. Les CV et candidatures ne sont jamais exposés à la modération."""
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from abmci.services.acces import nom
from business.api import fiche_data
from business.api import notifier as notifier_business
from business.models import Entreprise
from emploi.api import alerter, offre_data
from emploi.api import notifier as notifier_emploi
from emploi.models import Offre
from fidele.models import Competence

from .listes import ConsolePagination, tracer
from .views import ConsoleAPIView

PERM = "emploi_business"


def _peut(g, action, eglise_id):
    return g.has(f"{PERM}.{action}", eglise_id) if eglise_id else g.is_national(f"{PERM}.{action}")


class Base(ConsoleAPIView):
    required_permission = f"{PERM}.view"

    def portee(self, qs):
        scope = self.request.grants.eglises_for(f"{PERM}.view")
        return qs if scope is None else qs.filter(eglise_id__in=scope)

    def exiger(self, action, eglise_id):
        if not _peut(self.request.grants, action, eglise_id):
            raise PermissionDenied("Action réservée à la modération de cette assemblée (nationale sans assemblée).")


# ----- Offres d'emploi -----

def _offre(request, o, detail=False):
    data = {**offre_data(o, detail=detail), "statut": o.statut, "statut_label": o.get_statut_display(),
            "recruteur": {"nom": nom(o.recruteur), "email": o.recruteur.email},
            "eglise": {"id": o.eglise_id, "name": o.eglise.name} if o.eglise_id else None,
            "motif_moderation": o.motif_moderation, "modere_par": nom(o.modere_par), "created_at": o.created_at,
            "candidatures": o.nb_candidatures, "droits": {"manage": _peut(request.grants, "manage", o.eglise_id)}}
    if detail and hasattr(o.recruteur, "profil_recruteur"):
        p = o.recruteur.profil_recruteur
        data["profil_recruteur"] = {"organisation": p.organisation, "secteur": p.secteur, "telephone": p.telephone,
                                    "email_contact": p.email_contact,
                                    "entreprise": {"nom": p.entreprise.nom, "statut": p.entreprise.statut}
                                    if p.entreprise_id else None}
    return data


class OffresView(Base):
    def offres(self):
        return self.portee(Offre.objects.select_related("recruteur", "eglise", "modere_par")
                           .prefetch_related("competences").annotate(nb_candidatures=Count("candidatures")))

    def get(self, request):
        p = request.query_params
        qs = self.offres()
        statut = p.get("statut", "moderation")
        if statut in Offre.Statut.values:
            qs = qs.filter(statut=statut)
        if p.get("q"):
            q = p["q"].strip()[:80]
            qs = qs.filter(Q(titre__icontains=q) | Q(organisation__icontains=q) | Q(localisation__icontains=q))
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs.order_by("-updated_at"), request, view=self)
        resp = pagination.get_paginated_response([_offre(request, o) for o in page])
        resp.data["compteurs"] = {r["statut"]: r["n"] for r in self.portee(Offre.objects.all())
                                  .values("statut").annotate(n=Count("id"))}
        return resp


class OffreView(OffresView):
    def get(self, request, pk):
        return Response(_offre(request, get_object_or_404(self.offres(), pk=pk), detail=True))

    def post(self, request, pk):
        action = request.data.get("action")
        motif = str(request.data.get("motif") or "").strip()[:500]
        S = Offre.Statut
        with transaction.atomic():
            o = get_object_or_404(self.portee(Offre.objects.select_for_update()), pk=pk)
            self.exiger("manage", o.eglise_id)
            premiere = o.publie_le is None
            if action == "publier":
                if o.statut != S.MODERATION:
                    return Response({"detail": "Seule une offre en modération peut être publiée."}, status=400)
                o.statut, o.motif_moderation = S.PUBLIEE, ""
                o.publie_le = o.publie_le or timezone.now()
                message = ("Votre offre est publiée", o.titre)
            elif action in ("refuser", "suspendre"):
                if not motif:
                    return Response({"motif": ["Indiquez le motif communiqué au recruteur."]}, status=400)
                attendu = S.MODERATION if action == "refuser" else S.PUBLIEE
                if o.statut != attendu:
                    return Response({"detail": "Statut de l'offre incompatible."}, status=400)
                o.statut = S.REFUSEE if action == "refuser" else S.CLOSE
                o.motif_moderation = motif
                message = ("Votre offre n'a pas été publiée" if action == "refuser" else "Votre offre a été retirée",
                           f"{o.titre} — {motif}")
            else:
                return Response({"action": ["publier, refuser ou suspendre."]}, status=400)
            o.modere_par = request.user
            o.save()
            notifier_emploi({o.recruteur_id}, *message, offre_id=o.pk)
            alertes = alerter(o) if action == "publier" and premiere else 0
        tracer(request, f"offre_emploi_{action}", o, alertes=alertes)
        return Response({**self.get(request, pk).data, "alertes_envoyees": alertes})


# ----- Annuaire Business -----

def _fiche(request, e, detail=False):
    data = fiche_data(request, e, prive=detail)
    data.update({"statut": e.statut, "statut_label": e.get_statut_display(), "motif": e.motif,
                 "proprietaire": {"nom": nom(e.proprietaire), "email": e.proprietaire.email},
                 "eglise": {"id": e.eglise_id, "name": e.eglise.name} if e.eglise_id else None,
                 "verifie_par": nom(e.verifie_par), "verifie_le": e.verifie_le, "created_at": e.created_at,
                 "droits": {"manage": _peut(request.grants, "manage", e.eglise_id)}})
    return data


class FichesView(Base):
    def fiches(self):
        return self.portee(Entreprise.objects.select_related("proprietaire", "eglise", "verifie_par")
                           .prefetch_related("activites", "photos", "prestations"))

    def get(self, request):
        p = request.query_params
        qs = self.fiches()
        statut = p.get("statut", "verification")
        if statut in Entreprise.Statut.values:
            qs = qs.filter(statut=statut)
        if p.get("q"):
            q = p["q"].strip()[:80]
            qs = qs.filter(Q(nom__icontains=q) | Q(ville__icontains=q) | Q(activites__nom__icontains=q)).distinct()
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs.order_by("-updated_at"), request, view=self)
        resp = pagination.get_paginated_response([_fiche(request, e) for e in page])
        resp.data["compteurs"] = {r["statut"]: r["n"] for r in self.portee(Entreprise.objects.all())
                                  .values("statut").annotate(n=Count("id"))}
        return resp


class FicheView(FichesView):
    def get(self, request, pk):
        return Response(_fiche(request, get_object_or_404(self.fiches(), pk=pk), detail=True))

    def post(self, request, pk):
        action = request.data.get("action")
        motif = str(request.data.get("motif") or "").strip()[:500]
        S = Entreprise.Statut
        transitions = {"verifier": ((S.VERIFICATION, S.SUSPENDUE), S.VERIFIEE),
                       "refuser": ((S.VERIFICATION,), S.REFUSEE), "suspendre": ((S.VERIFIEE,), S.SUSPENDUE)}
        if action not in transitions:
            return Response({"action": ["verifier, refuser ou suspendre."]}, status=400)
        if action != "verifier" and not motif:
            return Response({"motif": ["Indiquez le motif communiqué au titulaire."]}, status=400)
        with transaction.atomic():
            e = get_object_or_404(self.portee(Entreprise.objects.select_for_update()), pk=pk)
            self.exiger("manage", e.eglise_id)
            depuis, vers = transitions[action]
            if e.statut not in depuis:
                return Response({"detail": "Statut de la fiche incompatible."}, status=400)
            e.statut, e.motif = vers, "" if action == "verifier" else motif
            e.verifie_par, e.verifie_le = request.user, timezone.now()
            e.save()
            titre = {"verifier": "Votre fiche est vérifiée et publiée", "refuser": "Votre fiche n'a pas été validée",
                     "suspendre": "Votre fiche a été suspendue"}[action]
            notifier_business({e.proprietaire_id}, titre, e.nom + (f" — {motif}" if motif else ""), entreprise=e.slug)
        tracer(request, f"fiche_business_{action}", e)
        return self.get(request, pk)


# ----- Référentiel des compétences / activités -----

def _competence(c):
    return {"id": c.pk, "nom": c.nom, "categorie": c.categorie, "description": c.description,
            "usages": {"entreprises": c.n_entreprises, "offres": c.n_offres, "candidats": c.n_candidats}}


class CompetencesView(Base):
    def competences(self):
        return Competence.objects.annotate(n_entreprises=Count("entreprises", distinct=True),
                                           n_offres=Count("offres", distinct=True),
                                           n_candidats=Count("candidats", distinct=True))

    def get(self, request):
        qs = self.competences()
        q = (request.query_params.get("q") or "").strip()[:80]
        if q:
            qs = qs.filter(Q(nom__icontains=q) | Q(categorie__icontains=q))
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs.order_by("categorie", "nom"), request, view=self)
        resp = pagination.get_paginated_response([_competence(c) for c in page])
        resp.data["droits"] = {"manage": request.grants.is_national(f"{PERM}.manage")}
        return resp

    def post(self, request):
        """Création, ou fusion d'un doublon : {« fusion »: source, « cible »: id}."""
        if not request.grants.is_national(f"{PERM}.manage"):
            raise PermissionDenied("Référentiel commun : gestion nationale.")
        if request.data.get("fusion"):
            with transaction.atomic():
                source = get_object_or_404(Competence, pk=request.data["fusion"])
                cible = get_object_or_404(Competence, pk=request.data.get("cible"))
                if source.pk == cible.pk:
                    return Response({"detail": "Choisissez deux compétences différentes."}, status=400)
                for relation in ("entreprises", "offres", "candidats"):
                    getattr(cible, relation).add(*getattr(source, relation).all())
                tracer(request, "fusion_competence", cible, source=source.pk)
                source.delete()
            return Response(_competence(self.competences().get(pk=cible.pk)))
        libelle = " ".join(str(request.data.get("nom") or "").split())[:100]
        if not libelle:
            return Response({"nom": ["Libellé requis."]}, status=400)
        if Competence.objects.filter(nom__iexact=libelle).exists():
            return Response({"nom": ["Cette compétence existe déjà."]}, status=409)
        c = Competence.objects.create(nom=libelle, categorie=str(request.data.get("categorie") or "Autre")[:50],
                                      description=str(request.data.get("description") or "")[:1000])
        tracer(request, "creation_competence", c)
        return Response(_competence(self.competences().get(pk=c.pk)), status=status.HTTP_201_CREATED)


class CompetenceView(CompetencesView):
    http_method_names = ["patch", "options"]

    def patch(self, request, pk):
        if not request.grants.is_national(f"{PERM}.manage"):
            raise PermissionDenied("Référentiel commun : gestion nationale.")
        c = get_object_or_404(Competence, pk=pk)
        if "nom" in request.data:
            libelle = " ".join(str(request.data["nom"]).split())[:100]
            if not libelle or Competence.objects.filter(nom__iexact=libelle).exclude(pk=pk).exists():
                return Response({"nom": ["Libellé vide ou déjà utilisé (fusionnez plutôt)."]}, status=400)
            c.nom = libelle
        if "categorie" in request.data:
            c.categorie = str(request.data["categorie"] or "Autre")[:50]
        c.save()
        tracer(request, "modification_competence", c)
        return Response(_competence(self.competences().get(pk=pk)))

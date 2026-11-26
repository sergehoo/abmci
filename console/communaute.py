"""Modération du réseau social et gestion des groupes (droits « communaute.* », cloisonnés par assemblée).

Le périmètre d'un contenu est l'assemblée de la publication (celle de l'auteur au moment de publier) ;
un contenu sans assemblée relève du niveau national."""
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from communaute.models import Adhesion, Groupe, Publication, Signalement

from .listes import ConsolePagination, ordonner, tracer
from .views import ConsoleAPIView


def _nom(u):
    return (u.get_full_name() or u.username).strip() if u else None


def _scope_q(grants, perm, champ):
    portee = grants.eglises_for(perm)
    if portee is None:
        return Q()
    return Q(**{f"{champ}__in": portee}) if portee else Q(pk__in=[])


def _masquer(obj, masque, motif, user):
    obj.masque = masque
    obj.masque_motif = motif if masque else ""
    obj.masque_par = user if masque else None
    obj.masque_le = timezone.now() if masque else None
    obj.save(update_fields=["masque", "masque_motif", "masque_par", "masque_le"])


class CommunauteBase(ConsoleAPIView):
    required_permission = "communaute.view"

    def peut(self, action, eglise_id):
        g = self.request.grants
        return g.has(f"communaute.{action}", eglise_id) if eglise_id else g.is_national(f"communaute.{action}")


def _eglise_du_signalement(s):
    if s.publication_id:
        return s.publication.eglise_id
    if s.commentaire_id:
        return s.commentaire.publication.eglise_id
    if s.story_id:
        return s.story.eglise_id
    if s.message_id:  # message privé : assemblée de son auteur
        f = getattr(s.message.auteur, "fidele", None) if s.message.auteur_id else None
        return f.eglise_id if f else None
    f = getattr(s.utilisateur, "fidele", None)
    return f.eglise_id if f else None


class SignalementsView(CommunauteBase):
    def get(self, request):
        g = request.grants
        qs = Signalement.objects.select_related("auteur", "publication__auteur", "commentaire__auteur",
                                                "commentaire__publication", "utilisateur__fidele", "traite_par",
                                                "story__auteur", "message__auteur__fidele")
        portee = g.eglises_for("communaute.view")
        if portee is not None:  # national : aucun filtre (attention : Q() | Q(x) vaudrait Q(x))
            qs = qs.filter(Q(publication__eglise__in=portee) | Q(commentaire__publication__eglise__in=portee)
                           | Q(utilisateur__fidele__eglise__in=portee) | Q(story__eglise__in=portee)
                           | Q(message__auteur__fidele__eglise__in=portee))
        statut = request.query_params.get("statut", Signalement.Statut.OUVERT)
        if statut in Signalement.Statut.values:
            qs = qs.filter(statut=statut)
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs.order_by("-created_at"), request, view=self)
        lignes = []
        for s in page:
            if s.publication_id:
                cible = {"type": "publication", "id": s.publication_id, "auteur": _nom(s.publication.auteur),
                         "texte": s.publication.texte[:500], "masque": s.publication.masque}
            elif s.commentaire_id:
                cible = {"type": "commentaire", "id": s.commentaire_id, "auteur": _nom(s.commentaire.auteur),
                         "texte": s.commentaire.texte[:500], "masque": s.commentaire.masque}
            elif s.story_id:
                cible = {"type": "story", "id": s.story_id, "auteur": _nom(s.story.auteur),
                         "texte": s.story.texte or "(story photo)", "masque": s.story.masque}
            elif s.message_id:
                cible = {"type": "message", "id": s.message_id, "auteur": _nom(s.message.auteur),
                         "texte": s.message.texte[:500] if not s.message.supprime else "(message supprimé)",
                         "masque": s.message.supprime}
            else:
                cible = {"type": "utilisateur", "id": s.utilisateur_id, "auteur": _nom(s.utilisateur), "texte": "",
                         "masque": False}
            lignes.append({"id": s.pk, "motif": s.get_motif_display(), "details": s.details, "statut": s.statut,
                           "statut_label": s.get_statut_display(), "created_at": s.created_at,
                           "signale_par": _nom(s.auteur), "cible": cible, "decision": s.decision,
                           "traite_par": _nom(s.traite_par),
                           "decidable": s.statut == Signalement.Statut.OUVERT
                           and self.peut("manage", _eglise_du_signalement(s))})
        resp = pagination.get_paginated_response(lignes)
        resp.data["ouverts"] = qs.model.objects.filter(pk__in=qs.values("pk"), statut=Signalement.Statut.OUVERT).count()
        return resp


class DecisionSignalementView(CommunauteBase):
    def post(self, request, pk):
        s = get_object_or_404(Signalement.objects.select_related("publication", "commentaire__publication",
                                                                 "utilisateur__fidele", "story",
                                                                 "message__auteur__fidele"), pk=pk)
        if not self.peut("manage", _eglise_du_signalement(s)):
            raise PermissionDenied("Modération non autorisée pour cette assemblée.")
        if s.statut != Signalement.Statut.OUVERT:
            return Response({"detail": "Ce signalement a déjà été traité."}, status=400)
        decision = request.data.get("decision")
        motif = (request.data.get("motif") or "").strip()[:300]
        if decision not in ("masquer", "rejeter"):
            return Response({"decision": ["Décision attendue : masquer ou rejeter."]}, status=400)
        if decision == "masquer" and (s.utilisateur_id or len(motif) < 3):
            return Response({"motif": ["Indiquez le motif du masquage (un compte ne se masque pas : utilisez « sans suite »)."]},
                            status=400)
        cible = s.publication or s.commentaire or s.story
        with transaction.atomic():
            if decision == "masquer":
                if s.message_id:  # message privé : contenu effacé pour tous les participants (trace conservée)
                    m = s.message
                    if m.fichier:
                        m.fichier.delete(save=False)
                    m.supprime, m.texte, m.nom_fichier = True, "", ""
                    m.save(update_fields=["supprime", "texte", "fichier", "nom_fichier"])
                else:
                    _masquer(cible, True, motif, request.user)
            filtre = next({k: getattr(s, k)} for k in ("publication", "commentaire", "story", "message", "utilisateur")
                          if getattr(s, f"{k}_id"))
            # Clôt tous les signalements ouverts sur la même cible
            Signalement.objects.filter(statut=Signalement.Statut.OUVERT, **filtre).update(
                statut=Signalement.Statut.TRAITE if decision == "masquer" else Signalement.Statut.REJETE,
                traite_par=request.user, traite_le=timezone.now(), decision=motif)
        tracer(request, f"signalement_{decision}", s)
        return Response({"id": s.pk, "statut": "traite" if decision == "masquer" else "rejete"})


class PublicationsModerationView(CommunauteBase):
    def get(self, request):
        qs = Publication.objects.filter(_scope_q(request.grants, "communaute.view", "eglise")).select_related(
            "auteur", "groupe", "eglise", "masque_par").annotate(
            nb_commentaires=Count("commentaires", distinct=True), nb_signalements=Count("signalements", distinct=True))
        p = request.query_params
        if p.get("q"):
            qs = qs.filter(Q(texte__icontains=p["q"]) | Q(auteur__first_name__icontains=p["q"])
                           | Q(auteur__last_name__icontains=p["q"]))
        if p.get("masque") in ("0", "1"):
            qs = qs.filter(masque=p["masque"] == "1")
        qs = ordonner(qs, request, {"date": ("created_at",), "signalements": ("nb_signalements",)}, "-date")
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        return pagination.get_paginated_response([{
            "id": x.pk, "auteur": _nom(x.auteur), "texte": x.texte[:500], "images": x.images.count(),
            "groupe": x.groupe.nom if x.groupe_id else None, "eglise": x.eglise.name if x.eglise_id else None,
            "visibilite": x.get_visibilite_display(), "created_at": x.created_at,
            "commentaires": x.nb_commentaires, "signalements": x.nb_signalements, "masque": x.masque,
            "masque_motif": x.masque_motif, "masque_par": _nom(x.masque_par),
            "moderable": self.peut("manage", x.eglise_id)} for x in page])


class PublicationModerationView(CommunauteBase):
    def patch(self, request, pk):
        x = get_object_or_404(Publication, pk=pk)
        if not self.peut("manage", x.eglise_id):
            raise PermissionDenied("Modération non autorisée pour cette assemblée.")
        masque = request.data.get("masque")
        motif = (request.data.get("motif") or "").strip()[:300]
        if not isinstance(masque, bool) or (masque and len(motif) < 3):
            return Response({"motif": ["Indiquez le motif du masquage."]}, status=400)
        _masquer(x, masque, motif, request.user)
        tracer(request, "moderation_publication", x, masque=masque)
        return Response({"id": x.pk, "masque": x.masque})


# ---- Groupes -----------------------------------------------------------------------------------------
class GroupeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Groupe
        fields = ["nom", "description", "categorie", "visibilite", "eglise", "actif"]


def _groupe(g):
    return {"id": g.pk, "nom": g.nom, "description": g.description, "categorie": g.categorie,
            "categorie_label": g.get_categorie_display(), "visibilite": g.visibilite,
            "eglise": {"id": g.eglise_id, "name": g.eglise.name} if g.eglise_id else None, "actif": g.actif,
            "membres": getattr(g, "nb_membres", None), "en_attente": getattr(g, "nb_attente", None)}


class GroupesConsoleView(CommunauteBase):
    def get(self, request):
        # National : tous les groupes ; sinon ceux des assemblées du périmètre (pas les groupes nationaux)
        qs = Groupe.objects.filter(_scope_q(request.grants, "communaute.view", "eglise"))
        qs = qs.select_related("eglise").annotate(
            nb_membres=Count("adhesions", filter=Q(adhesions__statut=Adhesion.Statut.ACTIF), distinct=True),
            nb_attente=Count("adhesions", filter=Q(adhesions__statut=Adhesion.Statut.EN_ATTENTE), distinct=True))
        return Response({"categories": [{"id": k, "name": v} for k, v in Groupe.Categorie.choices],
                         "results": [_groupe(g) for g in qs.order_by("nom")]})

    def post(self, request):
        ser = GroupeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        eglise = ser.validated_data.get("eglise")
        if not self.peut("create", eglise.pk if eglise else None):
            raise PermissionDenied("Création non autorisée pour cette portée.")
        g = ser.save(created_by=request.user)
        tracer(request, "creation_groupe", g)
        return Response(_groupe(g), status=status.HTTP_201_CREATED)


class GroupeConsoleView(CommunauteBase):
    def patch(self, request, pk):
        g = get_object_or_404(Groupe, pk=pk)
        if not self.peut("update", g.eglise_id):
            raise PermissionDenied("Modification non autorisée.")
        if "eglise" in request.data and request.data["eglise"] != g.eglise_id:
            return Response({"eglise": ["La portée d'un groupe ne change pas."]}, status=400)
        ser = GroupeSerializer(g, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        tracer(request, "modification_groupe", g)
        return Response(_groupe(g))


class MembresGroupeView(CommunauteBase):
    def get(self, request, pk):
        g = get_object_or_404(Groupe, pk=pk)
        if not self.peut("view", g.eglise_id):
            raise PermissionDenied()
        return Response([{"id": a.pk, "user": {"id": a.user_id, "name": _nom(a.user), "email": a.user.email},
                          "role": a.role, "statut": a.statut, "created_at": a.created_at}
                         for a in g.adhesions.select_related("user").order_by("statut", "user__last_name")])

    def post(self, request, pk):
        """Ajoute un membre (ou un responsable) par identifiant de compte."""
        g = get_object_or_404(Groupe, pk=pk)
        if not self.peut("update", g.eglise_id):
            raise PermissionDenied()
        user = get_object_or_404(get_user_model(), pk=request.data.get("user") or 0, is_active=True)
        role = request.data.get("role", Adhesion.Role.MEMBRE)
        if role not in Adhesion.Role.values:
            return Response({"role": ["Rôle inconnu."]}, status=400)
        a, _ = Adhesion.objects.update_or_create(groupe=g, user=user, defaults={"role": role,
                                                                              "statut": Adhesion.Statut.ACTIF})
        tracer(request, "membre_groupe", g, user=user.pk, role=role)
        return Response({"id": a.pk, "role": a.role, "statut": a.statut}, status=status.HTTP_201_CREATED)


class AdhesionConsoleView(CommunauteBase):
    def patch(self, request, pk):
        a = get_object_or_404(Adhesion.objects.select_related("groupe"), pk=pk)
        if not self.peut("update", a.groupe.eglise_id):
            raise PermissionDenied()
        if request.data.get("statut") in Adhesion.Statut.values:
            a.statut = request.data["statut"]
        if request.data.get("role") in Adhesion.Role.values:
            a.role = request.data["role"]
        a.save()
        tracer(request, "adhesion_groupe", a.groupe, adhesion=a.pk, statut=a.statut, role=a.role)
        return Response({"id": a.pk, "role": a.role, "statut": a.statut})

    def delete(self, request, pk):
        a = get_object_or_404(Adhesion.objects.select_related("groupe"), pk=pk)
        if not self.peut("update", a.groupe.eglise_id):
            raise PermissionDenied()
        tracer(request, "retrait_groupe", a.groupe, user=a.user_id)
        a.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


"""Solidarité — instruction des demandes d'aide (`solidarite.*` sur l'assemblée).

Chaque consultation de dossier est tracée ; le bénéficiaire n'est informé que du statut et des messages qui
lui sont destinés ; statistiques et export sont anonymisés (numéro de dossier, jamais de nom)."""
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from fidele.models import Fidele
from solidarite.api import notifier
from solidarite.models import Attribution, DemandeAide, Etape

from .listes import ConsolePagination, export_csv, tracer
from .views import ConsoleAPIView


def _nom(u):
    return (u.get_full_name() or u.username).strip() if u else None


class Base(ConsoleAPIView):
    required_permission = "solidarite.view"

    def visibles(self):
        return self.request.grants.filter(DemandeAide.objects.select_related("beneficiaire__user", "eglise", "instructeur"),
                                          "solidarite.view")

    def exiger(self, action, eglise_id):
        if not self.request.grants.has(f"solidarite.{action}", eglise_id):
            raise PermissionDenied("Action non autorisée pour cette assemblée.")


def _ligne(d):
    return {"id": d.pk, "numero": d.numero, "beneficiaire": {"id": d.beneficiaire_id, "nom": _nom(d.beneficiaire.user)},
            "type": d.type, "type_label": d.get_type_display(), "statut": d.statut, "statut_label": d.get_statut_display(),
            "urgence": d.urgence, "eglise": {"id": d.eglise_id, "name": d.eglise.name},
            "instructeur": _nom(d.instructeur), "created_at": d.created_at}


def _detail(request, d):
    g = request.grants
    total_remis = sum(a.montant or 0 for a in d.attributions.all())
    return {
        **_ligne(d), "situation": d.situation, "personnes_foyer": d.personnes_foyer, "montant_demande": d.montant_demande,
        "avis": d.avis, "aide_accordee": d.aide_accordee, "montant_accorde": d.montant_accorde,
        "message": d.motif_decision, "consentement_temoignage": d.consentement_temoignage,
        "decide_par": _nom(d.decide_par), "decide_le": d.decide_le, "total_remis": total_remis,
        "telephone": str(d.beneficiaire.phone) if d.beneficiaire.phone else "",
        "etapes": [{"texte": e.texte, "auteur": _nom(e.auteur), "date": e.created_at, "visible": e.visible_beneficiaire}
                   for e in d.etapes.select_related("auteur")],
        "attributions": [{"id": a.id, "date": a.date, "nature": a.nature, "montant": a.montant, "notes": a.notes,
                          "remis_par": _nom(a.remis_par)} for a in d.attributions.select_related("remis_par")],
        "droits": {a: g.has(f"solidarite.{a}", d.eglise_id) for a in ("update", "manage")},
    }


class CreationSerializer(serializers.Serializer):
    beneficiaire = serializers.IntegerField()
    type = serializers.ChoiceField(choices=DemandeAide.Type.choices)
    situation = serializers.CharField(max_length=5000)
    personnes_foyer = serializers.IntegerField(min_value=1, max_value=50, required=False, allow_null=True, default=None)
    montant_demande = serializers.IntegerField(min_value=0, required=False, allow_null=True, default=None)
    urgence = serializers.BooleanField(default=False)


class DemandesView(Base):
    def get(self, request):
        p = request.query_params
        qs = self.visibles()
        if p.get("statut") in DemandeAide.Statut.values:
            qs = qs.filter(statut=p["statut"])
        elif p.get("vue") == "en_cours":
            qs = qs.filter(statut__in=["deposee", "instruction", "validee"])
        if p.get("type") in DemandeAide.Type.values:
            qs = qs.filter(type=p["type"])
        if p.get("urgence") == "1":
            qs = qs.filter(urgence=True)
        if p.get("q"):
            q = p["q"].strip()
            qs = qs.filter(Q(beneficiaire__user__first_name__icontains=q) | Q(beneficiaire__user__last_name__icontains=q))
        if p.get("export") == "csv":
            if not request.grants.has("solidarite.export"):
                raise PermissionDenied("Export non autorisé.")
            tracer(request, "export_solidarite", None)
            return export_csv("solidarite", ["Dossier", "Type", "Statut", "Urgence", "Déposée le", "Montant accordé",
                                             "Total remis", "Assemblée"],
                              ([d.numero, d.get_type_display(), d.get_statut_display(), "oui" if d.urgence else "non",
                                timezone.localtime(d.created_at).strftime("%d/%m/%Y"), d.montant_accorde or "",
                                d.remis or 0, d.eglise.name]
                               for d in qs.annotate(remis=Sum("attributions__montant"))))
        qs = qs.order_by("-urgence", "-created_at")
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        resp = pagination.get_paginated_response([_ligne(d) for d in page])
        resp.data["a_instruire"] = self.visibles().filter(statut="deposee").count()
        return resp

    def post(self, request):
        """Dépôt par l'accueil pour un fidèle (personne sans téléphone, par exemple)."""
        ser = CreationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        f = get_object_or_404(request.grants.filter(Fidele.objects.exclude(is_deleted=1), "fideles.view"),
                              pk=v["beneficiaire"])
        if not f.eglise_id:
            return Response({"beneficiaire": ["Ce fidèle n'est rattaché à aucune assemblée."]}, status=400)
        self.exiger("create", f.eglise_id)
        d = DemandeAide.objects.create(beneficiaire=f, deposee_par=request.user, eglise_id=f.eglise_id, type=v["type"],
                                       situation=v["situation"], personnes_foyer=v["personnes_foyer"],
                                       montant_demande=v["montant_demande"], urgence=v["urgence"])
        Etape.objects.create(demande=d, auteur=request.user, texte="Demande déposée par l'accueil.", visible_beneficiaire=True)
        tracer(request, "depot_demande_aide", d)
        return Response(_detail(request, self.visibles().get(pk=d.pk)), status=status.HTTP_201_CREATED)


class ActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["prendre", "avis", "valider", "refuser", "attribuer", "cloturer", "note"])
    texte = serializers.CharField(max_length=5000, required=False, allow_blank=True, default="")
    aide_accordee = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    montant = serializers.IntegerField(min_value=0, required=False, allow_null=True, default=None)
    date = serializers.DateField(required=False)
    visible = serializers.BooleanField(default=False)


class DemandeView(Base):
    def get(self, request, pk):
        d = get_object_or_404(self.visibles(), pk=pk)
        tracer(request, "consultation_demande_aide", d)  # tracée, sans le contenu
        return Response(_detail(request, d))

    def post(self, request, pk):
        ser = ActionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        action = v["action"]
        S = DemandeAide.Statut
        message = None
        with transaction.atomic():
            d = get_object_or_404(self.visibles().select_for_update(of=("self",)), pk=pk)
            self.exiger("manage" if action in ("valider", "refuser") else "update", d.eglise_id)
            etape = None
            if action == "prendre":
                if d.statut not in (S.DEPOSEE, S.INSTRUCTION):
                    return Response({"detail": "Dossier déjà décidé."}, status=400)
                d.statut, d.instructeur = S.INSTRUCTION, request.user
                etape = ("Votre demande est en cours d'étude.", True)
                message = ("Demande d'aide en cours d'étude", f"Dossier {d.numero}")
            elif action == "avis":
                d.avis = v["texte"]
                etape = ("Avis d'instruction mis à jour.", False)
            elif action in ("valider", "refuser"):
                if d.statut not in (S.DEPOSEE, S.INSTRUCTION):
                    return Response({"detail": "Dossier déjà décidé."}, status=400)
                if action == "valider" and not v["aide_accordee"].strip():
                    return Response({"aide_accordee": ["Précisez l'aide accordée."]}, status=400)
                d.statut = S.VALIDEE if action == "valider" else S.REFUSEE
                d.aide_accordee = v["aide_accordee"].strip() if action == "valider" else ""
                d.montant_accorde = v["montant"] if action == "valider" else None
                d.motif_decision, d.decide_par, d.decide_le = v["texte"].strip()[:500], request.user, timezone.now()
                etape = ("Aide accordée." if action == "valider" else "Demande non retenue.", True)
                message = ("Votre demande d'aide a été étudiée", f"Dossier {d.numero} : consultez la réponse.")
            elif action == "attribuer":
                if d.statut not in (S.VALIDEE, S.ATTRIBUEE):
                    return Response({"detail": "L'aide doit d'abord être accordée."}, status=400)
                nature = v["aide_accordee"].strip() or d.aide_accordee
                Attribution.objects.create(demande=d, date=v.get("date") or timezone.localdate(), nature=nature,
                                           montant=v["montant"], remis_par=request.user, notes=v["texte"][:500])
                d.statut = S.ATTRIBUEE
                etape = (f"Aide remise : {nature}.", True)
                message = ("Votre aide est disponible / remise", f"Dossier {d.numero}")
            elif action == "cloturer":
                d.statut = S.CLOTUREE
                etape = ("Dossier clôturé.", True)
            elif action == "note":
                if not v["texte"].strip():
                    return Response({"texte": ["Note vide."]}, status=400)
                etape = (v["texte"].strip(), v["visible"])
                if v["visible"]:
                    message = ("Nouveau message sur votre demande d'aide", f"Dossier {d.numero}")
            d.save()
            if etape:
                Etape.objects.create(demande=d, auteur=request.user, texte=etape[0], visible_beneficiaire=etape[1])
        tracer(request, f"demande_aide_{action}", d)
        if message:
            notifier({d.beneficiaire.user_id}, *message, d)
        return Response(_detail(request, self.visibles().get(pk=pk)))


class StatistiquesView(Base):
    """Agrégats anonymes : par statut, par type, montants accordés et remis, foyers aidés."""

    def get(self, request):
        qs = self.visibles()
        annee = request.query_params.get("annee")
        if annee and annee.isdigit():
            qs = qs.filter(created_at__year=int(annee))
        attributions = Attribution.objects.filter(demande__in=qs)
        return Response({
            "par_statut": {r["statut"]: r["n"] for r in qs.values("statut").annotate(n=Count("id"))},
            "par_type": [{"type": dict(DemandeAide.Type.choices)[r["type"]], "n": r["n"]}
                         for r in qs.values("type").annotate(n=Count("id")).order_by("-n")],
            "montant_accorde": qs.aggregate(t=Sum("montant_accorde"))["t"] or 0,
            "montant_remis": attributions.aggregate(t=Sum("montant"))["t"] or 0,
            "remises": attributions.count(),
            "foyers_aides": attributions.values("demande__beneficiaire").distinct().count(),
        })

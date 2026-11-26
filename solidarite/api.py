"""Alliance Solidarité — côté membre (application en JWT ; portail en session) : déposer une demande d'aide
et suivre son dossier (étapes et remises qui lui sont destinées seulement). Flag « solidarite »."""
import logging

from django.db import transaction
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rbac.services import flags_for, utilisateurs_avec

from .models import DemandeAide, Etape

logger = logging.getLogger(__name__)
MAX_EN_COURS = 3


def notifier(ids, titre, corps, demande):
    """Notification sans aucun détail du dossier (identité et situation protégées)."""
    ids = {i for i in ids if i}
    if not ids:
        return

    def envoyer():
        try:
            from abmci.services.notifications import push_inapp_notification
            push_inapp_notification(ids, type="SOLIDARITE", title=titre, body=corps,
                                    data={"type": "SOLIDARITE", "demande_id": str(demande.pk)})
        except Exception:
            logger.exception("Notification solidarité non envoyée (#%s)", demande.pk)

    transaction.on_commit(envoyer)


def presenter_membre(d):
    return {
        "id": d.pk, "numero": d.numero, "type": d.type, "type_label": d.get_type_display(),
        "statut": d.statut, "statut_label": d.get_statut_display(), "urgence": d.urgence,
        "situation": d.situation, "created_at": d.created_at,
        "aide_accordee": d.aide_accordee if d.statut in ("validee", "attribuee", "cloturee") else "",
        "message": d.motif_decision,
        "etapes": [{"texte": e.texte, "date": e.created_at} for e in d.etapes.all() if e.visible_beneficiaire],
        "remises": [{"date": a.date, "nature": a.nature} for a in d.attributions.all()],
    }


class DemandeSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=DemandeAide.Type.choices)
    situation = serializers.CharField(max_length=5000)
    personnes_foyer = serializers.IntegerField(min_value=1, max_value=50, required=False, allow_null=True, default=None)
    montant_demande = serializers.IntegerField(min_value=0, max_value=100_000_000, required=False, allow_null=True,
                                               default=None)
    urgence = serializers.BooleanField(default=False)
    consentement_temoignage = serializers.BooleanField(default=False)


class MesDemandesView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "portail-entraide"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not flags_for(request.user).get("solidarite"):
            raise PermissionDenied("Alliance Solidarité n'est pas encore ouverte pour votre assemblée.")
        f = getattr(request.user, "fidele", None)
        if not f or not f.eglise_id:
            raise PermissionDenied("Rattachez d'abord votre compte à une assemblée.")
        self.fidele = f

    def get(self, request):
        qs = (DemandeAide.objects.filter(beneficiaire=self.fidele)
              .prefetch_related("etapes", "attributions")[:30])
        return Response({"types": [{"id": k, "nom": v} for k, v in DemandeAide.Type.choices],
                         "demandes": [presenter_membre(d) for d in qs]})

    def post(self, request):
        ser = DemandeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if DemandeAide.objects.filter(beneficiaire=self.fidele, statut__in=["deposee", "instruction"]).count() >= MAX_EN_COURS:
            return Response({"detail": "Vous avez déjà des demandes en cours d'instruction."}, status=400)
        v = ser.validated_data
        d = DemandeAide.objects.create(beneficiaire=self.fidele, deposee_par=request.user, eglise_id=self.fidele.eglise_id,
                                       type=v["type"], situation=v["situation"].strip(), personnes_foyer=v["personnes_foyer"],
                                       montant_demande=v["montant_demande"], urgence=v["urgence"],
                                       consentement_temoignage=v["consentement_temoignage"])
        Etape.objects.create(demande=d, auteur=request.user, texte="Demande déposée.", visible_beneficiaire=True)
        notifier(utilisateurs_avec("solidarite.view", d.eglise_id) - {request.user.pk},
                 "Nouvelle demande d'aide" + (" urgente" if d.urgence else ""), f"Dossier {d.numero} à instruire.", d)
        d = DemandeAide.objects.prefetch_related("etapes", "attributions").get(pk=d.pk)
        return Response(presenter_membre(d), status=status.HTTP_201_CREATED)

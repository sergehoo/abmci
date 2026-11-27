"""API v2 Alliance ID.

Mobile (JWT) : ma carte, mes demandes de rattachement.
Console (session) : vérification d'une carte, file des rattachements, gestion de la carte d'un fidèle."""
import logging

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from console.listes import ConsolePagination, tracer
from console.views import ConsoleAPIView
from fidele.models import Eglise, Fidele
from fidele.transferts import transferer_fidele

from .models import AllianceId, DemandeRattachement

logger = logging.getLogger(__name__)


def _nom(u):
    return (u.get_full_name() or u.username).strip() if u else None


def _identite(request, carte):
    u = carte.user
    f = getattr(u, "fidele", None)
    return {
        "numero": carte.numero,
        "statut": carte.statut,
        "nom": _nom(u),
        "photo": request.build_absolute_uri(f.photo.url) if f and f.photo else None,
        "eglise": {"id": f.eglise_id, "name": f.eglise.name} if f and f.eglise_id else None,
        "statut_membre": f.statut if f else None,
        "membre_depuis": (f.date_entree or (f.created_at.date() if f.created_at else None)) if f else None,
    }


def _notifier(user_id, titre, corps):
    try:
        from abmci.services.notifications import push_inapp_notification
        push_inapp_notification([user_id], type="ALLIANCE_ID", title=titre, body=corps, data={"type": "ALLIANCE_ID"})
    except Exception:  # la décision reste enregistrée même si la notification échoue
        logger.exception("Notification de rattachement non envoyée (utilisateur #%s)", user_id)


def _demande(d):
    return {"id": d.pk, "eglise": {"id": d.eglise_id, "name": d.eglise.name}, "message": d.message,
            "statut": d.statut, "statut_label": d.get_statut_display(), "created_at": d.created_at,
            "traite_le": d.traite_le, "motif_refus": d.motif_refus}


# ---- Mobile -------------------------------------------------------------------------------------------
class MaCarteView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        carte = AllianceId.pour(request.user)
        return Response({**_identite(request, carte), "qr": carte.jeton_qr(), "version": carte.version_carte})


class DemandeSerializer(serializers.Serializer):
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all())
    message = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class MesRattachementsView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "communaute-ecriture"

    def get(self, request):
        qs = DemandeRattachement.objects.filter(user=request.user).select_related("eglise")[:20]
        return Response([_demande(d) for d in qs])

    def post(self, request):
        ser = DemandeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        eglise = ser.validated_data["eglise"]
        f = getattr(request.user, "fidele", None)
        if f and f.eglise_id == eglise.pk:
            return Response({"eglise": ["Vous êtes déjà rattaché(e) à cette assemblée."]}, status=400)
        try:
            with transaction.atomic():
                d = DemandeRattachement.objects.create(user=request.user, eglise=eglise,
                                                       message=ser.validated_data["message"].strip())
        except IntegrityError:
            return Response({"detail": "Une demande est déjà en attente : annulez-la pour en faire une autre."},
                            status=400)
        return Response(_demande(d), status=status.HTTP_201_CREATED)


class AnnulerRattachementView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        d = get_object_or_404(DemandeRattachement, pk=pk, user=request.user, statut=DemandeRattachement.Statut.EN_ATTENTE)
        d.statut = DemandeRattachement.Statut.ANNULEE
        d.save(update_fields=["statut"])
        return Response(_demande(d))


# ---- Console ------------------------------------------------------------------------------------------
class VerifierCarteView(ConsoleAPIView):
    """Contrôle d'une carte présentée (accueil, événement) : identité imprimée sur la carte, rien de plus."""
    required_permission = "fideles.view"
    throttle_scope = "alliance-verification"

    def post(self, request):
        carte, refus = AllianceId.verifier(request.data.get("qr"))
        tracer(request, "verification_carte", carte, valide=refus is None)
        if carte is None:
            return Response({"valide": False, "motif": refus})
        return Response({"valide": refus is None, "motif": refus, **_identite(request, carte)})


class RattachementsConsoleView(ConsoleAPIView):
    required_permission = "fideles.view"

    def get(self, request):
        qs = request.grants.filter(DemandeRattachement.objects.select_related("user__fidele__eglise", "eglise",
                                                                              "traite_par"), "fideles.view")
        statut = request.query_params.get("statut", DemandeRattachement.Statut.EN_ATTENTE)
        if statut in DemandeRattachement.Statut.values:
            qs = qs.filter(statut=statut)
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        g = request.grants
        return pagination.get_paginated_response([{
            **_demande(d),
            "demandeur": {"id": d.user_id, "name": _nom(d.user), "email": d.user.email,
                          "fidele": getattr(getattr(d.user, "fidele", None), "pk", None),
                          "eglise_actuelle": d.user.fidele.eglise.name
                          if getattr(d.user, "fidele", None) and d.user.fidele.eglise_id else None},
            "traite_par": _nom(d.traite_par),
            "decidable": d.statut == DemandeRattachement.Statut.EN_ATTENTE and g.has("fideles.update", d.eglise_id),
        } for d in page])


class DecisionRattachementView(ConsoleAPIView):
    required_permission = "fideles.update"

    def post(self, request, pk, decision):
        d = get_object_or_404(DemandeRattachement.objects.select_related("user", "eglise"), pk=pk)
        if not request.grants.has("fideles.update", d.eglise_id):
            raise PermissionDenied("Seuls les responsables de l'assemblée demandée peuvent décider.")
        if d.statut != DemandeRattachement.Statut.EN_ATTENTE:
            return Response({"detail": "Cette demande a déjà été traitée."}, status=400)
        motif = (request.data.get("motif") or "").strip()[:300]
        if decision == "refuser" and len(motif) < 3:
            return Response({"motif": ["Indiquez le motif du refus (communiqué au demandeur)."]}, status=400)
        with transaction.atomic():
            if decision == "accepter":
                fidele, _ = Fidele.objects.get_or_create(user=d.user)
                if fidele.eglise_id is None:
                    fidele.eglise = d.eglise
                    fidele._history_user = request.user
                    fidele.save()
                elif fidele.eglise_id != d.eglise_id:
                    transferer_fidele(fidele, d.eglise, f"Rattachement demandé par le fidèle. {d.message}".strip(),
                                      request.user)
                d.statut = DemandeRattachement.Statut.ACCEPTEE
            else:
                d.statut = DemandeRattachement.Statut.REFUSEE
                d.motif_refus = motif
            d.traite_par, d.traite_le = request.user, timezone.now()
            d.save()
        tracer(request, f"rattachement_{decision}", d)
        transaction.on_commit(lambda: _notifier(
            d.user_id, "Demande de rattachement",
            f"Votre rattachement à {d.eglise.name} est accepté." if decision == "accepter"
            else f"Votre demande de rattachement à {d.eglise.name} n'a pas été retenue : {motif}"))
        return Response(_demande(d))


class CarteFideleView(ConsoleAPIView):
    """Réémettre (révoque les anciennes cartes), suspendre ou réactiver la carte d'un fidèle."""
    required_permission = "fideles.update"

    def post(self, request, pk):
        fidele = get_object_or_404(request.grants.filter(Fidele.objects.select_related("user"), "fideles.view"), pk=pk)
        g = request.grants
        if not (g.has("fideles.update", fidele.eglise_id) if fidele.eglise_id else g.is_national("fideles.update")):
            raise PermissionDenied("Action non autorisée sur ce fidèle.")
        carte = AllianceId.pour(fidele.user)
        action = request.data.get("action")
        if action == "reemettre":
            carte.version_carte += 1
        elif action == "suspendre":
            carte.statut = AllianceId.Statut.SUSPENDU
        elif action == "reactiver":
            carte.statut = AllianceId.Statut.ACTIF
        else:
            return Response({"action": ["Action attendue : reemettre, suspendre ou reactiver."]}, status=400)
        carte._history_user = request.user
        carte.save()
        tracer(request, f"carte_{action}", carte)
        return Response({"numero": carte.numero, "statut": carte.statut, "version": carte.version_carte})


# ---- Doublons (console) -------------------------------------------------------------------------------
def _resume(request, f):
    carte = AllianceId.pour(f.user)
    return {"fidele": f.pk, "user": f.user_id, "nom": _nom(f.user), "email": f.user.email,
            "telephone": str(f.phone) if f.phone else None, "naissance": f.birthdate,
            "eglise": f.eglise.name if f.eglise_id else None, "inscrit_le": f.created_at,
            "derniere_connexion": f.user.last_login, "numero": carte.numero}


class DoublonsView(ConsoleAPIView):
    required_permission = "fideles.view"

    def get(self, request):
        from .doublons import candidats
        fideles = request.grants.filter(Fidele.objects.exclude(is_deleted=1).select_related("user", "eglise"),
                                        "fideles.view")
        return Response([{"a": _resume(request, a), "b": _resume(request, b), "score": score, "raisons": raisons}
                         for a, b, score, raisons in candidats(list(fideles))])


class DecisionDoublonView(ConsoleAPIView):
    required_permission = "fideles.update"

    def _peut(self, request, f):
        g = request.grants
        return g.has("fideles.update", f.eglise_id) if f.eglise_id else g.is_national("fideles.update")

    def post(self, request):
        from .models import DecisionDoublon
        visibles = request.grants.filter(Fidele.objects.select_related("user"), "fideles.view")
        fa = get_object_or_404(visibles, user_id=request.data.get("a") or 0)
        fb = get_object_or_404(visibles, user_id=request.data.get("b") or 0)
        if fa.pk == fb.pk or not (self._peut(request, fa) and self._peut(request, fb)):
            raise PermissionDenied("Décision réservée aux responsables des deux fiches.")
        a, b = sorted((fa, fb), key=lambda f: f.user_id)
        decision = request.data.get("decision")
        note = (request.data.get("note") or "")[:300]
        if decision == DecisionDoublon.Decision.DISTINCTS:
            d, _ = DecisionDoublon.objects.update_or_create(user_a=a.user, user_b=b.user, defaults={
                "decision": decision, "principal": None, "par": request.user, "note": note})
        elif decision == DecisionDoublon.Decision.RAPPROCHES:
            principal = a if str(request.data.get("principal")) == str(a.user_id) else (
                b if str(request.data.get("principal")) == str(b.user_id) else None)
            if principal is None:
                return Response({"principal": ["Choisissez le compte à conserver."]}, status=400)
            doublon = b if principal is a else a
            if doublon.user_id == request.user.pk:
                raise PermissionDenied("Vous ne pouvez pas désactiver votre propre compte.")
            with transaction.atomic():
                d, _ = DecisionDoublon.objects.update_or_create(user_a=a.user, user_b=b.user, defaults={
                    "decision": decision, "principal": principal.user, "par": request.user, "note": note})
                doublon.user.is_active = False  # connexion impossible ; données conservées
                doublon.user.save(update_fields=["is_active"])
                carte = AllianceId.pour(doublon.user)
                carte.statut = AllianceId.Statut.SUSPENDU
                carte._history_user = request.user
                carte.save()
        else:
            return Response({"decision": ["Décision attendue : distincts ou rapproches."]}, status=400)
        tracer(request, f"doublon_{decision}", d, a=a.user_id, b=b.user_id)
        return Response({"id": d.pk, "decision": d.decision}, status=status.HTTP_201_CREATED)


class DecisionsDoublonsView(ConsoleAPIView):
    required_permission = "fideles.update"

    def get(self, request, pk=None):
        if pk is not None:
            return Response({"detail": "Méthode non autorisée."}, status=405)
        return self.liste(request)

    def liste(self, request):
        from .models import DecisionDoublon
        qs = DecisionDoublon.objects.select_related("user_a", "user_b", "principal", "par")[:100]
        visibles = set(request.grants.filter(Fidele.objects.all(), "fideles.view").values_list("user_id", flat=True))
        return Response([{"id": d.pk, "decision": d.decision, "decision_label": d.get_decision_display(),
                          "a": _nom(d.user_a), "b": _nom(d.user_b), "principal": _nom(d.principal) if d.principal_id else None,
                          "par": _nom(d.par), "le": d.le, "note": d.note}
                         for d in qs if d.user_a_id in visibles or d.user_b_id in visibles])

    def delete(self, request, pk):
        """Annule une décision ; un rapprochement réactive le compte désactivé et sa carte."""
        from .models import DecisionDoublon
        d = get_object_or_404(DecisionDoublon.objects.select_related("user_a", "user_b"), pk=pk)
        for u in (d.user_a, d.user_b):
            f = getattr(u, "fidele", None)
            if f and not (request.grants.has("fideles.update", f.eglise_id) if f.eglise_id
                          else request.grants.is_national("fideles.update")):
                raise PermissionDenied("Annulation réservée aux responsables des deux fiches.")
        with transaction.atomic():
            if d.decision == DecisionDoublon.Decision.RAPPROCHES and d.principal_id:
                doublon = d.user_b if d.principal_id == d.user_a_id else d.user_a
                doublon.is_active = True
                doublon.save(update_fields=["is_active"])
                AllianceId.objects.filter(user=doublon).update(statut=AllianceId.Statut.ACTIF)
            tracer(request, "doublon_annulation", d)
            d.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

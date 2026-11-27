"""Finances (`finances.*`) : dons et offrandes — liste filtrée, totaux, rapprochement Paystack et export.

Périmètre : national (toutes assemblées) ou assemblées du donateur pour un responsable local. Les dons anonymes
n'affichent jamais le nom du donateur. Rapprochement : un don « en attente » depuis plus de 24 h est signalé
« à vérifier » (paiement abandonné ou webhook non reçu) ; la référence permet le contrôle dans Paystack."""
from datetime import datetime, time, timedelta

from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from fidele.models import Donation, DonationCategory

from .listes import ConsolePagination, export_csv, ordonner, tracer
from .views import ConsoleAPIView

STATUTS = {"success": "Confirmé", "pending": "En attente", "failed": "Échoué", "abandoned": "Abandonné"}
DELAI_VERIFICATION = timedelta(hours=24)


def _date(valeur, fin=False):
    try:
        d = datetime.strptime(valeur, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    return timezone.make_aware(datetime.combine(d, time.max if fin else time.min))


class DonsView(ConsoleAPIView):
    required_permission = "finances.view"

    def queryset(self, request):
        scope = request.grants.eglises_for("finances.view")
        qs = Donation.objects.select_related("category", "campagne", "user", "user__fidele__eglise")
        if scope is not None:
            qs = qs.filter(Q(user__fidele__eglise_id__in=scope) | Q(campagne__eglise_id__in=scope))
        p = request.query_params
        if p.get("statut") in STATUTS:
            qs = qs.filter(status=p["statut"])
        if p.get("a_verifier") == "1":
            qs = qs.filter(status="pending", created_at__lt=timezone.now() - DELAI_VERIFICATION)
        if p.get("categorie"):
            qs = qs.filter(category_id=p["categorie"]) if p["categorie"].isdigit() else qs.none()
        if p.get("eglise", "").isdigit():
            qs = qs.filter(Q(user__fidele__eglise_id=p["eglise"]) | Q(campagne__eglise_id=p["eglise"]))
        if _date(p.get("du")):
            qs = qs.filter(created_at__gte=_date(p["du"]))
        if _date(p.get("au")):
            qs = qs.filter(created_at__lte=_date(p["au"], fin=True))
        if p.get("q"):
            q = p["q"].strip()
            qs = qs.filter(Q(reference__icontains=q) | Q(user__first_name__icontains=q, anonymous=False)
                           | Q(user__last_name__icontains=q, anonymous=False))
        return qs

    @staticmethod
    def donateur(d):
        if d.anonymous or d.user_id is None:
            return "Anonyme"
        return d.user.get_full_name() or d.user.username

    def ligne(self, d):
        eglise = getattr(getattr(d.user, "fidele", None), "eglise", None) if d.user_id else None
        return {
            "id": d.pk, "reference": d.reference, "donateur": self.donateur(d), "anonyme": d.anonymous,
            "categorie": d.category.name, "campagne": d.campagne.titre if d.campagne_id else None,
            "eglise": eglise.name if eglise else None, "montant": d.amount, "devise": d.currency,
            "recurrence": d.recurrence, "statut": d.status, "statut_label": STATUTS.get(d.status, d.status),
            "cree_le": d.created_at, "paye_le": d.paid_at,
            "a_verifier": d.status == "pending" and d.created_at < timezone.now() - DELAI_VERIFICATION,
        }

    def get(self, request):
        qs = self.queryset(request)
        if request.query_params.get("export") == "csv":
            if not request.grants.has("finances.export"):
                raise PermissionDenied("Export réservé aux personnes habilitées (finances.export).")
            tracer(request, "export_dons", None, total=qs.count())
            lignes = [(timezone.localtime(d.created_at).strftime("%d/%m/%Y %H:%M"),
                       timezone.localtime(d.paid_at).strftime("%d/%m/%Y %H:%M") if d.paid_at else "",
                       d.reference, self.donateur(d), d.category.name, d.campagne.titre if d.campagne_id else "",
                       d.amount, d.currency, STATUTS.get(d.status, d.status))
                      for d in qs.order_by("-created_at")]
            return export_csv("dons", ["Créé le", "Payé le", "Référence", "Donateur", "Nature", "Campagne",
                                       "Montant", "Devise", "Statut"], lignes)
        totaux = {s: {"nombre": 0, "montant": 0} for s in STATUTS}
        for t in qs.values("status").annotate(nombre=Count("id"), montant=Sum("amount")):
            totaux.setdefault(t["status"], {"nombre": 0, "montant": 0}).update(nombre=t["nombre"], montant=t["montant"] or 0)
        a_verifier = qs.filter(status="pending", created_at__lt=timezone.now() - DELAI_VERIFICATION).count()
        qs = ordonner(qs, request, {"date": ["created_at"], "montant": ["amount"], "statut": ["status"]}, "-date")
        page = ConsolePagination()
        resultats = page.paginate_queryset(qs, request, view=self)
        reponse = page.get_paginated_response([self.ligne(d) for d in resultats])
        reponse.data.update({
            "totaux": totaux, "a_verifier": a_verifier,
            "categories": list(DonationCategory.objects.values("id", "name").order_by("name")),
            "statuts": [{"code": k, "label": v} for k, v in STATUTS.items()],
            "peut_exporter": request.grants.has("finances.export"),
        })
        return reponse

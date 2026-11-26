"""Rapports périodiques par assemblée (cahier : Rapports — statistiques, rapports périodiques, exports).

Chaque colonne n'apparaît que si l'utilisateur a la permission du module concerné sur l'assemblée ;
les assemblées listées sont celles du périmètre « rapports.view »."""
from datetime import datetime, time, timedelta

from django.db.models import Count, Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from event.models import Evenement, ParticipationEvenement
from fidele.models import Donation, Eglise, Fidele, PrayerRequest, TransferHistory
from formation.models import FormationInscription

from .listes import export_csv, tracer
from .views import ConsoleAPIView

COLONNES = [
    # code, libellé, permission du module
    ("fideles", "Fidèles (fin de période)", "fideles.view"),
    ("nouveaux", "Nouveaux fidèles", "fideles.view"),
    ("transferts_entrants", "Transferts entrants", "fideles.view"),
    ("transferts_sortants", "Transferts sortants", "fideles.view"),
    ("evenements", "Événements", "evenements.view"),
    ("participations", "Participations", "evenements.view"),
    ("presences", "Présences confirmées", "evenements.view"),
    ("inscriptions_formation", "Inscriptions en formation", "formation.view"),
    ("prieres", "Demandes de prière", "pastorale.view"),
    ("dons", "Dons confirmés (XOF)", "finances.view"),
]


def _compte(qs, champ):
    return dict(qs.values(champ).annotate(n=Count("id")).values_list(champ, "n"))


class RapportAssembleesView(ConsoleAPIView):
    required_permission = "rapports.view"

    def periode(self, request):
        aujourd_hui = timezone.localdate()
        debut = parse_date(request.query_params.get("debut") or "") or aujourd_hui.replace(day=1)
        fin = parse_date(request.query_params.get("fin") or "") or aujourd_hui
        if fin < debut:
            raise serializers.ValidationError({"fin": "La fin doit suivre le début."})
        if (fin - debut).days > 366:
            raise serializers.ValidationError({"fin": "Période d'un an au plus."})
        tz = timezone.get_current_timezone()
        return debut, fin, timezone.make_aware(datetime.combine(debut, time.min), tz), \
            timezone.make_aware(datetime.combine(fin + timedelta(days=1), time.min), tz)

    def calculer(self, request):
        g = request.grants
        debut, fin, t0, t1 = self.periode(request)
        portee = g.eglises_for("rapports.view")
        eglises = list((Eglise.objects.all() if portee is None else Eglise.objects.filter(pk__in=portee))
                       .order_by("name"))
        ids = [e.pk for e in eglises]
        colonnes = [(c, l, p) for c, l, p in COLONNES if any(g.has(p, i) for i in ids)]

        membres = Fidele.objects.exclude(is_deleted=1).exclude(sortie=1).filter(eglise_id__in=ids)
        evts = Evenement.objects.filter(eglise_id__in=ids, date_debut__gte=t0, date_debut__lt=t1)
        part = ParticipationEvenement.objects.filter(evenement__eglise_id__in=ids, evenement__date_debut__gte=t0,
                                                     evenement__date_debut__lt=t1)
        mesures = {
            "fideles": _compte(membres.filter(created_at__lt=t1), "eglise"),
            "nouveaux": _compte(membres.filter(created_at__gte=t0, created_at__lt=t1), "eglise"),
            "transferts_entrants": _compte(TransferHistory.objects.filter(
                nouvelle_eglise_id__in=ids, date_transfert__gte=t0, date_transfert__lt=t1), "nouvelle_eglise"),
            "transferts_sortants": _compte(TransferHistory.objects.filter(
                ancienne_eglise_id__in=ids, date_transfert__gte=t0, date_transfert__lt=t1), "ancienne_eglise"),
            "evenements": _compte(evts, "eglise"),
            "participations": _compte(part, "evenement__eglise"),
            "presences": _compte(part.filter(qr_code_scanned=True), "evenement__eglise"),
            "inscriptions_formation": _compte(FormationInscription.objects.filter(
                fidele__eglise_id__in=ids, date_inscription__gte=t0, date_inscription__lt=t1), "fidele__eglise"),
            "prieres": _compte(PrayerRequest.objects.filter(
                user__fidele__eglise_id__in=ids, created_at__gte=t0, created_at__lt=t1), "user__fidele__eglise"),
            "dons": dict(Donation.objects.filter(status="success", currency="XOF", paid_at__gte=t0, paid_at__lt=t1,
                                                 user__fidele__eglise_id__in=ids)
                         .values("user__fidele__eglise").annotate(t=Sum("amount"))
                         .values_list("user__fidele__eglise", "t")),
        }
        lignes = []
        for e in eglises:
            ligne = {"eglise": {"id": e.pk, "name": e.name or f"Assemblée {e.pk}"}}
            for code, _l, perm in colonnes:
                ligne[code] = mesures[code].get(e.pk, 0) if g.has(perm, e.pk) else None  # None : non autorisé
            lignes.append(ligne)
        totaux = {c: sum(l[c] for l in lignes if l[c] is not None) for c, _l, _p in colonnes}
        return {"debut": debut, "fin": fin, "colonnes": [{"code": c, "label": l} for c, l, _p in colonnes],
                "lignes": lignes, "totaux": totaux}

    def get(self, request):
        rapport = self.calculer(request)
        if request.query_params.get("export") == "csv":
            if not request.grants.has("rapports.export"):
                raise PermissionDenied("Export des rapports non autorisé.")
            tracer(request, "export_rapport_assemblees", debut=str(rapport["debut"]), fin=str(rapport["fin"]))
            codes = [c["code"] for c in rapport["colonnes"]]
            lignes = [[l["eglise"]["name"], *[("" if l[c] is None else l[c]) for c in codes]] for l in rapport["lignes"]]
            lignes.append(["Total", *[rapport["totaux"][c] for c in codes]])
            return export_csv(f"rapport-assemblees-{rapport['debut']:%Y%m%d}",
                              ["Assemblée", *[c["label"] for c in rapport["colonnes"]]], lignes)
        return Response(rapport)

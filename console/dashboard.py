"""Indicateurs du tableau de bord : uniquement des données réelles, chacune soumise à la permission
de son module et restreinte aux assemblées autorisées (aucune fuite inter-assemblées)."""
from datetime import timedelta

from django.db.models import Count, Sum
from django.db.models.functions import TruncMonth
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from event.models import Evenement, ParticipationEvenement
from fidele.models import (AccountDeletionRequest, Department, Donation, Eglise, EntretienPastoral, Fidele,
                           PrayerRequest, ProblemReport)
from formation.models import FormationInscription
from rbac.services import NATIONAL

PERIODES = (7, 30, 90, 365)
OUVERTS = (ProblemReport.Status.OPEN, ProblemReport.Status.IN_PROGRESS, ProblemReport.Status.ON_HOLD)


def _url(name, *args):
    try:
        return reverse(name, args=args)
    except NoReverseMatch:
        return None


class Dashboard:
    def __init__(self, grants, periode=30, eglise_id=None, departement_id=None, legacy_links=False):
        self.grants = grants
        self.periode = periode
        self.eglise_id = eglise_id
        self.departement_id = departement_id
        self.legacy_links = legacy_links  # liens vers l'ancien back-office (réservé au staff)
        self.now = timezone.now()
        self.since = self.now - timedelta(days=periode)
        self.prev_since = self.since - timedelta(days=periode)

    # ---- portée -------------------------------------------------------------
    def can(self, perm):
        if self.eglise_id is not None:
            return self.grants.has(perm, self.eglise_id)
        return self.grants.has(perm)

    def scoped(self, qs, perm, lookup="eglise"):
        qs = self.grants.filter(qs, perm, lookup)
        if self.eglise_id is not None:
            qs = qs.filter(**{lookup: self.eglise_id})
        return qs

    def _national(self, perm):
        return self.eglise_id is None and self.grants.eglises_for(perm) is NATIONAL

    def fideles(self, perm="fideles.view"):
        qs = self.scoped(Fidele.objects.exclude(is_deleted=1).exclude(sortie=1), perm)
        if self.departement_id:
            qs = qs.filter(departement_id=self.departement_id)
        return qs

    # Destinations dans la console (l'ancienne interface n'est plus servie : ses adresses redirigent ici)
    LIENS_CONSOLE = {
        "donation-list": "/console/finances/dons",
        "problemreport_list": "/console/pastorale/besoins?statut=ouverts",
        "pastorale_rdv": "/console/pastorale/rendez-vous",
        "pastorale_index": "/console/pastorale/rendez-vous",
        "event-calend": "/console/evenements",
        "formations_index": "/console/formations",
    }

    def link(self, name, *args):
        return self.LIENS_CONSOLE.get(name)

    # ---- filtres ------------------------------------------------------------
    def filters(self):
        scope = self.grants.eglises_for("dashboard.view")
        eglises = Eglise.objects.all() if scope is NATIONAL else Eglise.objects.filter(pk__in=scope or [])
        return {
            "periode": self.periode,
            "periodes": list(PERIODES),
            "eglise": self.eglise_id,
            "departement": self.departement_id,
            "eglises": [{"id": e.pk, "name": e.name or f"Assemblée {e.pk}"} for e in eglises.order_by("name")],
            "departements": [{"id": d.pk, "name": d.name or f"Département {d.pk}"}
                             for d in Department.objects.order_by("name")] if self.can("fideles.view") else [],
        }

    # ---- indicateurs ----------------------------------------------------------
    def kpis(self):
        k = []
        if self.can("fideles.view"):
            membres = self.fideles()
            nouveaux = membres.filter(created_at__gte=self.since).count()
            avant = membres.filter(created_at__gte=self.prev_since, created_at__lt=self.since).count()
            k += [
                {"code": "effectif", "label": "Fidèles", "value": membres.count(), "href": "/console/fideles"},
                {"code": "nouveaux", "label": "Nouveaux fidèles", "value": nouveaux, "previous": avant},
                {"code": "actifs", "label": "Utilisateurs actifs",
                 "value": membres.filter(user__last_login__gte=self.since).count(),
                 "hint": "Connectés pendant la période"},
            ]
        if self.can("dashboard.view"):
            scope = self.grants.eglises_for("dashboard.view")
            nb = 1 if self.eglise_id else (Eglise.objects.count() if scope is NATIONAL else len(scope))
            k.append({"code": "assemblees", "label": "Assemblées", "value": nb})
        if self.can("finances.view"):
            dons = self._dons()
            ok = dons.filter(paid_at__gte=self.since)
            par_devise = list(ok.values("currency").annotate(total=Sum("amount"), n=Count("id")).order_by("-total"))
            principal = par_devise[0] if par_devise else {"currency": "XOF", "total": 0, "n": 0}
            avant = dons.filter(paid_at__gte=self.prev_since, paid_at__lt=self.since,
                                currency=principal["currency"]).aggregate(t=Sum("amount"))["t"] or 0
            k.append({"code": "dons", "label": "Dons reçus", "value": principal["total"] or 0,
                      "unit": principal["currency"], "previous": avant,
                      "hint": f"{sum(d['n'] for d in par_devise)} don(s) confirmé(s)",
                      "href": self.link("donation-list")})
        if self.can("pastorale.view"):
            prieres = self.scoped(PrayerRequest.objects.all(), "pastorale.view", "user__fidele__eglise")
            k.append({"code": "prieres", "label": "Demandes de prière",
                      "value": prieres.filter(created_at__gte=self.since).count(),
                      "previous": prieres.filter(created_at__gte=self.prev_since, created_at__lt=self.since).count()})
            k.append({"code": "assistance", "label": "Signalements à traiter",
                      "value": self.scoped(ProblemReport.objects.filter(status__in=OUVERTS), "pastorale.view").count(),
                      "href": self.link("problemreport_list")})
            k.append({"code": "rdv", "label": "Rendez-vous pastoraux à venir",
                      "value": self.scoped(EntretienPastoral.objects.filter(date__gte=self.now), "pastorale.view",
                                           "fidele__eglise").count(),
                      "href": self.link("pastorale_rdv")})
        if self.can("evenements.view"):
            events = self.scoped(Evenement.objects.all(), "evenements.view")
            k.append({"code": "evenements", "label": "Événements à venir",
                      "value": events.filter(date_debut__gte=self.now).count(), "href": self.link("event-calend")})
            k.append({"code": "participations", "label": "Participations",
                      "value": self.scoped(ParticipationEvenement.objects.filter(date__gte=self.since),
                                           "evenements.view", "evenement__eglise").count(),
                      "hint": "Inscriptions et présences aux événements"})
        if self.can("formation.view"):
            k.append({"code": "inscriptions", "label": "Inscriptions en formation",
                      "value": self.scoped(FormationInscription.objects.filter(date_inscription__gte=self.since),
                                           "formation.view", "fidele__eglise").count(),
                      "href": self.link("formations_index")})
        return k

    def _dons(self):
        qs = Donation.objects.filter(status="success")
        if self._national("finances.view"):
            return qs  # national : y compris les dons anonymes ou sans compte
        return self.scoped(qs, "finances.view", "user__fidele__eglise")

    # ---- évolution sur 12 mois ---------------------------------------------------
    def series(self):
        # 12 mois exactement (mois courant inclus) : « − 335 jours » donnait 13 mois en décembre
        courant = self.now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        annee, mois_num = divmod(courant.year * 12 + courant.month - 1 - 11, 12)
        debut = courant.replace(year=annee, month=mois_num + 1)
        mois = []
        m = debut
        while m <= self.now:
            mois.append(m.strftime("%Y-%m"))
            m = (m + timedelta(days=32)).replace(day=1)

        def par_mois(qs, champ, agg=None):
            rows = (qs.filter(**{f"{champ}__gte": debut}).annotate(m=TruncMonth(champ)).values("m")
                    .annotate(v=agg or Count("id")))
            data = {r["m"].strftime("%Y-%m"): r["v"] or 0 for r in rows if r["m"]}
            return [data.get(x, 0) for x in mois]

        out = {"mois": mois, "courbes": []}
        if self.can("fideles.view"):
            out["courbes"].append({"code": "nouveaux", "label": "Nouveaux fidèles",
                                   "values": par_mois(self.fideles(), "created_at")})
        if self.can("pastorale.view"):
            out["courbes"].append({"code": "prieres", "label": "Demandes de prière",
                                   "values": par_mois(self.scoped(PrayerRequest.objects.all(), "pastorale.view",
                                                                  "user__fidele__eglise"), "created_at")})
        if self.can("evenements.view"):
            out["courbes"].append({"code": "participations", "label": "Participations",
                                   "values": par_mois(self.scoped(ParticipationEvenement.objects.all(),
                                                                  "evenements.view", "evenement__eglise"), "date")})
        return out

    # ---- alertes et activités ------------------------------------------------------
    def alerts(self):
        a = []
        today = self.now.date()
        if self.can("pastorale.view"):
            reports = self.scoped(ProblemReport.objects.filter(status__in=OUVERTS), "pastorale.view")
            critiques = reports.filter(severity=ProblemReport.Severity.CRITICAL).count()
            retard = reports.filter(due_date__lt=today).count()
            suivis = self.scoped(EntretienPastoral.objects.filter(suivi_requis=True, date_suivi__lt=today),
                                 "pastorale.view", "fidele__eglise").count()
            if critiques:
                a.append({"level": "critical", "message": f"{critiques} signalement(s) critique(s) ouvert(s)",
                          "href": self.link("problemreport_list")})
            if retard:
                a.append({"level": "warning", "message": f"{retard} signalement(s) en retard sur l'échéance",
                          "href": self.link("problemreport_list")})
            if suivis:
                a.append({"level": "warning", "message": f"{suivis} suivi(s) pastoral(aux) en retard",
                          "href": self.link("pastorale_index")})
        if self.grants.is_national("parametres.view") and self.eglise_id is None:
            n = AccountDeletionRequest.objects.filter(status__in=("requested", "processing")).count()
            if n:
                a.append({"level": "warning", "message": f"{n} demande(s) de suppression de compte à traiter",
                          "href": _url("admin:fidele_accountdeletionrequest_changelist")})
        return a

    def activities(self, limit=8):
        items = []
        if self.can("fideles.view"):
            for f in self.fideles().filter(created_at__gte=self.since).select_related("user", "eglise") \
                    .order_by("-created_at")[:limit]:
                nom = f.user.get_full_name() or f.user.username if f.user_id else f"Fidèle {f.pk}"
                items.append({"type": "fidele", "label": "Nouveau fidèle", "detail": nom,
                              "context": f.eglise.name if f.eglise_id else None, "date": f.created_at,
                              "href": f"/console/fideles/{f.pk}"})
        if self.can("evenements.view"):
            for e in self.scoped(Evenement.objects.filter(date_debut__gte=self.now), "evenements.view") \
                    .select_related("eglise").order_by("date_debut")[:3]:
                items.append({"type": "evenement", "label": "Événement à venir", "detail": e.titre,
                              "context": e.eglise.name if e.eglise_id else None, "date": e.date_debut,
                              "href": self.link("event-detail", e.pk)})
        if self.can("pastorale.view"):
            for r in self.scoped(ProblemReport.objects.filter(status__in=OUVERTS), "pastorale.view") \
                    .select_related("eglise").order_by("-created_at")[:limit]:
                items.append({"type": "signalement", "label": f"Signalement — {r.get_status_display()}",
                              "detail": r.title, "context": r.eglise.name if r.eglise_id else None,
                              "date": r.created_at, "href": self.link("problemreport_detail", r.pk)})
        items.sort(key=lambda i: i["date"], reverse=True)
        return items[:limit]

    def as_dict(self):
        return {"filters": self.filters(), "kpis": self.kpis(), "series": self.series(),
                "alerts": self.alerts(), "activities": self.activities()}

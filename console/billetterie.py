"""Billetterie des événements : catégories et quotas (`evenements.update`), ventes et commandes
(`evenements.view`), export des participants (`evenements.export`), remboursements et rapprochement
(`finances.update`), contrôle d'accès à l'entrée (`evenements.update`)."""
from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from abmci.services.acces import nom
from billetterie import services
from billetterie.models import Billet, CategorieBillet, Commande, Scan
from event.models import Evenement

from .listes import ConsolePagination, export_csv, tracer
from .views import ConsoleAPIView

B, C = Billet.Statut, Commande.Statut
VENDUS = (B.VALIDE, B.UTILISE)


def _peut(g, perm, eglise_id):
    return g.has(perm, eglise_id) if eglise_id else g.is_national(perm)


class Base(ConsoleAPIView):
    """Accessible aux équipes Événements et Finances (trésoriers : ventes, remboursements, rapprochement)."""
    required_permission = None

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not (request.grants.has("evenements.view") or request.grants.has("finances.view")):
            raise PermissionDenied("Billetterie réservée aux équipes Événements et Finances.")

    def evenements(self):
        g, qs = self.request.grants, Evenement.objects.select_related("eglise")
        portees = [g.eglises_for(p) for p in ("evenements.view", "finances.view") if g.has(p)]
        if any(p is None for p in portees):
            return qs
        return qs.filter(eglise_id__in=set().union(*portees))

    def evenement(self, pk):
        return get_object_or_404(self.evenements(), pk=pk)

    def exiger(self, perm, eglise_id):
        if not _peut(self.request.grants, perm, eglise_id):
            raise PermissionDenied("Action non autorisée pour cette assemblée.")


def _categorie(cat):
    stats = {r["statut"]: r["n"] for r in cat.billets.values("statut").annotate(n=Count("id"))}
    vendus = sum(stats.get(s, 0) for s in VENDUS)
    return {"id": cat.pk, "nom": cat.nom, "description": cat.description, "prix": cat.prix, "devise": cat.devise,
            "quota": cat.quota, "max_par_commande": cat.max_par_commande, "vente_debut": cat.vente_debut,
            "vente_fin": cat.vente_fin, "active": cat.active, "vendus": vendus, "reserves": stats.get(B.RESERVE, 0),
            "utilises": stats.get(B.UTILISE, 0), "restantes": max(cat.quota - vendus - stats.get(B.RESERVE, 0), 0),
            "recette": vendus * cat.prix}


class CategorieSerializer(serializers.ModelSerializer):
    class Meta:
        model = CategorieBillet
        fields = ["nom", "description", "prix", "devise", "quota", "max_par_commande", "vente_debut", "vente_fin", "active"]
        extra_kwargs = {"quota": {"min_value": 1, "max_value": 100000}, "max_par_commande": {"min_value": 1, "max_value": 50},
                        "prix": {"max_value": 10_000_000}}

    def validate_devise(self, v):
        from portail.dons import devises
        v = v.upper()
        if v not in devises():
            raise serializers.ValidationError("Devise non acceptée.")
        return v

    def validate(self, data):
        debut = data.get("vente_debut", getattr(self.instance, "vente_debut", None))
        fin = data.get("vente_fin", getattr(self.instance, "vente_fin", None))
        if debut and fin and fin <= debut:
            raise serializers.ValidationError({"vente_fin": "La fin des ventes doit suivre leur ouverture."})
        if self.instance and "quota" in data and data["quota"] < services.places_prises(self.instance.pk):
            raise serializers.ValidationError({"quota": "Le quota ne peut pas descendre sous les billets déjà émis."})
        return data


class EvenementsView(Base):
    """Événements à venir (ou récents) et leur billetterie."""

    def get(self, request):
        qs = self.evenements().filter(date_fin__gte=timezone.now() - timedelta(days=30))
        if request.query_params.get("avec_billets") == "1":
            qs = qs.filter(categories_billets__isnull=False)
        if request.query_params.get("q"):
            q = request.query_params["q"].strip()[:80]
            qs = qs.filter(Q(titre__icontains=q) | Q(lieu__icontains=q))
        qs = qs.annotate(nb_categories=Count("categories_billets", distinct=True),
                         vendus=Count("categories_billets__billets",
                                      filter=Q(categories_billets__billets__statut__in=VENDUS), distinct=True))
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs.order_by("date_debut").distinct(), request, view=self)
        return pagination.get_paginated_response([
            {"id": e.pk, "code": e.code, "titre": e.titre, "debut": e.date_debut, "fin": e.date_fin, "lieu": e.lieu,
             "public": e.public, "eglise": {"id": e.eglise_id, "name": e.eglise.name} if e.eglise_id else None,
             "categories": e.nb_categories, "vendus": e.vendus} for e in page])


class EvenementView(Base):
    def get(self, request, pk):
        e = self.evenement(pk)
        cats = [_categorie(c) for c in CategorieBillet.objects.filter(evenement=e)]
        commandes = Commande.objects.filter(evenement=e)
        g = request.grants
        return Response({
            "evenement": {"id": e.pk, "code": e.code, "titre": e.titre, "debut": e.date_debut, "fin": e.date_fin,
                          "lieu": e.lieu, "public": e.public, "eglise": e.eglise.name if e.eglise_id else None},
            "categories": cats,
            "totaux": {"quota": sum(c["quota"] for c in cats), "vendus": sum(c["vendus"] for c in cats),
                       "utilises": sum(c["utilises"] for c in cats), "recette": sum(c["recette"] for c in cats),
                       "encaisse": commandes.filter(statut=C.PAYEE).aggregate(t=Sum("montant"))["t"] or 0,
                       "rembourse": commandes.filter(statut=C.REMBOURSEE).aggregate(t=Sum("montant"))["t"] or 0},
            "commandes": {r["statut"]: r["n"] for r in commandes.values("statut").annotate(n=Count("id"))},
            "droits": {"update": _peut(g, "evenements.update", e.eglise_id),
                       "export": _peut(g, "evenements.export", e.eglise_id),
                       "rembourser": _peut(g, "finances.update", e.eglise_id)},
        })

    def post(self, request, pk):
        e = self.evenement(pk)
        self.exiger("evenements.update", e.eglise_id)
        ser = CategorieSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        cat = ser.save(evenement=e)
        tracer(request, "creation_categorie_billet", cat)
        return Response(_categorie(cat), status=status.HTTP_201_CREATED)


class CategorieView(Base):
    def objet(self, pk):
        cat = get_object_or_404(CategorieBillet.objects.select_related("evenement"), pk=pk,
                                evenement__in=self.evenements())
        self.exiger("evenements.update", cat.evenement.eglise_id)
        return cat

    def patch(self, request, pk):
        cat = self.objet(pk)
        ser = CategorieSerializer(cat, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        if cat.billets.exists() and ({"prix", "devise"} & set(ser.validated_data)):
            if ser.validated_data.get("prix", cat.prix) != cat.prix or ser.validated_data.get("devise", cat.devise) != cat.devise:
                return Response({"prix": ["Des billets ont été émis : créez une nouvelle catégorie pour un autre tarif."]},
                                status=400)
        ser.save()
        tracer(request, "modification_categorie_billet", cat)
        return Response(_categorie(cat))

    def delete(self, request, pk):
        cat = self.objet(pk)
        if cat.billets.exists():
            cat.active = False
            cat.save(update_fields=["active"])
            return Response(_categorie(cat))
        tracer(request, "suppression_categorie_billet", cat)
        cat.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _commande(c):
    billets = list(c.billets.all())
    return {"id": c.pk, "reference": c.reference, "statut": c.statut, "statut_label": c.get_statut_display(),
            "acheteur": {"nom": nom(c.user) or "Compte supprimé", "email": c.user.email if c.user else ""}, "montant": c.montant, "devise": c.devise,
            "source": c.source, "created_at": c.created_at, "payee_le": c.payee_le, "rembourse_le": c.rembourse_le,
            "billets": [{"code": b.code, "categorie": b.categorie.nom, "statut": b.statut, "statut_label":
                         b.get_statut_display(), "titulaire": b.titulaire, "scanne_le": b.scanne_le} for b in billets],
            "journal": c.journal[-10:]}


class CommandesView(Base):
    def get(self, request, pk):
        e = self.evenement(pk)
        p = request.query_params
        qs = Commande.objects.filter(evenement=e).select_related("user").prefetch_related("billets__categorie")
        if p.get("statut") in C.values:
            qs = qs.filter(statut=p["statut"])
        if p.get("q"):
            q = p["q"].strip()[:80]
            qs = qs.filter(Q(reference__icontains=q) | Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q)
                           | Q(billets__code__iexact=q)).distinct()
        if p.get("export") == "csv":
            self.exiger("evenements.export", e.eglise_id)
            tracer(request, "export_billets", e)
            billets = (Billet.objects.filter(categorie__evenement=e, statut__in=VENDUS)
                       .select_related("categorie", "commande__user").order_by("categorie__nom", "pk"))
            return export_csv(f"billets-{e.code[:20]}", ["Code", "Catégorie", "Titulaire", "Acheteur", "Statut", "Entrée"],
                              ([b.code, b.categorie.nom, b.titulaire or nom(b.commande.user), nom(b.commande.user),
                                b.get_statut_display(),
                                timezone.localtime(b.scanne_le).strftime("%d/%m/%Y %H:%M") if b.scanne_le else ""]
                               for b in billets))
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs.order_by("-created_at"), request, view=self)
        return pagination.get_paginated_response([_commande(c) for c in page])


class RembourserView(Base):
    def post(self, request, pk):
        c = get_object_or_404(Commande.objects.select_related("evenement"), pk=pk, evenement__in=self.evenements())
        self.exiger("finances.update", c.evenement.eglise_id)
        try:
            services.rembourser(c.pk, request.user)
        except services.Refus as r:
            return Response({"detail": r.message}, status=r.statut)
        tracer(request, "remboursement_billets", c)
        return Response(_commande(Commande.objects.select_related("user").prefetch_related("billets__categorie").get(pk=pk)))


class RapprochementView(Base):
    def post(self, request):
        if not request.grants.has("finances.update"):
            raise PermissionDenied("Rapprochement réservé aux finances.")
        expirees = services.expirer_reservations()
        bilan = services.rapprocher()
        tracer(request, "rapprochement_billetterie", None, **bilan)
        a_rembourser = (Commande.objects.filter(statut=C.A_REMBOURSER, evenement__in=self.evenements())
                        .select_related("user", "evenement").prefetch_related("billets__categorie")[:50])
        return Response({**bilan, "expirees": expirees,
                         "anomalies": [{**_commande(c), "evenement": c.evenement.titre} for c in a_rembourser]})


class ControleView(Base):
    """Contrôle à l'entrée (QR signé ou code saisi) ; limité en débit, chaque tentative est journalisée."""
    throttle_scope = "billetterie-scan"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request, pk):
        e = self.evenement(pk)
        billets = Billet.objects.filter(categorie__evenement=e)
        derniers = Scan.objects.filter(billet__categorie__evenement=e).select_related("billet__categorie", "controleur")
        return Response({"evenement": {"id": e.pk, "titre": e.titre, "debut": e.date_debut, "lieu": e.lieu},
                         "entres": billets.filter(statut=B.UTILISE).count(),
                         "attendus": billets.filter(statut__in=VENDUS).count(),
                         "derniers": [{"resultat": s.resultat, "date": s.created_at, "controleur": nom(s.controleur),
                                       "code": s.billet.code if s.billet else None,
                                       "categorie": s.billet.categorie.nom if s.billet else None}
                                      for s in derniers.order_by("-created_at")[:15]]})

    def post(self, request, pk):
        e = self.evenement(pk)
        self.exiger("evenements.update", e.eglise_id)
        texte = str(request.data.get("qr") or "")[:200]
        manuel = str(request.data.get("manuel", "")).lower() in ("1", "true")
        return Response(services.controler(texte, e, request.user, manuel=manuel))

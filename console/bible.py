"""Bible 2.0 — administration (INN-32, module Médiathèque, portée nationale).

- mediatheque.view    éditions, licences, intégrité, imports, versets du jour, statistiques agrégées
- mediatheque.update  fiche d'édition (licence, source, ordre…), import d'un fichier, contrôle d'intégrité
- mediatheque.manage  publication / retrait d'une édition, versets du jour programmés
Aucune donnée personnelle (notes, surlignages, favoris, historique) n'est consultable ici."""
from datetime import timedelta

from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from abmci.services.acces import nom
from bible.importeurs import TAILLE_MAX_ARCHIVE, generer_sqlite, verifier_integrite
from bible.livres import PAR_CODE, code_de
from bible.models import (FavoriBible, ImportBible, LectureBible, NoteBible, StatistiqueBible, SurlignageBible,
                          VersetDuJourProgramme)
from bible.services import libelle, texte_passage
from bible.tasks import importer_fichier
from fidele.models import BibleVersion

from .listes import tracer
from .views import ConsoleAPIView


class Base(ConsoleAPIView):
    required_permission = "mediatheque.view"
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def exiger(self, action):
        if not self.request.grants.is_national(f"mediatheque.{action}"):
            raise PermissionDenied("La Bible relève de l'administration nationale (Médiathèque).")


class EditionSerializer(serializers.ModelSerializer):
    licence_label = serializers.CharField(source="get_licence_display", read_only=True)

    class Meta:
        model = BibleVersion
        fields = ["id", "code", "name", "language", "edition", "licence", "licence_label", "licence_detail",
                  "partage_autorise", "partage_max_versets", "mention_partage",
                  "source_url", "versification", "ordre", "telechargeable", "publiee", "total_verses", "integrite",
                  "integrite_ok", "api_historique", "fichier_sqlite_taille", "updated_at"]
        read_only_fields = ["id", "publiee", "total_verses", "integrite", "integrite_ok", "api_historique",
                            "fichier_sqlite_taille", "updated_at"]

    def validate_code(self, v):
        if not v.replace("_", "").isalnum() or len(v) > 16:
            raise serializers.ValidationError("Code alphanumérique (16 caractères au plus).")
        return v.upper()

    def validate(self, attrs):
        licence = attrs.get("licence", getattr(self.instance, "licence", None))
        detail = attrs.get("licence_detail", getattr(self.instance, "licence_detail", ""))
        if licence == BibleVersion.Licence.LICENCE_ACCORDEE and len((detail or "").strip()) < 20:
            raise serializers.ValidationError({"licence_detail": "Référence de l'accord de licence et conditions "
                                                                 "d'usage obligatoires pour une édition sous droits."})
        # Partage de versets (cartes bibliques) d'une édition sous droits : seulement si le contrat le permet, avec la
        # mention exigée par l'éditeur ; sans objet pour le domaine public (toujours permis) ou sans licence (aucun texte)
        partage = attrs.get("partage_autorise", getattr(self.instance, "partage_autorise", False))
        mention = attrs.get("mention_partage", getattr(self.instance, "mention_partage", ""))
        maximum = attrs.get("partage_max_versets", getattr(self.instance, "partage_max_versets", 5))
        if partage and licence != BibleVersion.Licence.LICENCE_ACCORDEE:
            attrs["partage_autorise"] = False
        elif partage and len((mention or "").strip()) < 5:
            raise serializers.ValidationError({"mention_partage": "Mention exigée par l'éditeur obligatoire pour autoriser le partage."})
        if not 1 <= int(maximum or 0) <= 20:
            raise serializers.ValidationError({"partage_max_versets": "Entre 1 et 20 versets par partage."})
        return attrs


def presenter_import(i):
    return {"id": i.id, "version": i.version.code, "format": i.format, "nom_fichier": i.nom_fichier,
            "statut": i.statut, "statut_label": i.get_statut_display(), "rapport": i.rapport,
            "cree_par": nom(i.cree_par), "created_at": i.created_at, "termine_le": i.termine_le}


class EditionsView(Base):
    def get(self, request):
        g = request.grants
        return Response({
            "editions": EditionSerializer(BibleVersion.objects.order_by("ordre", "code"), many=True).data,
            "imports": [presenter_import(i) for i in ImportBible.objects.select_related("version", "cree_par")[:20]],
            "droits": {a: g.is_national(f"mediatheque.{a}") for a in ("update", "manage")},
            "licences": [{"value": v, "label": l} for v, l in BibleVersion.Licence.choices],
            "formats": [{"value": v, "label": l} for v, l in ImportBible.Format.choices],
        })

    def post(self, request):
        self.exiger("update")
        ser = EditionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.save(publiee=False)
        tracer(request, "creation_edition_bible", v)
        return Response(EditionSerializer(v).data, status=status.HTTP_201_CREATED)


class EditionView(Base):
    def patch(self, request, pk):
        self.exiger("update")
        v = get_object_or_404(BibleVersion, pk=pk)
        ser = EditionSerializer(v, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        if "code" in ser.validated_data and ser.validated_data["code"] != v.code and v.total_verses:
            raise ValidationError({"code": "Le code d'une édition contenant des versets ne peut pas changer."})
        v = ser.save()
        if v.publiee and not v.texte_autorise:  # licence retirée : l'édition sort immédiatement de la publication
            v.publiee = False
            v.save(update_fields=["publiee"])
        tracer(request, "modification_edition_bible", v, champs=sorted(ser.validated_data))
        return Response(EditionSerializer(v).data)


class EditionActionView(Base):
    def post(self, request, pk, action):
        v = get_object_or_404(BibleVersion, pk=pk)
        if action == "integrite":
            self.exiger("update")
            verifier_integrite(v)
        elif action == "publier":
            self.exiger("manage")
            if not v.texte_autorise:
                raise ValidationError({"detail": "Édition sous droits sans licence accordée : publication impossible."})
            if not v.integrite_ok:
                raise ValidationError({"detail": "Contrôle d'intégrité non concluant : corrigez le texte avant de publier."})
            v.publiee = True
            v.save(update_fields=["publiee", "updated_at"])
            if v.telechargeable:
                generer_sqlite(v)
        elif action == "retirer":
            self.exiger("manage")
            if v.api_historique:
                raise ValidationError({"detail": "Édition synchronisée par l'application publiée : retrait impossible "
                                                 "sans nouvelle version de l'application."})
            v.publiee = False
            v.save(update_fields=["publiee", "updated_at"])
        elif action == "sqlite":
            self.exiger("update")
            if not (v.publiee and v.telechargeable):
                raise ValidationError({"detail": "Seule une édition publiée et téléchargeable a un export hors ligne."})
            generer_sqlite(v)
        else:
            raise ValidationError({"action": "Action inconnue."})
        tracer(request, f"{action}_edition_bible", v)
        return Response(EditionSerializer(v).data)


class ImportsView(Base):
    def post(self, request):
        self.exiger("update")
        v = get_object_or_404(BibleVersion, pk=request.data.get("version"))
        if not v.texte_autorise:
            raise ValidationError({"version": "Édition sous droits sans licence accordée : aucun texte ne peut être importé."})
        format_ = request.data.get("format")
        if format_ not in ImportBible.Format.values:
            raise ValidationError({"format": "Format inconnu."})
        fichier = request.FILES.get("fichier")
        if not fichier:
            raise ValidationError({"fichier": "Fichier requis."})
        if fichier.size > TAILLE_MAX_ARCHIVE:
            raise ValidationError({"fichier": "Fichier trop volumineux (60 Mo au plus)."})
        imp = ImportBible.objects.create(version=v, format=format_, fichier=fichier, nom_fichier=fichier.name[:200],
                                         cree_par=request.user)
        transaction.on_commit(lambda: importer_fichier.delay(imp.pk))
        tracer(request, "import_edition_bible", v, format=format_, fichier=fichier.name[:200])
        return Response(presenter_import(imp), status=status.HTTP_202_ACCEPTED)


class ImportView(Base):
    def get(self, request, pk):
        return Response(presenter_import(get_object_or_404(ImportBible.objects.select_related("version"), pk=pk)))


class VersetsDuJourView(Base):
    def get(self, request):
        debut = timezone.localdate() - timedelta(days=7)
        return Response([{"id": p.id, "date": p.date, "reference": libelle(p.livre, p.chapitre, p.verset, p.verset_fin),
                          "version": p.version, "texte": texte_passage(p.version, p.livre, p.chapitre, p.verset, p.verset_fin),
                          "cree_par": nom(p.cree_par)}
                         for p in VersetDuJourProgramme.objects.filter(date__gte=debut).order_by("date")[:120]])

    def post(self, request):
        self.exiger("manage")
        d = request.data
        livre = code_de(d.get("livre"))
        try:
            date = serializers.DateField().to_internal_value(d.get("date"))
            chapitre, verset = int(d.get("chapitre")), int(d.get("verset"))
            fin = int(d["verset_fin"]) if d.get("verset_fin") else None
        except (TypeError, ValueError, serializers.ValidationError):
            raise ValidationError({"detail": "Date, chapitre et verset valides requis."})
        version = d.get("version") or "LSG"
        if not livre or not texte_passage(version, livre, chapitre, verset, fin):
            raise ValidationError({"detail": "Passage introuvable dans cette édition."})
        p, _ = VersetDuJourProgramme.objects.update_or_create(date=date, defaults={
            "livre": livre, "chapitre": chapitre, "verset": verset, "verset_fin": fin, "version": version,
            "cree_par": request.user})
        tracer(request, "programmation_verset_du_jour", p, date=str(date))
        return Response({"id": p.id, "reference": libelle(livre, chapitre, verset, fin)}, status=status.HTTP_201_CREATED)


class VersetDuJourView(Base):
    def delete(self, request, pk):
        self.exiger("manage")
        p = get_object_or_404(VersetDuJourProgramme, pk=pk)
        tracer(request, "suppression_verset_du_jour", p, date=str(p.date))
        p.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class StatistiquesView(Base):
    """Usage agrégé sur 30 jours (compteurs anonymes) et volumes des fonctions personnelles, sans aucun contenu."""

    def get(self, request):
        depuis = timezone.localdate() - timedelta(days=30)
        par_metrique = {}
        for s in StatistiqueBible.objects.filter(date__gte=depuis).values("version", "metrique").annotate(n=Sum("compte")):
            par_metrique.setdefault(s["metrique"], {})[s["version"]] = s["n"]
        return Response({
            "periode_jours": 30, "usages": par_metrique,
            "fonctions": {"surlignages": SurlignageBible.objects.filter(supprime=False).count(),
                          "notes": NoteBible.objects.filter(supprime=False).count(),
                          "favoris": FavoriBible.objects.filter(supprime=False).count(),
                          "lecteurs_actifs_30j": LectureBible.objects.filter(modifie_le__date__gte=depuis)
                          .values("user").distinct().count()},
            "livres": len(PAR_CODE),
        })

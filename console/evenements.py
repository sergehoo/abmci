"""Module Événements de la console : agenda cloisonné par assemblée, inscriptions et présences.

La présence est la participation dont le QR code a été scanné (application mobile) ou validée ici.
Les occurrences d'un événement récurrent sont générées par la tâche existante (mêmes règles que
l'ancien back-office)."""
import io
import logging
from datetime import datetime, time, timedelta

from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from event import presence
from event.models import DetectionPresence, Evenement, ParticipationEvenement, TypeEvent, ZonePresence
from fidele.models import Eglise, Fidele

from .listes import ConsolePagination, export_csv, ordonner, tracer
from .views import ConsoleAPIView

logger = logging.getLogger(__name__)
REGLES = {"DAILY": "Chaque jour", "WEEKLY": "Chaque semaine", "MONTHLY": "Chaque mois", "YEARLY": "Chaque année"}
JOURS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


def _ref(o):
    return {"id": o.pk, "name": getattr(o, "name", None) or str(o).strip()} if o else None


def _nom(f):
    return (f.user.get_full_name() or f.user.username).strip()


def planifier_occurrences(evenement):
    """Même mécanisme que l'ancien back-office ; repli synchrone si Celery est indisponible."""
    from abmci.tasks import generate_recurrences_task
    try:
        generate_recurrences_task.delay(evenement.pk)
    except Exception:
        logger.warning("Celery indisponible : génération synchrone des occurrences (#%s)", evenement.pk)
        from event.services.events import generate_recurrences_for_parent
        generate_recurrences_for_parent(evenement)


class EvenementSerializer(serializers.ModelSerializer):
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), allow_null=True, required=False)
    type = serializers.PrimaryKeyRelatedField(queryset=TypeEvent.objects.all(), allow_null=True, required=False)
    recurrence_rule = serializers.CharField(allow_null=True, allow_blank=True, required=False, max_length=60)
    description = serializers.CharField(allow_blank=True, required=False, default="")

    class Meta:
        model = Evenement
        fields = ["titre", "eglise", "type", "lieu", "description", "date_debut", "date_fin", "is_recurrent",
                  "recurrence_rule", "end_recurrence", "public"]

    def validate_recurrence_rule(self, value):
        if not value:
            return None
        frequence, _, jours = value.upper().partition(":")
        if frequence not in REGLES or (jours and any(j not in JOURS for j in jours.split(","))):
            raise serializers.ValidationError("Règle invalide (ex. WEEKLY:SU,WE, MONTHLY).")
        return value.upper()

    def validate(self, data):
        debut = data.get("date_debut", getattr(self.instance, "date_debut", None))
        fin = data.get("date_fin", getattr(self.instance, "date_fin", None))
        if debut and fin and fin < debut:
            raise serializers.ValidationError({"date_fin": "La fin doit suivre le début."})
        if data.get("is_recurrent"):
            if not data.get("recurrence_rule", getattr(self.instance, "recurrence_rule", None)):
                raise serializers.ValidationError({"recurrence_rule": "Précisez la fréquence de répétition."})
            limite = data.get("end_recurrence")
            if limite and debut and limite <= debut:
                raise serializers.ValidationError({"end_recurrence": "La fin de la répétition doit suivre le début."})
            if limite and debut and limite - debut > timedelta(days=731):
                raise serializers.ValidationError({"end_recurrence": "Répétition limitée à deux ans."})
        return data


def _presentation(e, grants, detail=False):
    data = {
        "id": e.pk, "code": e.code, "titre": e.titre, "lieu": e.lieu, "eglise": _ref(e.eglise), "type": _ref(e.type),
        "date_debut": e.date_debut, "date_fin": e.date_fin, "is_recurrent": e.is_recurrent,
        "public": e.public or bool(e.parent_id and e.parent.public),
        "serie": e.parent_id is not None or e.is_recurrent,
        "participants": getattr(e, "nb_participants", None), "presents": getattr(e, "nb_presents", None),
    }
    if detail:
        portee = e.eglise_id
        ok = (lambda a: grants.has(f"evenements.{a}", portee)) if portee else (
            lambda a: grants.is_national(f"evenements.{a}"))
        data.update({
            "description": e.description, "recurrence_rule": e.recurrence_rule, "end_recurrence": e.end_recurrence,
            "parent": e.parent_id, "occurrences": e.children.count() if e.is_recurrent else None,
            "qr_code": e.qr_code.url if e.qr_code else None, "banner": e.banner.url if e.banner else None,
            "droits": {"update": ok("update"), "delete": ok("delete")},
        })
    return data


class EvenementBase(ConsoleAPIView):
    required_permission = "evenements.view"

    def visibles(self):
        return self.request.grants.filter(Evenement.objects.all(), "evenements.view")

    def annoter(self, qs):
        return qs.select_related("eglise", "type", "parent").annotate(
            nb_participants=Count("participationevenement", distinct=True),
            nb_presents=Count("participationevenement", filter=Q(participationevenement__qr_code_scanned=True),
                              distinct=True))

    def objet(self, pk):
        return get_object_or_404(self.annoter(self.visibles()), pk=pk)

    def exiger(self, action, eglise_id):
        g = self.request.grants
        if not (g.has(f"evenements.{action}", eglise_id) if eglise_id else g.is_national(f"evenements.{action}")):
            raise PermissionDenied("Action non autorisée pour cette assemblée.")


class EvenementListeView(EvenementBase):
    def get(self, request):
        p = request.query_params
        qs = self.visibles()
        now = timezone.now()
        periode = p.get("periode", "a_venir")
        if periode == "a_venir":
            qs = qs.filter(date_fin__gte=now)
        elif periode == "passes":
            qs = qs.filter(date_fin__lt=now)
        # Fenêtre explicite (calendrier) : ?debut=AAAA-MM-JJ&fin=AAAA-MM-JJ, 62 jours au plus
        debut, fin = parse_date(p.get("debut") or ""), parse_date(p.get("fin") or "")
        if debut and fin:
            if (fin - debut).days > 62 or fin < debut:
                raise serializers.ValidationError({"fin": "Fenêtre de 62 jours au plus."})
            tz = timezone.get_current_timezone()
            qs = qs.filter(date_debut__lt=timezone.make_aware(datetime.combine(fin + timedelta(days=1), time.min), tz),
                           date_fin__gte=timezone.make_aware(datetime.combine(debut, time.min), tz))
        if (p.get("eglise") or "").isdigit():
            qs = qs.filter(eglise_id=int(p["eglise"]))
        if (p.get("type") or "").isdigit():
            qs = qs.filter(type_id=int(p["type"]))
        if p.get("q"):
            qs = qs.filter(Q(titre__icontains=p["q"]) | Q(lieu__icontains=p["q"]))
        defaut = "-date_debut" if periode == "passes" else "date_debut"
        qs = ordonner(self.annoter(qs), request, {"date_debut": ("date_debut",), "titre": ("titre",),
                                                  "participants": ("nb_participants",)}, defaut)
        if debut and fin:
            return Response([_presentation(e, request.grants) for e in qs[:500]])
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        return pagination.get_paginated_response([_presentation(e, request.grants) for e in page])

    def post(self, request):
        ser = EvenementSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        eglise = ser.validated_data.get("eglise")
        self.exiger("create", eglise.pk if eglise else None)
        evenement = ser.save()
        if evenement.is_recurrent and evenement.recurrence_rule:
            transaction.on_commit(lambda: planifier_occurrences(evenement))
        tracer(request, "creation_evenement", evenement)
        return Response(_presentation(self.objet(evenement.pk), request.grants, detail=True),
                        status=status.HTTP_201_CREATED)


class EvenementDetailView(EvenementBase):
    def get(self, request, pk):
        evenement = self.objet(pk)
        if not evenement.qr_code:
            # Occurrences créées en masse (récurrences) : QR généré à la demande s'il manque encore
            try:
                evenement.generate_and_save_qr_code()
                Evenement.objects.filter(pk=evenement.pk).update(qr_code=evenement.qr_code.name)
            except Exception:
                logger.exception("QR code non généré pour l'événement #%s", evenement.pk)
        return Response(_presentation(evenement, request.grants, detail=True))

    def patch(self, request, pk):
        evenement = self.objet(pk)
        self.exiger("update", evenement.eglise_id)
        if "eglise" in request.data and request.data["eglise"] != evenement.eglise_id:
            cible = request.data["eglise"]
            self.exiger("update", int(cible) if cible else None)
        etait_recurrent = evenement.is_recurrent
        ser = EvenementSerializer(evenement, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        evenement = ser.save()
        if evenement.is_recurrent and evenement.recurrence_rule and not etait_recurrent:
            transaction.on_commit(lambda: planifier_occurrences(evenement))
        tracer(request, "modification_evenement", evenement, champs=sorted(ser.validated_data))
        return Response(_presentation(self.objet(pk), request.grants, detail=True))

    def delete(self, request, pk):
        """Supprime cette occurrence (et ses participations) ; les autres dates de la série restent."""
        evenement = self.objet(pk)
        self.exiger("delete", evenement.eglise_id)
        tracer(request, "suppression_evenement", evenement, participants=evenement.nb_participants)
        presence.arreter_pour_evenement(evenement, "annulee")  # rappels de présence annulés sur les téléphones
        evenement.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


BANNIERE_MAX_OCTETS = 8 * 1024 * 1024
BANNIERE_MAX_COTE = 1920


def preparer_banniere(fichier):
    """Bannière vérifiée puis réencodée en JPEG (proportions conservées, 1920 px au plus, sans métadonnées EXIF)."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if fichier.size > BANNIERE_MAX_OCTETS:
        raise serializers.ValidationError({"banner": "Image limitée à 8 Mo."})
    try:
        img = Image.open(fichier)
        img.verify()
        fichier.seek(0)
        img = Image.open(fichier)
        format_ = img.format
        img = ImageOps.exif_transpose(img)
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise serializers.ValidationError({"banner": "Fichier image illisible."})
    if format_ not in ("JPEG", "PNG", "WEBP"):
        raise serializers.ValidationError({"banner": "Formats acceptés : JPEG, PNG, WebP."})
    img.thumbnail((BANNIERE_MAX_COTE, BANNIERE_MAX_COTE))
    if img.mode in ("RGBA", "LA", "P"):  # transparence : fond blanc plutôt que noir
        fond = Image.new("RGB", img.size, (255, 255, 255))
        img = img.convert("RGBA")
        fond.paste(img, mask=img.split()[-1])
        img = fond
    sortie = io.BytesIO()
    img.convert("RGB").save(sortie, format="JPEG", quality=86, optimize=True, progressive=True)
    return ContentFile(sortie.getvalue(), name="banniere.jpg")


class BanniereView(EvenementBase):
    """Bannière d'un événement : envoi (multipart, champ « banner ») ou retrait. Sur l'événement d'origine d'une
    série, les dates qui partageaient l'ancienne bannière (ou n'en avaient pas) suivent."""
    parser_classes = [MultiPartParser, FormParser]

    def _serie(self, evenement, ancienne):
        if not evenement.is_recurrent:
            return Evenement.objects.none()
        return Evenement.objects.filter(parent=evenement).filter(Q(banner="") | Q(banner__isnull=True)
                                                                  | Q(banner=ancienne or "-"))

    def post(self, request, pk):
        evenement = self.objet(pk)
        self.exiger("update", evenement.eglise_id)
        fichier = request.FILES.get("banner")
        if not fichier:
            raise serializers.ValidationError({"banner": "Choisissez une image."})
        contenu = preparer_banniere(fichier)
        ancienne = evenement.banner.name if evenement.banner else ""
        evenement.banner.save(f"{evenement.code}.jpg", contenu, save=False)
        # update() plutôt que save() : ni régénération du QR code ni ancien redimensionnement
        Evenement.objects.filter(pk=evenement.pk).update(banner=evenement.banner.name)
        suivies = self._serie(evenement, ancienne).update(banner=evenement.banner.name)
        self._supprimer_si_orpheline(ancienne)
        tracer(request, "banniere_evenement", evenement, serie=suivies)
        return Response(_presentation(self.objet(pk), request.grants, detail=True))

    def delete(self, request, pk):
        evenement = self.objet(pk)
        self.exiger("update", evenement.eglise_id)
        ancienne = evenement.banner.name if evenement.banner else ""
        if ancienne:
            Evenement.objects.filter(pk=evenement.pk).update(banner="")
            self._serie(evenement, ancienne).exclude(banner="").update(banner="")
            self._supprimer_si_orpheline(ancienne)
            tracer(request, "retrait_banniere_evenement", evenement)
        return Response(_presentation(self.objet(pk), request.grants, detail=True))

    @staticmethod
    def _supprimer_si_orpheline(nom):
        """Fichier supprimé seulement si plus aucun événement ne l'utilise (les dates d'une série le partagent)."""
        if nom and not Evenement.objects.filter(banner=nom).exists():
            from django.core.files.storage import default_storage
            try:
                default_storage.delete(nom)
            except OSError:
                logger.warning("Ancienne bannière non supprimée : %s", nom)


class ZoneSerializer(serializers.Serializer):
    actif = serializers.BooleanField(default=True)
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)
    rayon_m = serializers.IntegerField(min_value=30, max_value=2000, default=150)
    libelle_lieu = serializers.CharField(max_length=160, allow_blank=True, required=False, default="")
    ouverture_min = serializers.IntegerField(min_value=0, max_value=240, default=30)
    fermeture_min = serializers.IntegerField(min_value=0, max_value=1440, default=90)
    rappels = serializers.ListField(child=serializers.IntegerField(min_value=1, max_value=240), max_length=8,
                                    default=lambda: [5, 10, 20])
    intervalle_min = serializers.IntegerField(min_value=5, max_value=120, default=15)
    qr_dynamique = serializers.BooleanField(default=False)


def presenter_zone(evenement):
    z = presence.zone_de(evenement)
    herite = z is not None and z.evenement_id != evenement.pk
    if z is None:
        loc = evenement.eglise.location if evenement.eglise_id and evenement.eglise.location else None
        return {"existe": False, "actif": True, "latitude": loc.y if loc else None, "longitude": loc.x if loc else None,
                "rayon_m": 150, "libelle_lieu": "", "ouverture_min": 30, "fermeture_min": 90, "rappels": [5, 10, 20],
                "intervalle_min": 15, "qr_dynamique": False, "herite": False,
                "source_position": "assemblee" if loc else None}
    ouverture, fermeture = presence.fenetre(evenement, z)
    return {"existe": True, "herite": herite, "actif": z.actif, "latitude": z.position.y, "longitude": z.position.x,
            "rayon_m": z.rayon_m, "libelle_lieu": z.libelle_lieu, "ouverture_min": z.ouverture_min,
            "fermeture_min": z.fermeture_min, "rappels": z.rappels, "intervalle_min": z.intervalle_min,
            "qr_dynamique": z.qr_dynamique, "ouverture": ouverture, "fermeture": fermeture,
            "planning": presence.planning_rappels(z, ouverture, fermeture)[:10]}


class ZonePresenceView(EvenementBase):
    """Présence intelligente d'un événement : zone (carte, rayon), horaires de pointage, rappels, activation."""

    def get(self, request, pk):
        return Response(presenter_zone(self.objet(pk)))

    def put(self, request, pk):
        from django.contrib.gis.geos import Point
        evenement = self.objet(pk)
        self.exiger("update", evenement.eglise_id)
        ser = ZoneSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        cible = evenement  # une zone héritée de la série se modifie sur l'événement d'origine
        z = presence.zone_de(evenement)
        if z is not None and z.evenement_id != evenement.pk:
            cible = z.evenement
            self.exiger("update", cible.eglise_id)
        valeurs = {"actif": d["actif"], "position": Point(d["longitude"], d["latitude"], srid=4326),
                   "rayon_m": d["rayon_m"], "libelle_lieu": d.get("libelle_lieu", ""), "ouverture_min": d["ouverture_min"],
                   "fermeture_min": d["fermeture_min"], "rappels": sorted(set(d["rappels"])),
                   "intervalle_min": d["intervalle_min"], "qr_dynamique": d["qr_dynamique"]}
        avant = ZonePresence.objects.filter(evenement=cible).first()
        zone, _ = ZonePresence.objects.update_or_create(evenement=cible, defaults={**valeurs, "cree_par": request.user})
        if avant is not None and avant.actif and not zone.actif:
            presence.arreter_pour_evenement(cible, "inactive")
            for enfant in cible.children.all():
                presence.arreter_pour_evenement(enfant, "inactive")
        presence.notifier_zones(cible)
        tracer(request, "zone_presence", cible, actif=zone.actif, rayon=zone.rayon_m)
        return Response(presenter_zone(self.objet(pk)))

    def delete(self, request, pk):
        evenement = self.objet(pk)
        self.exiger("update", evenement.eglise_id)
        z = ZonePresence.objects.filter(evenement=evenement).first()
        if z:
            presence.arreter_pour_evenement(evenement, "inactive")
            z.delete()
            presence.notifier_zones(evenement)
            tracer(request, "suppression_zone_presence", evenement)
        return Response(presenter_zone(self.objet(pk)))


class SupervisionPresenceView(EvenementBase):
    """Supervision en temps réel : détectés, confirmés, en attente, sortis, refus et taux de confirmation."""

    def get(self, request, pk):
        evenement = self.objet(pk)
        maintenant = timezone.now()
        detections = list(DetectionPresence.objects.filter(evenement=evenement).select_related("fidele__user")
                          .order_by("-updated_at")[:300])
        confirmes_qr = set(ParticipationEvenement.objects.filter(evenement=evenement, qr_code_scanned=True)
                           .values_list("fidele_id", flat=True))
        E = DetectionPresence.Etat
        en_attente = [d for d in detections if d.etat == E.DANS_ZONE and d.fidele_id not in confirmes_qr]
        sortis = [d for d in detections if d.etat == E.HORS_ZONE and d.fidele_id not in confirmes_qr]
        confirmes_apres_detection = [d for d in detections if d.fidele_id in confirmes_qr]
        detectes = len(detections) - len([d for d in detections if d.etat == E.REFUSEE])
        z = presence.zone_de(evenement)
        etat_pointage = None
        if z is not None:
            ouverture, fermeture = presence.fenetre(evenement, z)
            etat_pointage = ("inactif" if not z.actif else "a_venir" if maintenant < ouverture
                             else "ouvert" if maintenant <= fermeture else "ferme")
        return Response({
            "pointage": etat_pointage, "horodatage": maintenant,
            "compteurs": {"detectes": detectes, "en_attente": len(en_attente), "sortis": len(sortis),
                          "confirmes_apres_detection": len(confirmes_apres_detection),
                          "confirmes_total": len(confirmes_qr),
                          "refus": len([d for d in detections if d.etat == E.REFUSEE]),
                          "taux_confirmation": round(100 * len(confirmes_apres_detection) / detectes) if detectes else None},
            "personnes": [{"nom": _nom(d.fidele), "etat": "confirmee" if d.fidele_id in confirmes_qr else d.etat,
                           "premiere_entree": d.premiere_entree, "derniere_position": d.derniere_position,
                           "derniere_sortie": d.derniere_sortie, "distance_m": d.distance_m, "entrees": d.entrees}
                          for d in detections[:100]],
        })


class QrDynamiqueView(EvenementBase):
    """QR code dynamique à afficher sur place (renouvelé toutes les 30 s, valable 90 s)."""

    def get(self, request, pk):
        q = presence.qr_dynamique(self.objet(pk))
        return Response({**q, "svg": presence.qr_svg(q["contenu"])})


class AffichePresenceView(EvenementBase):
    """Affiche A4 « Confirmez votre présence » (PDF) : aperçu dans la console (?telecharger=1 pour télécharger).
    Même périmètre que la fiche de l'événement (evenements.view sur son assemblée)."""

    def get(self, request, pk):
        from django.http import HttpResponse
        from django.views.decorators.clickjacking import xframe_options_sameorigin

        from event import affiche
        evenement = self.objet(pk)
        pdf = affiche.generer(evenement, affiche.liens_application(request))
        reponse = HttpResponse(pdf, content_type="application/pdf")
        mode = "attachment" if request.query_params.get("telecharger") else "inline"
        reponse["Content-Disposition"] = f'{mode}; filename="{affiche.nom_fichier(evenement)}"'
        reponse["Cache-Control"] = "private, no-store"
        tracer(request, "affiche_presence", evenement, mode=mode)
        return xframe_options_sameorigin(lambda r: reponse)(request)


class ParticipantsView(EvenementBase):
    def get(self, request, pk):
        evenement = self.objet(pk)
        qs = (ParticipationEvenement.objects.filter(evenement=evenement)
              .select_related("fidele__user", "fidele__eglise"))
        if request.query_params.get("q"):
            q = request.query_params["q"]
            qs = qs.filter(Q(fidele__user__first_name__icontains=q) | Q(fidele__user__last_name__icontains=q))
        if request.query_params.get("present") in ("0", "1"):
            qs = qs.filter(qr_code_scanned=request.query_params["present"] == "1")
        qs = ordonner(qs, request, {"nom": ("fidele__user__last_name", "fidele__user__first_name"),
                                    "date": ("date",)}, "nom")
        if request.query_params.get("export") == "csv":
            if not request.grants.has("evenements.export", evenement.eglise_id) and not request.grants.is_national(
                    "evenements.export"):
                raise PermissionDenied("Export non autorisé.")
            tracer(request, "export_participants", evenement)
            return export_csv(f"participants-{evenement.code}", ["Nom", "E-mail", "Assemblée", "Présent", "Inscrit le"],
                              ([_nom(p.fidele), p.fidele.user.email, p.fidele.eglise.name if p.fidele.eglise_id else "",
                                "oui" if p.qr_code_scanned else "non", timezone.localtime(p.date).strftime("%d/%m/%Y %H:%M")]
                               for p in qs))
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        return pagination.get_paginated_response([
            {"id": p.pk, "fidele": {"id": p.fidele_id, "name": _nom(p.fidele)}, "eglise": _ref(p.fidele.eglise),
             "present": p.qr_code_scanned, "date": p.date, "commentaire": p.commentaire} for p in page])

    def post(self, request, pk):
        """Inscription manuelle d'un fidèle du périmètre (idempotente)."""
        evenement = self.objet(pk)
        self.exiger("update", evenement.eglise_id)
        fidele_id = request.data.get("fidele")
        fidele = get_object_or_404(request.grants.filter(Fidele.objects.exclude(is_deleted=1), "fideles.view"),
                                   pk=fidele_id) if str(fidele_id).isdigit() else None
        if fidele is None:
            return Response({"fidele": ["Fidèle introuvable dans votre périmètre."]}, status=400)
        try:
            with transaction.atomic():
                p, cree = ParticipationEvenement.objects.get_or_create(
                    evenement=evenement, fidele=fidele, defaults={"qr_code_scanned": bool(request.data.get("present"))})
        except IntegrityError:
            p, cree = ParticipationEvenement.objects.get(evenement=evenement, fidele=fidele), False
        tracer(request, "inscription_evenement", evenement, fidele=fidele.pk)
        return Response({"id": p.pk, "cree": cree}, status=status.HTTP_201_CREATED if cree else status.HTTP_200_OK)


class ParticipantDetailView(EvenementBase):
    def patch(self, request, pk, participation):
        evenement = self.objet(pk)
        self.exiger("update", evenement.eglise_id)
        p = get_object_or_404(ParticipationEvenement, pk=participation, evenement=evenement)
        if not isinstance(request.data.get("present"), bool):
            return Response({"present": ["Valeur booléenne attendue."]}, status=400)
        p.qr_code_scanned = request.data["present"]
        p.save(update_fields=["qr_code_scanned"])
        tracer(request, "presence_evenement", evenement, participation=p.pk, present=p.qr_code_scanned)
        return Response({"id": p.pk, "present": p.qr_code_scanned})

    def delete(self, request, pk, participation):
        evenement = self.objet(pk)
        self.exiger("update", evenement.eglise_id)
        p = get_object_or_404(ParticipationEvenement, pk=participation, evenement=evenement)
        tracer(request, "desinscription_evenement", evenement, fidele=p.fidele_id)
        p.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TypesEvenementView(ConsoleAPIView):
    required_permission = "evenements.view"

    def get(self, request):
        return Response({"types": [_ref(t) for t in TypeEvent.objects.order_by("name")],
                         "regles": [{"id": k, "name": v} for k, v in REGLES.items()]})


# ---- Lot 06 : programme et attestations ------------------------------------------------------------------
class ProgrammeSerializer(serializers.Serializer):
    debut = serializers.DateTimeField()
    fin = serializers.DateTimeField(required=False, allow_null=True)
    titre = serializers.CharField(max_length=200)
    intervenant = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    fonction = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    description = serializers.CharField(required=False, allow_blank=True, default="")
    lieu = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")

    def validate(self, data):
        if data.get("fin") and data["fin"] < data["debut"]:
            raise serializers.ValidationError({"fin": "La fin doit suivre le début."})
        return data


class ProgrammeConsoleView(EvenementBase):
    def get(self, request, pk):
        from event.api_v2 import programme
        return Response(programme(self.objet(pk)))

    def post(self, request, pk):
        evenement = self.objet(pk)
        self.exiger("update", evenement.eglise_id)
        ser = ProgrammeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        from event.models import ProgrammeItem
        ProgrammeItem.objects.create(evenement=evenement, **ser.validated_data)
        tracer(request, "programme_evenement", evenement)
        from event.api_v2 import programme
        return Response(programme(evenement), status=status.HTTP_201_CREATED)


class ProgrammeItemConsoleView(EvenementBase):
    def patch(self, request, pk, item):
        evenement = self.objet(pk)
        self.exiger("update", evenement.eglise_id)
        from event.models import ProgrammeItem
        obj = get_object_or_404(ProgrammeItem, pk=item, evenement=evenement)
        ser = ProgrammeSerializer(data={**{f: getattr(obj, f) for f in ProgrammeSerializer().fields}, **request.data})
        ser.is_valid(raise_exception=True)
        for k, v in ser.validated_data.items():
            setattr(obj, k, v)
        obj.save()
        from event.api_v2 import programme
        return Response(programme(evenement))

    def delete(self, request, pk, item):
        evenement = self.objet(pk)
        self.exiger("update", evenement.eglise_id)
        from event.models import ProgrammeItem
        get_object_or_404(ProgrammeItem, pk=item, evenement=evenement).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AttestationConsoleView(EvenementBase):
    def get(self, request, pk, participation):
        from event.attestations import attestation_pdf, attestation_valide
        evenement = self.objet(pk)
        p = get_object_or_404(ParticipationEvenement.objects.select_related("fidele__user", "evenement__eglise"),
                              pk=participation, evenement=evenement)
        if not attestation_valide(p):
            return Response({"detail": "Attestation disponible après l'événement, pour une présence enregistrée."},
                            status=400)
        tracer(request, "attestation_presence", evenement, participation=p.pk)
        return attestation_pdf(request, p)

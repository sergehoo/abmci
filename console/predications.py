"""Médiathèque → prédications intelligentes et traduction (`mediatheque.*`) : import de la transcription,
analyse et traduction par l'IA (tâches de fond), relecture, publication (`mediatheque.manage`)."""
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from abmci.services.acces import nom
from ia import client as ia
from ia import transcription
from ia.models import LANGUES, AnalysePredication, Traduction
from ia.sous_titres import ecrire_srt, ecrire_vtt, lire
from mediatheque.models import Media

from .listes import tracer
from .views import ConsoleAPIView

TAILLE_MAX = 2 * 1024 * 1024


class Base(ConsoleAPIView):
    required_permission = "mediatheque.view"
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def medias(self):
        scope = self.request.grants.eglises_for("mediatheque.view")
        qs = Media.objects.select_related("eglise")
        return qs if scope is None else qs.filter(Q(eglise__isnull=True) | Q(eglise_id__in=scope))

    def exiger(self, action, eglise_id):
        g = self.request.grants
        if not (g.has(f"mediatheque.{action}", eglise_id) if eglise_id else g.is_national(f"mediatheque.{action}")):
            raise PermissionDenied("Action non autorisée pour ce contenu (portée nationale pour un contenu commun).")

    def exiger_ia(self, fonction):
        try:
            ia.verifier_disponibilite(fonction)
        except ia.IAIndisponible as e:
            raise PermissionDenied(e.message)


def _traduction(t, complet=False):
    data = {"id": t.id, "langue": t.langue, "label": t.get_langue_display(), "statut": t.statut, "statut_label": t.get_statut_display(),
            "erreur": t.erreur, "resume": t.resume, "fiche": t.fiche, "nb_sous_titres": len(t.sous_titres),
            "valide_par": nom(t.valide_par), "valide_le": t.valide_le}
    if complet:
        data["sous_titres"] = t.sous_titres
    return data


def _analyse(a):
    if a is None:
        return None
    return {"id": a.pk, "statut": a.statut, "statut_label": a.get_statut_display(), "erreur": a.erreur, "source": a.source,
            "transcription": a.transcription, "nb_segments": len(a.segments), "resume": a.resume, "chapitres": a.chapitres,
            "versets": a.versets, "fiche": a.fiche, "mots_cles": a.mots_cles, "genere_le": a.genere_le,
            "valide_par": nom(a.valide_par), "valide_le": a.valide_le,
            "traductions": [_traduction(t) for t in a.traductions.all().order_by("langue")]}


class PredicationsView(Base):
    def get(self, request):
        qs = self.medias().filter(type__in=[Media.Type.VIDEO, Media.Type.AUDIO]).order_by("-date", "-created_at")
        if request.query_params.get("q"):
            qs = qs.filter(titre__icontains=request.query_params["q"][:80])
        analyses = {a.media_id: a for a in AnalysePredication.objects.filter(media__in=qs[:200])}
        return Response({"configure": ia.configuree(), "langues": [{"code": c, "label": lbl} for c, lbl in LANGUES],
                         "medias": [{"id": m.pk, "titre": m.titre, "orateur": m.orateur, "date": m.date, "publie": m.publie,
                                     "slug": m.slug, "statut": analyses[m.pk].statut if m.pk in analyses else None,
                                     "statut_label": analyses[m.pk].get_statut_display() if m.pk in analyses else "Sans transcription"}
                                    for m in qs[:200]]})


class EditionSerializer(serializers.Serializer):
    resume = serializers.CharField(required=False, allow_blank=True, max_length=5000)
    chapitres = serializers.ListField(child=serializers.DictField(), required=False, max_length=20)
    fiche = serializers.DictField(required=False)
    mots_cles = serializers.ListField(child=serializers.CharField(max_length=60), required=False, max_length=10)


class PredicationView(Base):
    def objet(self, pk):
        m = get_object_or_404(self.medias(), pk=pk)
        return m, AnalysePredication.objects.filter(media=m).first()

    def get(self, request, pk):
        m, a = self.objet(pk)
        return Response({"media": {"id": m.pk, "titre": m.titre, "orateur": m.orateur, "slug": m.slug, "publie": m.publie,
                                   "audio": transcription.transcriptible(m)},
                         "analyse": _analyse(a), "configure": ia.configuree(),
                         "transcription_auto": transcription.disponible() and transcription.transcriptible(m),
                         "droits": {"update": self.peut("update", m), "manage": self.peut("manage", m)}})

    def peut(self, action, m):
        g = self.request.grants
        return g.has(f"mediatheque.{action}", m.eglise_id) if m.eglise_id else g.is_national(f"mediatheque.{action}")

    def post(self, request, pk):
        """Import de la transcription (texte ou fichier .vtt / .srt / .txt), analyse, publication."""
        m, a = self.objet(pk)
        action = request.data.get("action", "importer")
        if action == "importer":
            self.exiger("update", m.eglise_id)
            fichier = request.FILES.get("fichier")
            if fichier:
                if fichier.size > TAILLE_MAX:
                    return Response({"fichier": ["Fichier limité à 2 Mo."]}, status=400)
                contenu = fichier.read().decode("utf-8-sig", errors="replace")
            else:
                contenu = str(request.data.get("texte") or "")
            segments = lire(contenu)
            transcription = " ".join(s["texte"] for s in segments) if segments else contenu.strip()
            if len(transcription) < 200:
                return Response({"texte": ["Transcription trop courte (200 caractères au moins)."]}, status=400)
            source = ("vtt" if contenu.lstrip().startswith("WEBVTT") else "srt") if segments else "texte"
            with transaction.atomic():
                a, _ = AnalysePredication.objects.update_or_create(media=m, defaults={
                    "transcription": transcription[:200_000], "segments": segments, "source": source,
                    "statut": AnalysePredication.Statut.TRANSCRIPTION, "resume": "", "chapitres": [], "versets": [],
                    "fiche": {}, "mots_cles": [], "erreur": "", "valide_par": None, "valide_le": None})
                a.traductions.all().delete()  # traductions périmées
            tracer(request, "import_transcription", m)
            return Response(self.get(request, pk).data, status=status.HTTP_201_CREATED)
        if action == "transcrire":
            self.exiger("update", m.eglise_id)
            if not (transcription.disponible() and transcription.transcriptible(m)):
                return Response({"detail": "Transcription automatique indisponible pour ce contenu."}, status=400)
            if a is not None and a.statut in (AnalysePredication.Statut.TRANSCRIRE, AnalysePredication.Statut.EN_COURS):
                return Response({"detail": "Traitement déjà en cours."}, status=409)
            AnalysePredication.objects.update_or_create(media=m, defaults={"statut": AnalysePredication.Statut.TRANSCRIRE,
                                                                           "erreur": ""} if a else {
                "statut": AnalysePredication.Statut.TRANSCRIRE, "transcription": ""})
            from ia.tasks import transcrire_predication
            transaction.on_commit(lambda: transcrire_predication.delay(m.pk, request.user.pk))
            tracer(request, "transcription_auto", m)
            return Response(self.get(request, pk).data, status=status.HTTP_202_ACCEPTED)
        if a is None or not a.transcription:
            return Response({"detail": "Importez d'abord la transcription."}, status=400)
        if action == "analyser":
            self.exiger("update", m.eglise_id)
            self.exiger_ia("predication")
            if a.statut in (AnalysePredication.Statut.EN_COURS, AnalysePredication.Statut.TRANSCRIRE):
                return Response({"detail": "Traitement déjà en cours."}, status=409)
            AnalysePredication.objects.filter(pk=a.pk).update(statut=AnalysePredication.Statut.EN_COURS, erreur="")
            from ia.tasks import analyser_predication
            transaction.on_commit(lambda: analyser_predication.delay(a.pk, request.user.pk))
            tracer(request, "analyse_predication", m)
        elif action in ("publier", "depublier"):
            self.exiger("manage", m.eglise_id)
            if action == "publier" and a.statut not in (AnalysePredication.Statut.A_VALIDER, AnalysePredication.Statut.PUBLIEE):
                return Response({"detail": "Seule une analyse relue peut être publiée."}, status=400)
            AnalysePredication.objects.filter(pk=a.pk).update(
                statut=AnalysePredication.Statut.PUBLIEE if action == "publier" else AnalysePredication.Statut.A_VALIDER,
                valide_par=request.user if action == "publier" else None, valide_le=timezone.now() if action == "publier" else None)
            tracer(request, f"{action}_predication", m)
        else:
            return Response({"action": ["importer, transcrire, analyser, publier ou depublier."]}, status=400)
        return Response(self.get(request, pk).data)

    def patch(self, request, pk):
        """Relecture : corrections humaines du résumé, des chapitres, de la fiche et des thèmes."""
        m, a = self.objet(pk)
        self.exiger("update", m.eglise_id)
        if a is None or a.statut not in (AnalysePredication.Statut.A_VALIDER, AnalysePredication.Statut.PUBLIEE):
            return Response({"detail": "Aucune analyse à relire."}, status=400)
        ser = EditionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        for k, v in ser.validated_data.items():
            setattr(a, k, v)
        a.save()
        tracer(request, "relecture_predication", m)
        return Response(self.get(request, pk).data)


class TraductionsView(PredicationView):
    http_method_names = ["post", "options"]

    def post(self, request, pk):
        m, a = self.objet(pk)
        self.exiger("update", m.eglise_id)
        self.exiger_ia("traduction")
        langue = request.data.get("langue")
        if langue not in dict(LANGUES):
            return Response({"langue": ["Langue non prise en charge."]}, status=400)
        if a is None or a.statut not in (AnalysePredication.Statut.A_VALIDER, AnalysePredication.Statut.PUBLIEE):
            return Response({"detail": "Faites d'abord analyser et relire la prédication."}, status=400)
        t, _ = Traduction.objects.update_or_create(analyse=a, langue=langue, defaults={
            "statut": Traduction.Statut.EN_COURS, "erreur": "", "sous_titres": [], "resume": "", "fiche": {},
            "valide_par": None, "valide_le": None})
        from ia.tasks import traduire_predication
        transaction.on_commit(lambda: traduire_predication.delay(t.pk, request.user.pk))
        tracer(request, "traduction_predication", m, langue=langue)
        return Response(_traduction(t), status=status.HTTP_201_CREATED)


class TraductionView(Base):
    def objet(self, pk):
        t = get_object_or_404(Traduction.objects.select_related("analyse__media"), pk=pk, analyse__media__in=self.medias())
        return t, t.analyse.media

    def get(self, request, pk):
        t, _ = self.objet(pk)
        fmt = request.query_params.get("format")
        if fmt in ("vtt", "srt"):
            if not t.sous_titres:
                return Response({"detail": "Aucun sous-titre."}, status=404)
            resp = HttpResponse(ecrire_vtt(t.sous_titres) if fmt == "vtt" else ecrire_srt(t.sous_titres),
                                content_type="text/vtt; charset=utf-8" if fmt == "vtt" else "application/x-subrip; charset=utf-8")
            resp["Content-Disposition"] = f'attachment; filename="{t.analyse.media.slug}-{t.langue}.{fmt}"'
            return resp
        return Response(_traduction(t, complet=True))

    def patch(self, request, pk):
        t, m = self.objet(pk)
        self.exiger("update", m.eglise_id)
        if "sous_titres" in request.data:
            lignes = request.data["sous_titres"]
            if not isinstance(lignes, list) or len(lignes) != len(t.sous_titres):
                return Response({"sous_titres": ["Même nombre de lignes que l'original attendu."]}, status=400)
            t.sous_titres = [{**s, "texte": str(l.get("texte", "") if isinstance(l, dict) else l)[:500]} for s, l in zip(t.sous_titres, lignes)]
        if "resume" in request.data:
            t.resume = str(request.data["resume"])[:5000]
        if isinstance(request.data.get("fiche"), dict):
            t.fiche = request.data["fiche"]
        t.save()
        return Response(_traduction(t, complet=True))

    def post(self, request, pk):
        t, m = self.objet(pk)
        self.exiger("manage", m.eglise_id)
        action = request.data.get("action")
        if action == "publier" and t.statut in (Traduction.Statut.A_VALIDER, Traduction.Statut.PUBLIEE):
            t.statut, t.valide_par, t.valide_le = Traduction.Statut.PUBLIEE, request.user, timezone.now()
        elif action == "depublier":
            t.statut, t.valide_par, t.valide_le = Traduction.Statut.A_VALIDER, None, None
        else:
            return Response({"detail": "Action impossible dans cet état."}, status=400)
        t.save()
        tracer(request, f"{action}_traduction", m, langue=t.langue)
        return Response(_traduction(t))

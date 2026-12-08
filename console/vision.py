"""Vision spirituelle — administration (permission `vision.*`).

Thèmes annuels et mensuels (brouillon → validation pastorale → validé, lancement officiel à la date), Parole du jour
(calendrier prévisionnel, versets officiels programmés avec méditation, historique), temps forts de l'agenda et
référentiel de versets (catalogue, suggestions IA, validation pastorale). Les contenus officiels sont saisis par
l'équipe : rien n'est inventé ; le texte biblique est toujours lu dans l'édition."""
import calendar
import json
from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from bible.livres import code_de
from bible.models import VersetDuJourProgramme
from bible.services import libelle, texte_passage
from connais_eglise import balisage
from connais_eglise.balisage import nettoyer
from vision import calendrier, services
from vision.models import ParoleDuJour, TempsFort, ThemeSpirituel, VersetReferentiel
from vision.moteur import apercu, presenter as presenter_parole, temps_forts as temps_forts_du_jour
from vision.references import analyser, cle as cle_de, passage, valider as valider_references

from .listes import ConsolePagination, tracer
from .views import ConsoleAPIView

Statut = ThemeSpirituel.Statut


def _liste(valeur):
    """Liste reçue en JSON ou en champ de formulaire (chaîne JSON, ou lignes)."""
    if valeur is None:
        return None
    if isinstance(valeur, (list, tuple)):
        return [str(v).strip() for v in valeur if str(v).strip()]
    valeur = str(valeur).strip()
    if valeur.startswith("["):
        try:
            return [str(v).strip() for v in json.loads(valeur) if str(v).strip()]
        except ValueError:
            raise ValidationError({"detail": "Liste invalide."})
    return [v.strip() for v in valeur.replace(";", "\n").splitlines() if v.strip()]


def _bool(valeur, defaut):
    if valeur is None:
        return defaut
    return str(valeur).lower() in ("1", "true", "oui", "on")


def _date(valeur, champ):
    try:
        return serializers.DateField().to_internal_value(valeur)
    except serializers.ValidationError:
        raise ValidationError({champ: ["Date invalide (AAAA-MM-JJ)."]})


class Base(ConsoleAPIView):
    required_permission = "vision.view"
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def exiger(self, action, eglise_id=None):
        g = self.request.grants
        ok = g.has(f"vision.{action}", eglise_id) if eglise_id else g.is_national(f"vision.{action}")
        if not ok:
            raise PermissionDenied("Action non autorisée (portée nationale requise pour un contenu commun)."
                                   if not eglise_id else "Action non autorisée pour cette assemblée.")


# ------------------------------------------------------------------------------------------------ référentiels
class CodesView(Base):
    def get(self, request):
        annee = timezone.localdate().year
        return Response({
            "themes": [{"code": c, "libelle": l} for c, l in calendrier.THEMES.items()],
            "circonstances": [{"code": c, "libelle": l} for c, l in calendrier.CIRCONSTANCES.items()],
            "fonds": list(calendrier.FONDS),
            "types_temps_forts": [{"code": c, "libelle": l} for c, l in TempsFort.Type.choices],
            "fetes": calendrier.calendrier(annee) + calendrier.calendrier(annee + 1),
            "droits": {a: request.grants.is_national(f"vision.{a}") for a in ("create", "update", "delete", "manage")},
        })


class ApercuView(Base):
    """Aperçu du texte enrichi (exhortation, méditation) : mêmes blocs que l'application."""

    def post(self, request):
        texte = str(request.data.get("texte", ""))[:balisage.LONGUEUR_MAX]
        propre = balisage.nettoyer(texte)
        return Response({"blocs": balisage.en_blocs(propre), "references": balisage.references_de(propre),
                         "nettoye": propre != texte.strip().replace("\r\n", "\n"), "texte_nettoye": propre})


# ------------------------------------------------------------------------------------------------ thèmes
class ThemesView(Base):
    def get(self, request):
        qs = ThemeSpirituel.objects.select_related("parent").order_by("-annee", "niveau", "mois")
        if request.query_params.get("niveau") in ThemeSpirituel.Niveau.values:
            qs = qs.filter(niveau=request.query_params["niveau"])
        if request.query_params.get("annee", "").isdigit():
            qs = qs.filter(annee=int(request.query_params["annee"]))
        if request.query_params.get("statut") in Statut.values:
            qs = qs.filter(statut=request.query_params["statut"])
        elif not request.query_params.get("retires"):
            qs = qs.exclude(statut=Statut.RETIRE)
        jour = timezone.localdate()
        return Response([{**services.presenter_court(t, request), "statut": t.statut,
                          "statut_libelle": t.get_statut_display(), "parent_id": t.parent_id,
                          "lance_le": t.lance_le, "a_venir": t.debut > jour, "archive": t.fin < jour,
                          "a_visuel": bool(t.visuel)} for t in qs[:300]])

    def post(self, request):
        self.exiger("create")
        t = ThemeSpirituel(cree_par=request.user)
        _appliquer(t, request, creation=True)
        tracer(request, "creation_theme_vision", t, titre=t.titre)
        return Response(services.presenter_console(t, request), status=status.HTTP_201_CREATED)


def _appliquer(t, request, creation=False):
    d = request.data
    if t.statut == Statut.VALIDE and not request.grants.is_national("vision.manage"):
        raise PermissionDenied("Thème validé : seule la validation pastorale peut le modifier.")
    if creation or "niveau" in d:
        if d.get("niveau") not in ThemeSpirituel.Niveau.values:
            raise ValidationError({"niveau": ["Niveau attendu : annuel ou mensuel."]})
        t.niveau = d["niveau"]
    for champ in ("annee", "mois"):
        if champ in d:
            v = d.get(champ)
            setattr(t, champ, int(v) if str(v or "").isdigit() else None)
    if not t.annee or not (2000 <= t.annee <= 2100):
        raise ValidationError({"annee": ["Année invalide."]})
    if t.niveau == ThemeSpirituel.Niveau.MENSUEL:
        if not t.mois or not 1 <= t.mois <= 12:
            raise ValidationError({"mois": ["Mois attendu (1 à 12)."]})
    else:
        t.mois = None
    for champ, long_max in (("titre", 160), ("sous_titre", 200), ("auteur", 120), ("version", 16)):
        if champ in d:
            setattr(t, champ, str(d.get(champ) or "").strip()[:long_max])
    if not t.titre:
        raise ValidationError({"titre": ["Titre requis."]})
    if "video_url" in d:
        url = str(d.get("video_url") or "").strip()
        if url and not url.startswith("https://"):
            raise ValidationError({"video_url": ["Lien https attendu."]})
        t.video_url = url[:200]
    if "exhortation" in d:
        t.exhortation = nettoyer(str(d.get("exhortation") or ""))
    if "credo" in d:
        t.credo = "\n".join(l.strip() for l in str(d.get("credo") or "").splitlines() if l.strip())[:20000]
    if "fond" in d:
        t.fond = d["fond"] if d.get("fond") in calendrier.FONDS else "aube"
    if "themes" in d:
        t.themes = [c for c in (_liste(d.get("themes")) or []) if c in calendrier.THEMES]
    if "references" in d:
        try:
            t.references = valider_references(t.version or "LSG", _liste(d.get("references")) or [])
        except ValueError as e:
            raise ValidationError({"references": [str(e)]})
    t.publier_fil = _bool(d.get("publier_fil"), t.publier_fil)
    t.notifier = _bool(d.get("notifier"), t.notifier)
    # Période : par défaut l'année ou le mois civil ; programmable librement à l'intérieur
    defaut_debut = date(t.annee, t.mois or 1, 1)
    defaut_fin = date(t.annee, t.mois, calendar.monthrange(t.annee, t.mois)[1]) if t.mois else date(t.annee, 12, 31)
    t.debut = _date(d["debut"], "debut") if d.get("debut") else (t.debut if not creation and t.debut else defaut_debut)
    t.fin = _date(d["fin"], "fin") if d.get("fin") else (t.fin if not creation and t.fin else defaut_fin)
    if t.fin < t.debut:
        raise ValidationError({"fin": ["La fin précède le début."]})
    if t.niveau == ThemeSpirituel.Niveau.MENSUEL:
        t.parent = ThemeSpirituel.objects.filter(niveau=ThemeSpirituel.Niveau.ANNUEL, annee=t.annee) \
            .exclude(statut=Statut.RETIRE).first()
    fichiers = {}
    try:
        if request.FILES.get("visuel"):
            fichiers["visuel"], fichiers["visuel_web"] = services.preparer_visuel(request.FILES["visuel"])
        for champ in ("audio", "credo_audio"):
            if request.FILES.get(champ):
                fichiers[champ] = services.verifier_audio(request.FILES[champ])
    except services.VisuelInvalide as e:
        raise ValidationError({"detail": str(e)})
    for champ in ("visuel", "audio", "credo_audio"):
        if _bool(d.get(f"retirer_{champ}"), False):
            getattr(t, champ).delete(save=False)
            setattr(t, champ, None)
            if champ == "visuel" and t.visuel_web:
                t.visuel_web.delete(save=False)
                t.visuel_web = None
    for champ, f in fichiers.items():
        getattr(t, champ).save(f.name, f, save=False)
    try:
        with transaction.atomic():
            t.save()
            if t.niveau == ThemeSpirituel.Niveau.ANNUEL:  # rattache les mois déjà saisis
                ThemeSpirituel.objects.filter(niveau=ThemeSpirituel.Niveau.MENSUEL, annee=t.annee).update(parent=t)
    except IntegrityError:
        raise ValidationError({"detail": "Un thème existe déjà pour cette période."})
    services.vider_cache()


class ThemeView(Base):
    def objet(self, pk):
        return get_object_or_404(ThemeSpirituel.objects.select_related("parent", "valide_par", "soumis_par",
                                                                       "cree_par"), pk=pk)

    def get(self, request, pk):
        return Response(services.presenter_console(self.objet(pk), request))

    def patch(self, request, pk):
        self.exiger("update")
        t = self.objet(pk)
        if t.statut == Statut.RETIRE:
            raise ValidationError({"detail": "Thème retiré : restaurez-le d'abord en brouillon."})
        _appliquer(t, request)
        tracer(request, "modification_theme_vision", t)
        return Response(services.presenter_console(t, request))

    def delete(self, request, pk):
        self.exiger("delete")
        t = self.objet(pk)
        if t.statut != Statut.BROUILLON or t.lance_le:
            raise ValidationError({"detail": "Seul un brouillon jamais lancé peut être supprimé (sinon : retirer)."})
        tracer(request, "suppression_theme_vision", t, titre=t.titre)
        t.delete()
        services.vider_cache()
        return Response(status=status.HTTP_204_NO_CONTENT)


class StatutThemeView(Base):
    """Circuit éditorial : soumettre (équipe) ; valider, refuser, retirer, restaurer (validation pastorale)."""

    def post(self, request, pk):
        t = get_object_or_404(ThemeSpirituel, pk=pk)
        action = request.data.get("action")
        motif = str(request.data.get("motif") or "").strip()[:2000]
        maintenant = timezone.now()
        if action == "soumettre":
            self.exiger("update")
            if t.statut != Statut.BROUILLON:
                raise ValidationError({"detail": "Seul un brouillon peut être soumis."})
            if not t.references:
                raise ValidationError({"detail": "Indiquez au moins un passage avant de soumettre."})
            t.statut, t.soumis_par, t.soumis_le = Statut.EN_VALIDATION, request.user, maintenant
        elif action == "valider":
            self.exiger("manage")
            if t.statut not in (Statut.EN_VALIDATION, Statut.BROUILLON):
                raise ValidationError({"detail": "Thème déjà validé ou retiré."})
            if not t.references:
                raise ValidationError({"detail": "Un thème validé doit comporter au moins un passage."})
            t.statut, t.valide_par, t.valide_le, t.motif = Statut.VALIDE, request.user, maintenant, motif
        elif action == "refuser":
            self.exiger("manage")
            if t.statut != Statut.EN_VALIDATION:
                raise ValidationError({"detail": "Seul un thème en validation peut être renvoyé."})
            if not motif:
                raise ValidationError({"motif": ["Indiquez les observations pastorales."]})
            t.statut, t.motif = Statut.BROUILLON, motif
        elif action == "retirer":
            self.exiger("manage")
            t.statut = Statut.RETIRE
        elif action == "restaurer":
            self.exiger("manage")
            if t.statut != Statut.RETIRE:
                raise ValidationError({"detail": "Seul un thème retiré peut être restauré."})
            t.statut = Statut.BROUILLON
        else:
            raise ValidationError({"action": ["Action inconnue."]})
        try:
            t.save()
        except IntegrityError:
            raise ValidationError({"detail": "Un autre thème occupe déjà cette période."})
        services.vider_cache()
        tracer(request, f"theme_vision_{action}", t, motif=motif[:200])
        return Response(services.presenter_console(t, request))


class LancementThemeView(Base):
    """Lancement officiel immédiat d'un thème validé et commencé (sinon fait automatiquement à sa date)."""

    def post(self, request, pk):
        self.exiger("manage")
        t = get_object_or_404(ThemeSpirituel, pk=pk)
        if t.statut != Statut.VALIDE or t.debut > timezone.localdate():
            raise ValidationError({"detail": "Seul un thème validé et commencé peut être lancé."})
        if not services.lancer(t.pk):
            raise ValidationError({"detail": "Thème déjà lancé."})
        tracer(request, "lancement_theme_vision", t)
        t.refresh_from_db()
        return Response(services.presenter_console(t, request))


# ------------------------------------------------------------------------------------------------ Parole du jour
class CalendrierView(Base):
    """Mois de la Parole du jour : décision prévisionnelle de chaque jour (source, passage), fêtes, temps forts."""

    def get(self, request):
        jour = timezone.localdate()
        try:
            annee = int(request.query_params.get("annee") or jour.year)
            mois = int(request.query_params.get("mois") or jour.month)
            debut = date(annee, mois, 1)
        except ValueError:
            raise ValidationError({"detail": "Mois invalide."})
        fin = date(annee, mois, calendar.monthrange(annee, mois)[1])
        programmes = {p.date: p for p in VersetDuJourProgramme.objects.filter(date__range=(debut, fin))}
        jours = []
        simules = {}  # jours prévisionnels déjà calculés : l'aperçu respecte l'anti-répétition
        d = debut
        while d <= fin:
            a = apercu(d, simules=simules if d > jour else None)
            p = programmes.get(d)
            jours.append({"date": d, "fete": calendrier.libelle(calendrier.fete(d)) if calendrier.fete(d) else None,
                          "saison": calendrier.libelle(calendrier.saison(d)) if calendrier.saison(d) else None,
                          "temps_forts": [t.titre for t in temps_forts_du_jour(d)],
                          "programme": {"id": p.id, "statut": p.statut, "reference": libelle(
                              p.livre, p.chapitre, p.verset, p.verset_fin)} if p else None,
                          "parole": a, "passe": d < jour, "aujourdhui": d == jour})
            d += timedelta(days=1)
        return Response({"annee": annee, "mois": mois, "jours": jours})


def presenter_programme(p):
    return {"id": p.id, "date": p.date, "reference": libelle(p.livre, p.chapitre, p.verset, p.verset_fin),
            "version": p.version, "texte": texte_passage(p.version, p.livre, p.chapitre, p.verset, p.verset_fin),
            "meditation": p.meditation, "statut": p.statut, "audio": p.audio.url if p.audio else None,
            "valide_par": (p.valide_par.get_full_name() or p.valide_par.username) if p.valide_par_id else None}


class ProgrammesView(Base):
    def get(self, request):
        debut = timezone.localdate() - timedelta(days=31)
        qs = VersetDuJourProgramme.objects.select_related("valide_par").filter(date__gte=debut).order_by("date")
        return Response([presenter_programme(p) for p in qs[:400]])

    def post(self, request):
        """Programme (ou remplace) le verset officiel d'une date ; brouillon tant qu'il n'est pas validé."""
        self.exiger("create")
        d = request.data
        jour = _date(d.get("date"), "date")
        r = analyser(d.get("reference") or "")
        version = (d.get("version") or "LSG")[:16]
        if not r or not texte_passage(version, r["livre"], r["chapitre"], r["verset"], r.get("verset_fin")):
            raise ValidationError({"reference": ["Passage introuvable dans cette édition."]})
        existant = VersetDuJourProgramme.objects.filter(date=jour).first()
        if jour < timezone.localdate() or (existant and jour == timezone.localdate() and
                                           ParoleDuJour.objects.filter(date=jour, eglise__isnull=True).exists()):
            raise ValidationError({"date": ["Parole déjà diffusée pour cette date."]})
        valide = request.grants.is_national("vision.manage") and _bool(d.get("valider"), False)
        valeurs = {"livre": r["livre"], "chapitre": r["chapitre"], "verset": r["verset"],
                   "verset_fin": r.get("verset_fin"), "version": version, "cree_par": request.user,
                   "meditation": nettoyer(str(d.get("meditation") or ""))[:8000],
                   "statut": "valide" if valide else "brouillon", "valide_par": request.user if valide else None}
        p, _ = VersetDuJourProgramme.objects.update_or_create(date=jour, defaults=valeurs)
        if request.FILES.get("audio"):
            try:
                f = services.verifier_audio(request.FILES["audio"])
            except services.VisuelInvalide as e:
                raise ValidationError({"detail": str(e)})
            p.audio.save(f.name, f)
        services.vider_cache()
        tracer(request, "programmation_parole_du_jour", p, date=str(jour), statut=p.statut)
        return Response(presenter_programme(p), status=status.HTTP_201_CREATED)


class ProgrammeView(Base):
    def post(self, request, pk):
        """Validation pastorale d'un verset programmé."""
        self.exiger("manage")
        p = get_object_or_404(VersetDuJourProgramme, pk=pk)
        p.statut, p.valide_par = "valide", request.user
        p.save(update_fields=["statut", "valide_par"])
        services.vider_cache()
        tracer(request, "validation_parole_du_jour", p, date=str(p.date))
        return Response(presenter_programme(p))

    def delete(self, request, pk):
        self.exiger("delete")
        p = get_object_or_404(VersetDuJourProgramme, pk=pk)
        if p.date < timezone.localdate():
            raise ValidationError({"detail": "Historique : une parole passée n'est pas supprimée."})
        tracer(request, "suppression_parole_du_jour", p, date=str(p.date))
        p.delete()
        services.vider_cache()
        return Response(status=status.HTTP_204_NO_CONTENT)


class HistoriqueView(Base):
    def get(self, request):
        try:
            jours = max(1, min(int(request.query_params.get("jours") or 60), 400))
        except ValueError:
            jours = 60
        qs = ParoleDuJour.objects.filter(eglise__isnull=True, date__gte=timezone.localdate() - timedelta(days=jours))
        return Response([presenter_parole(p, request) for p in qs.order_by("-date")])


# ------------------------------------------------------------------------------------------------ temps forts
def presenter_temps_fort(t):
    return {"id": t.id, "titre": t.titre, "type": t.type, "type_libelle": t.get_type_display(), "debut": t.debut,
            "fin": t.fin, "eglise": {"id": t.eglise_id, "nom": t.eglise.name} if t.eglise_id else None,
            "evenement": t.evenement_id, "references": t.references, "themes": t.themes,
            "description": t.description, "actif": t.actif}


class TempsFortsView(Base):
    def get(self, request):
        portee = request.grants.eglises_for("vision.view")
        qs = TempsFort.objects.select_related("eglise").filter(fin__gte=timezone.localdate() - timedelta(days=60))
        if portee is not None:
            qs = qs.filter(Q(eglise__isnull=True) | Q(eglise_id__in=portee))
        return Response([presenter_temps_fort(t) for t in qs.order_by("debut")[:300]])

    def post(self, request):
        t = TempsFort(cree_par=request.user)
        _temps_fort(self, t, request.data)
        tracer(request, "creation_temps_fort", t, titre=t.titre)
        return Response(presenter_temps_fort(t), status=status.HTTP_201_CREATED)


def _temps_fort(vue, t, d):
    eglise_id = d.get("eglise") if "eglise" in d else t.eglise_id
    eglise_id = int(eglise_id) if str(eglise_id or "").isdigit() else None
    vue.exiger("create" if not t.pk else "update", eglise_id)
    if t.pk and t.eglise_id != eglise_id:
        vue.exiger("update", t.eglise_id)
    t.eglise_id = eglise_id
    if "titre" in d or not t.pk:
        t.titre = str(d.get("titre") or "").strip()[:160]
    if not t.titre:
        raise ValidationError({"titre": ["Titre requis."]})
    if "type" in d or not t.pk:
        if d.get("type") not in TempsFort.Type.values:
            raise ValidationError({"type": ["Type inconnu."]})
        t.type = d["type"]
    if "debut" in d or not t.pk:
        t.debut = _date(d.get("debut"), "debut")
    if "fin" in d or not t.pk:
        t.fin = _date(d.get("fin") or d.get("debut"), "fin")
    if t.fin < t.debut:
        raise ValidationError({"fin": ["La fin précède le début."]})
    if "references" in d:
        try:
            t.references = valider_references("LSG", _liste(d.get("references")) or [])
        except ValueError as e:
            raise ValidationError({"references": [str(e)]})
    if "themes" in d:
        t.themes = [c for c in (_liste(d.get("themes")) or []) if c in calendrier.THEMES]
    if "description" in d:
        t.description = str(d.get("description") or "")[:2000]
    if "actif" in d:
        t.actif = _bool(d.get("actif"), True)
    if "evenement" in d:
        t.evenement_id = int(d["evenement"]) if str(d.get("evenement") or "").isdigit() else None
    t.save()
    services.vider_cache()


class TempsFortView(Base):
    def patch(self, request, pk):
        t = get_object_or_404(TempsFort, pk=pk)
        _temps_fort(self, t, request.data)
        tracer(request, "modification_temps_fort", t)
        return Response(presenter_temps_fort(t))

    def delete(self, request, pk):
        t = get_object_or_404(TempsFort, pk=pk)
        self.exiger("delete" if t.eglise_id is None else "update", t.eglise_id)
        tracer(request, "suppression_temps_fort", t, titre=t.titre)
        t.delete()
        services.vider_cache()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------------------------------------ référentiel
def presenter_referentiel(v, version="LSG"):
    p = passage(version, {"livre": v.livre, "chapitre": v.chapitre, "verset": v.verset, "verset_fin": v.verset_fin})
    return {"id": v.id, "cle": v.cle, "reference": p["reference"] if p else v.cle, "texte": p["texte"] if p else "",
            "themes": v.themes, "circonstances": v.circonstances, "statut": v.statut,
            "statut_libelle": v.get_statut_display(), "source": v.source, "source_libelle": v.get_source_display(),
            "justification": v.justification, "valide_le": v.valide_le}


class ReferentielView(Base):
    def get(self, request):
        qs = VersetReferentiel.objects.all()
        if request.query_params.get("statut") in VersetReferentiel.Statut.values:
            qs = qs.filter(statut=request.query_params["statut"])
        tag = request.query_params.get("tag")
        if tag:
            qs = qs.filter(Q(themes__contains=[tag]) | Q(circonstances__contains=[tag]))
        q = (request.query_params.get("q") or "").strip()
        if q:
            code = code_de(q.split(" ")[0]) if q else None
            qs = qs.filter(livre=code) if code else qs.filter(cle__icontains=q)
        totaux = {s: VersetReferentiel.objects.filter(statut=s).count() for s in VersetReferentiel.Statut.values}
        page = ConsolePagination()
        lignes = page.paginate_queryset(qs.order_by("statut", "livre", "chapitre", "verset"), request, view=self)
        reponse = page.get_paginated_response([presenter_referentiel(v) for v in lignes])
        reponse.data["totaux"] = totaux
        return reponse

    def post(self, request):
        self.exiger("create")
        d = request.data
        r = analyser(d.get("reference") or "")
        if not r or not passage("LSG", r):
            raise ValidationError({"reference": ["Passage introuvable dans l'édition LSG."]})
        valide = request.grants.is_national("vision.manage") and _bool(d.get("valider"), False)
        v, cree = VersetReferentiel.objects.get_or_create(cle=cle_de(r), defaults={
            **r, "themes": [c for c in (_liste(d.get("themes")) or []) if c in calendrier.THEMES],
            "circonstances": [c for c in (_liste(d.get("circonstances")) or []) if c in calendrier.CIRCONSTANCES],
            "source": VersetReferentiel.Source.EQUIPE, "propose_par": request.user,
            "statut": VersetReferentiel.Statut.VALIDE if valide else VersetReferentiel.Statut.PROPOSE,
            "valide_par": request.user if valide else None, "valide_le": timezone.now() if valide else None})
        if not cree:
            raise ValidationError({"reference": ["Passage déjà présent dans le référentiel."]})
        tracer(request, "ajout_referentiel_parole", v, cle=v.cle)
        return Response(presenter_referentiel(v), status=status.HTTP_201_CREATED)


class ReferentielElementView(Base):
    def patch(self, request, pk):
        v = get_object_or_404(VersetReferentiel, pk=pk)
        d = request.data
        if "statut" in d:
            self.exiger("manage")
            if d["statut"] not in VersetReferentiel.Statut.values:
                raise ValidationError({"statut": ["Statut inconnu."]})
            v.statut = d["statut"]
            v.valide_par, v.valide_le = (request.user, timezone.now()) if v.statut == "valide" else (None, None)
        if "themes" in d or "circonstances" in d:
            self.exiger("update")
            if "themes" in d:
                v.themes = [c for c in (_liste(d.get("themes")) or []) if c in calendrier.THEMES]
            if "circonstances" in d:
                v.circonstances = [c for c in (_liste(d.get("circonstances")) or []) if c in calendrier.CIRCONSTANCES]
        v.save()
        tracer(request, "modification_referentiel_parole", v, statut=v.statut)
        return Response(presenter_referentiel(v))

    def delete(self, request, pk):
        self.exiger("delete")
        v = get_object_or_404(VersetReferentiel, pk=pk)
        tracer(request, "suppression_referentiel_parole", v, cle=v.cle)
        v.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReferentielActionsView(Base):
    """importer : catalogue de référence (en « proposé ») ; valider : lot d'identifiants (validation pastorale) ;
    suggerer : suggestions IA (références vérifiées dans l'édition, enregistrées « proposées »)."""

    def post(self, request, action):
        if action == "importer":
            self.exiger("create")
            crees, existants, introuvables = services.importer_catalogue(request.user)
            tracer(request, "import_catalogue_parole", None, crees=crees)
            return Response({"crees": crees, "existants": existants, "introuvables": introuvables})
        if action == "valider":
            self.exiger("manage")
            ids = [int(i) for i in request.data.get("ids") or [] if str(i).isdigit()][:500]
            n = VersetReferentiel.objects.filter(pk__in=ids, statut=VersetReferentiel.Statut.PROPOSE).update(
                statut=VersetReferentiel.Statut.VALIDE, valide_par=request.user, valide_le=timezone.now())
            tracer(request, "validation_referentiel_parole", None, nombre=n)
            return Response({"valides": n})
        if action == "suggerer":
            self.exiger("create")
            from ia.client import IAIndisponible
            sujet = str(request.data.get("sujet") or "").strip()[:300]
            tags = _liste(request.data.get("tags")) or []
            if not sujet:
                raise ValidationError({"sujet": ["Indiquez le thème ou la circonstance."]})
            try:
                retenues = services.suggerer(request.user, sujet, tags)
            except IAIndisponible as e:
                return Response({"detail": str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
            return Response({"suggestions": retenues})
        raise ValidationError({"action": ["Action inconnue."]})

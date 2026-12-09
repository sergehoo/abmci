"""Vision spirituelle : présentation, visuels, lancement officiel (fil + notification), notification quotidienne de
la Parole du jour, catalogue du référentiel et suggestions IA soumises à validation."""
import io
import logging
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError

from connais_eglise.balisage import en_blocs, texte_brut

from . import calendrier
from .models import EnvoiParole, ParoleDuJour, PreferenceParole, ThemeSpirituel, VersetReferentiel
from .references import analyser, cle as cle_de, passage, passages

logger = logging.getLogger(__name__)

VISUEL_MAX_OCTETS = 15 * 1024 * 1024
VISUEL_MAX_COTE = 4096  # visuel officiel conservé en haute définition
VISUEL_WEB_COTE = 1600  # variante optimisée pour le fil, l'accueil et le partage
AUDIO_MAX_OCTETS = 40 * 1024 * 1024
AUDIO_EXTENSIONS = (".mp3", ".m4a", ".aac", ".ogg", ".wav")
CACHE_ACCUEIL = "vision:accueil:{jour}:{eglise}"
MOIS = ["", "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]


class VisuelInvalide(ValueError):
    pass


# ------------------------------------------------------------------------------------------------ médias
def preparer_visuel(fichier):
    """(original HD réencodé sans métadonnées, variante web JPEG) ; JPEG, PNG ou WebP, 15 Mo au plus."""
    if fichier.size > VISUEL_MAX_OCTETS:
        raise VisuelInvalide("Visuel limité à 15 Mo.")
    try:
        img = Image.open(fichier)
        img.verify()
        fichier.seek(0)
        img = Image.open(fichier)
        format_ = img.format
        img = ImageOps.exif_transpose(img)
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise VisuelInvalide("Fichier image illisible.")
    if format_ not in ("JPEG", "PNG", "WEBP"):
        raise VisuelInvalide("Formats acceptés : JPEG, PNG, WebP.")
    img.thumbnail((VISUEL_MAX_COTE, VISUEL_MAX_COTE))
    hd = io.BytesIO()
    if format_ == "JPEG":
        img.convert("RGB").save(hd, format="JPEG", quality=95, optimize=True)
    else:
        img.save(hd, format=format_, **({"lossless": True} if format_ == "WEBP" else {"optimize": True}))
    web = img.convert("RGB")
    web.thumbnail((VISUEL_WEB_COTE, VISUEL_WEB_COTE))
    leger = io.BytesIO()
    web.save(leger, format="JPEG", quality=84, optimize=True, progressive=True)
    ext = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}[format_]
    return ContentFile(hd.getvalue(), name=f"visuel.{ext}"), ContentFile(leger.getvalue(), name="visuel-web.jpg")


def verifier_audio(fichier):
    nom = (fichier.name or "").lower()
    if not nom.endswith(AUDIO_EXTENSIONS):
        raise VisuelInvalide("Audio : MP3, M4A, AAC, OGG ou WAV.")
    if fichier.size > AUDIO_MAX_OCTETS:
        raise VisuelInvalide("Audio limité à 40 Mo.")
    return fichier


def _url(request, champ):
    if not champ:
        return None
    return request.build_absolute_uri(champ.url) if request is not None else champ.url


# ------------------------------------------------------------------------------------------------ présentation
def periode(theme):
    if theme.niveau == ThemeSpirituel.Niveau.MENSUEL and theme.mois:
        return f"{MOIS[theme.mois].capitalize()} {theme.annee}"
    return f"Année {theme.annee}"


def visibles(jour=None):
    """Thèmes visibles des membres : validés et commencés (les périodes futures restent dans la console)."""
    jour = jour or timezone.localdate()
    return ThemeSpirituel.objects.filter(statut=ThemeSpirituel.Statut.VALIDE, debut__lte=jour)


def presenter_court(theme, request=None):
    jour = timezone.localdate()
    return {"id": theme.pk, "niveau": theme.niveau, "annee": theme.annee, "mois": theme.mois,
            "periode": periode(theme), "titre": theme.titre, "sous_titre": theme.sous_titre,
            "debut": theme.debut, "fin": theme.fin, "references": theme.references, "fond": theme.fond,
            "visuel": _url(request, theme.visuel_web or theme.visuel), "en_cours": theme.debut <= jour <= theme.fin,
            "a_credo": bool(theme.credo.strip()), "a_exhortation": bool(theme.exhortation.strip()),
            "partage": {"type": "vision", "id": str(theme.pk)}}


def presenter(theme, request=None):
    d = presenter_court(theme, request)
    d.update({
        "visuel_hd": _url(request, theme.visuel or theme.visuel_web),
        "passages": passages(theme.version, theme.references),
        "exhortation": en_blocs(theme.exhortation) if theme.exhortation.strip() else [],
        "exhortation_texte": texte_brut(theme.exhortation) if theme.exhortation.strip() else "",
        "credo": [l.strip() for l in theme.credo.splitlines() if l.strip()],
        "auteur": theme.auteur, "audio": _url(request, theme.audio), "credo_audio": _url(request, theme.credo_audio),
        "video_url": theme.video_url, "version": theme.version,
        "parent": presenter_court(theme.parent, request) if theme.parent_id and theme.parent.publie else None,
    })
    if theme.niveau == ThemeSpirituel.Niveau.ANNUEL:
        d["mois_themes"] = [presenter_court(t, request) for t in
                            visibles().filter(niveau=ThemeSpirituel.Niveau.MENSUEL, annee=theme.annee).order_by("debut")]
    return d


def presenter_console(theme, request=None):
    d = presenter(theme, request)
    d["mois_themes"] = [presenter_court(t, request) for t in theme.themes_mois.exclude(statut="retire").order_by("debut")] \
        if theme.niveau == ThemeSpirituel.Niveau.ANNUEL else []
    d.update({"statut": theme.statut, "statut_libelle": theme.get_statut_display(),
              "exhortation_source": theme.exhortation, "credo_source": theme.credo, "themes": theme.themes,
              "parent_id": theme.parent_id, "publier_fil": theme.publier_fil, "notifier": theme.notifier,
              "motif": theme.motif, "lance_le": theme.lance_le, "publication": theme.publication_id,
              "valide_le": theme.valide_le, "soumis_le": theme.soumis_le,
              "valide_par": _nom(theme.valide_par), "soumis_par": _nom(theme.soumis_par),
              "cree_par": _nom(theme.cree_par), "updated_at": theme.updated_at})
    return d


def _nom(u):
    return (u.get_full_name() or u.username).strip() if u else None


def accueil(request, eglise=None):
    """Bloc d'accueil (hero annuel, thème du mois, Parole du jour), mis en cache quelques minutes."""
    from .moteur import parole, presenter as presenter_parole, themes_actifs
    jour = timezone.localdate()
    cle = CACHE_ACCUEIL.format(jour=jour, eglise=getattr(eglise, "pk", 0))
    donnees = cache.get(cle)
    if donnees is None:
        annuel, mensuel = themes_actifs(jour)
        p = parole(jour, eglise)
        donnees = {"date": jour, "annuel": presenter_court(annuel, request) if annuel else None,
                   "mensuel": presenter_court(mensuel, request) if mensuel else None,
                   "parole": presenter_parole(p, request) if p else None,
                   "fete": calendrier.libelle(calendrier.fete(jour)) if calendrier.fete(jour) else None}
        cache.set(cle, donnees, 300)
    return donnees


def vider_cache():
    jour = timezone.localdate()
    try:
        cache.delete_pattern("vision:accueil:*")  # django-redis
    except AttributeError:
        from fidele.models import Eglise
        cache.delete_many([CACHE_ACCUEIL.format(jour=jour, eglise=e) for e in [0, *Eglise.objects.values_list("pk", flat=True)]])


# ------------------------------------------------------------------------------------------------ lancement officiel
def a_lancer(maintenant=None):
    jour = timezone.localdate(maintenant) if maintenant else timezone.localdate()
    return ThemeSpirituel.objects.filter(statut=ThemeSpirituel.Statut.VALIDE, lance_le__isnull=True,
                                         debut__lte=jour, fin__gte=jour)


def lancer_planifies(maintenant=None):
    """Tâche horaire : lance les thèmes validés dont la période a commencé, jamais avant l'heure de lancement
    (VISION_HEURE_LANCEMENT, 6 h par défaut) : aucune notification collective la nuit du 1er du mois. Quand le thème
    de l'année et celui du mois démarrent le même jour (1er janvier), une seule notification : celle de l'année
    (le thème du mois est publié dans le fil et visible à l'accueil). Retourne le nombre de thèmes lancés."""
    maintenant = timezone.localtime(maintenant) if maintenant else timezone.localtime()
    if maintenant.hour < getattr(settings, "VISION_HEURE_LANCEMENT", 6):
        return 0
    annoncees, n = set(), 0
    for t in a_lancer(maintenant).order_by("niveau", "debut"):  # « annuel » avant « mensuel »
        seul = not (t.niveau == ThemeSpirituel.Niveau.MENSUEL and t.annee in annoncees)
        if lancer(t.pk, notifier=seul):
            n += 1
            if t.niveau == ThemeSpirituel.Niveau.ANNUEL and t.notifier:
                annoncees.add(t.annee)
    return n


def lancer(theme_id, notifier=True):
    """Lancement officiel d'un thème validé (une seule fois) : publication dans le fil puis notification
    (`notifier=False` : déjà annoncé avec le thème de l'année). Retourne True si ce passage a effectué le lancement."""
    with transaction.atomic():
        theme = ThemeSpirituel.objects.select_for_update().filter(pk=theme_id, lance_le__isnull=True,
                                                                 statut=ThemeSpirituel.Statut.VALIDE).first()
        if not theme:
            return False
        theme.lance_le = timezone.now()
        if theme.publier_fil:
            theme.publication = _publier(theme)
        theme.save(update_fields=["lance_le", "publication"])
        if theme.notifier and notifier:
            transaction.on_commit(lambda: _notifier_lancement(theme.pk))
    vider_cache()
    return True


def _auteur_officiel(theme):
    from django.contrib.auth import get_user_model
    nom = getattr(settings, "VISION_COMPTE_OFFICIEL", "")
    if nom:
        u = get_user_model().objects.filter(username=nom, is_active=True).first()
        if u:
            return u
    return theme.valide_par or theme.cree_par


def _publier(theme):
    from communaute.models import Publication
    auteur = _auteur_officiel(theme)
    if auteur is None:
        return None
    libelle = "Thème de l'année" if theme.niveau == ThemeSpirituel.Niveau.ANNUEL else "Thème du mois"
    texte = f"{libelle} {periode(theme).lower() if theme.mois else theme.annee} : « {theme.titre} »"
    if theme.references:
        texte += "\n" + " · ".join(theme.references)
    return Publication.objects.create(auteur=auteur, texte=texte, visibilite=Publication.Visibilite.TOUS,
                                      contenu={"type": "vision", "id": str(theme.pk)})


def _notifier_lancement(theme_id):
    """Notification collective sur le thème « verse » (préférence « Verset du jour » des membres)."""
    try:
        from abmci.notifications.fcm import is_configured, send_to_topic
        theme = ThemeSpirituel.objects.get(pk=theme_id)
        if not is_configured():
            return
        titre = ("Thème de l'année " if theme.niveau == ThemeSpirituel.Niveau.ANNUEL else "Thème du mois · ") + \
            (str(theme.annee) if theme.niveau == ThemeSpirituel.Niveau.ANNUEL else periode(theme))
        corps = theme.titre + (f" — {theme.references[0]}" if theme.references else "")
        send_to_topic("verse", title=titre, body=corps,
                      data={"type": "vision", "id": str(theme.pk), "lien": f"alliance://vision/{theme.pk}"})
    except Exception:
        logger.exception("Notification de lancement du thème %s non envoyée", theme_id)


# ------------------------------------------------------------------------------------------------ notification quotidienne
def preference(user):
    return PreferenceParole.objects.filter(user=user).first()


def notifier_paroles(maintenant=None, dry_run=False):
    """Envoie la Parole du jour aux personnes dont l'heure choisie est passée (rattrapage limité à 3 h) et qui ne
    l'ont pas encore reçue ce jour-là. Retourne le nombre de notifications envoyées."""
    from .moteur import parole
    maintenant = timezone.localtime(maintenant) if maintenant else timezone.localtime()
    jour, heure = maintenant.date(), maintenant.time()
    plancher = (maintenant - timedelta(hours=3)).time() if maintenant.hour >= 3 else None
    prefs = PreferenceParole.objects.filter(actif=True, heure__lte=heure)
    if plancher:
        prefs = prefs.filter(heure__gte=plancher)
    deja = set(EnvoiParole.objects.filter(date=jour).values_list("user_id", flat=True))
    cibles = [(u, e) for u, e in prefs.values_list("user_id", "user__fidele__eglise_id") if u not in deja]
    if not cibles:
        return 0
    paroles = {}
    envoyes = 0
    for user_id, eglise_id in cibles:
        _, cree = EnvoiParole.objects.get_or_create(user_id=user_id, date=jour)
        if not cree:
            continue
        if eglise_id not in paroles:
            from fidele.models import Eglise
            paroles[eglise_id] = parole(jour, Eglise.objects.filter(pk=eglise_id).first() if eglise_id else None)
        p = paroles[eglise_id]
        if p and _envoyer_parole(user_id, p, dry_run):
            envoyes += 1
        else:  # non partie (FCM indisponible, erreur) : retentée au passage suivant, dans la fenêtre de rattrapage
            EnvoiParole.objects.filter(user_id=user_id, date=jour).delete()
    return envoyes


def donnees_notification(p):
    from abmci.notifications.fcm import verse_data_payload
    data = verse_data_payload(p.reference, p.texte, date_str=str(p.date), version=p.version, lang="fr")
    data.update({"type": "verse", "categorie": "parole_du_jour", "contexte": p.contexte, "fond": p.fond,
                 "livre": p.livre, "chapitre": str(p.chapitre), "verset": str(p.verset),
                 "verset_fin": str(p.verset_fin or ""), "lien": f"alliance://parole/{p.date}"})
    return data


def _envoyer_parole(user_id, p, dry_run=False):
    try:
        from abmci.notifications.fcm import is_configured, send_to_topic, verse_body
        if not is_configured():
            return False
        titre = "Parole du jour" + (f" · {p.contexte}" if p.source in ("celebration", "evenement") else "")
        send_to_topic(f"user_{user_id}", title=titre, body=verse_body(p.reference, p.texte),
                      data=donnees_notification(p), dry_run=dry_run)
        return True
    except Exception:
        logger.exception("Parole du jour non envoyée (personne %s)", user_id)
        return False


# ------------------------------------------------------------------------------------------------ référentiel
def importer_catalogue(user=None, version="LSG"):
    """Importe le catalogue de référence en « proposé » (idempotent ; les passages absents de l'édition sont
    écartés et signalés). Retourne (créés, déjà présents, introuvables)."""
    from bible.services import texte_passage

    from .catalogue import CATALOGUE
    crees, existants, introuvables = 0, 0, []
    for saisie, themes, circonstances in CATALOGUE:
        r = analyser(saisie)
        if not r or not texte_passage(version, r["livre"], r["chapitre"], r["verset"], r.get("verset_fin")):
            introuvables.append(saisie)
            continue
        v, cree = VersetReferentiel.objects.get_or_create(cle=cle_de(r), defaults={
            **r, "themes": themes, "circonstances": circonstances, "source": VersetReferentiel.Source.CATALOGUE,
            "statut": VersetReferentiel.Statut.PROPOSE, "propose_par": user})
        if cree:
            crees += 1
        else:
            existants += 1
    return crees, existants, introuvables


SCHEMA_SUGGESTIONS = {
    "type": "object",
    "properties": {"suggestions": {"type": "array", "items": {
        "type": "object",
        "properties": {"reference": {"type": "string"}, "justification": {"type": "string"}},
        "required": ["reference", "justification"], "additionalProperties": False}}},
    "required": ["suggestions"], "additionalProperties": False,
}


def suggerer(user, sujet, tags, version="LSG", nombre=8):
    """Suggestions IA de passages pour un thème ou une circonstance : seules les références sont retenues, vérifiées
    dans l'édition, et enregistrées « proposées » (validation pastorale requise). Le modèle ne fournit aucun texte."""
    import json

    from ia.client import appeler, texte
    reponse = appeler(
        "copilote", user,
        system=("Tu assistes l'équipe pastorale d'une église évangélique francophone (Côte d'Ivoire). Propose des "
                "références bibliques (livre chapitre:verset ou plage courte, noms de livres en français, numérotation "
                "Louis Segond) adaptées au sujet. Ne cite jamais le texte biblique : références et brève justification "
                "seulement. Évite les psaumes dont la numérotation varie selon les éditions."),
        messages=[{"role": "user", "content": f"Sujet : {sujet}\nPropose {nombre} passages différents."}],
        format_json=SCHEMA_SUGGESTIONS, effort_defaut="low", max_tokens=2000)
    try:
        donnees = json.loads(texte(reponse) or "{}")
    except ValueError:
        donnees = {}
    retenues = []
    for s in (donnees.get("suggestions") or [])[:nombre * 2]:
        r = analyser(s.get("reference"))
        p = passage(version, r) if r else None
        if not p:
            continue
        v, cree = VersetReferentiel.objects.get_or_create(cle=cle_de(r), defaults={
            **r, "themes": [t for t in tags if t in calendrier.THEMES],
            "circonstances": [t for t in tags if t in calendrier.CIRCONSTANCES],
            "source": VersetReferentiel.Source.IA, "statut": VersetReferentiel.Statut.PROPOSE,
            "justification": str(s.get("justification") or "")[:300], "propose_par": user})
        retenues.append({"id": v.pk, "reference": p["reference"], "texte": p["texte"], "nouveau": cree,
                         "statut": v.statut, "justification": v.justification})
    return retenues


def historique(eglise=None, jours=30):
    """Paroles déjà données (la plus récente d'abord) : celles de l'assemblée remplacent la nationale du jour."""
    depuis = timezone.localdate() - timedelta(days=jours)
    nationales = {p.date: p for p in ParoleDuJour.objects.filter(eglise__isnull=True, date__gte=depuis,
                                                                  date__lte=timezone.localdate())}
    if eglise is not None:
        for p in ParoleDuJour.objects.filter(eglise=eglise, date__gte=depuis, date__lte=timezone.localdate()):
            nationales[p.date] = p
    return [nationales[d] for d in sorted(nationales, reverse=True)]

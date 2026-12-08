"""Moteur de la Parole du jour, circonstanciel et sans IA.

Priorité : verset officiel programmé (validé) > célébration chrétienne (fêtes fixes et mobiles) > temps fort ABMCI
(local avant national) > thème spirituel (mois, année) et temps liturgique > sélection quotidienne dans le
référentiel validé > sélection automatique de secours dans l'édition.

Choix déterministe (même jour, même portée → même passage), sans répétition dans une fenêtre glissante :
un passage déjà donné récemment n'est repris que lorsque tout le vivier a été épuisé (le plus ancien d'abord).
Le texte vient toujours de l'édition enregistrée ; une référence absente de l'édition est ignorée."""
import hashlib
import logging
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from bible.services import libelle, texte_passage, verset_programme

from . import calendrier
from .models import ParoleDuJour, TempsFort, ThemeSpirituel, VersetReferentiel
from .references import analyser, cle as cle_de

logger = logging.getLogger(__name__)

VERSION = "LSG"
FENETRE_JOURS = 90
ORDRE_TEMPS_FORTS = {"jeune": 0, "convention": 1, "priere": 2, "national": 3, "culte": 4, "local": 5}
FOND_TEMPS_FORT = {"jeune": "sable", "priere": "nuit", "convention": "ocean", "culte": "olivier",
                   "national": "ocean", "local": "olivier"}
LIVRES_SECOURS = ("PSA", "PRO", "ISA", "MAT", "JHN", "ROM", "PHP", "EPH", "1PE", "1JN")


def _graine(*parts):
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:12], 16)


def _fond_quotidien(jour):
    return calendrier.FONDS[jour.toordinal() % len(calendrier.FONDS)]


# ------------------------------------------------------------------------------------------------ données du jour
def themes_actifs(jour):
    """(thème annuel, thème mensuel) validés couvrant le jour."""
    qs = ThemeSpirituel.objects.filter(statut=ThemeSpirituel.Statut.VALIDE, debut__lte=jour, fin__gte=jour)
    annuel = qs.filter(niveau=ThemeSpirituel.Niveau.ANNUEL).order_by("-debut", "-id").first()
    mensuel = qs.filter(niveau=ThemeSpirituel.Niveau.MENSUEL).order_by("-debut", "-id").first()
    return annuel, mensuel


def temps_forts(jour, eglise=None):
    """Temps forts actifs : ceux de l'assemblée d'abord, puis nationaux ; jeûne > convention > prière > …"""
    qs = TempsFort.objects.filter(actif=True, debut__lte=jour, fin__gte=jour)
    qs = qs.filter(Q(eglise__isnull=True) | Q(eglise=eglise)) if eglise else qs.filter(eglise__isnull=True)
    return sorted(qs, key=lambda t: (t.eglise_id is None, ORDRE_TEMPS_FORTS.get(t.type, 9), t.debut, t.pk))


def _recents(jour, eglise):
    """{clé: dernière date} des paroles données dans la fenêtre (nationales et, le cas échéant, de l'assemblée)."""
    qs = ParoleDuJour.objects.filter(date__gte=jour - timedelta(days=FENETRE_JOURS), date__lt=jour)
    qs = qs.filter(Q(eglise__isnull=True) | Q(eglise=eglise)) if eglise else qs.filter(eglise__isnull=True)
    recents = {}
    for c, d in qs.values_list("cle", "date"):
        recents[c] = max(d, recents.get(c, d))
    return recents


def _candidats_referentiel(tags):
    tags = [t for t in tags if t]
    if not tags:
        return []
    filtre = Q()
    for t in tags:
        filtre |= Q(themes__contains=[t]) | Q(circonstances__contains=[t])
    return [{"cle": v.cle, "livre": v.livre, "chapitre": v.chapitre, "verset": v.verset, "verset_fin": v.verset_fin,
             "tags": set(v.themes or []) | set(v.circonstances or [])}
            for v in VersetReferentiel.objects.filter(filtre, statut=VersetReferentiel.Statut.VALIDE)]


def _candidats_references(saisies, origine):
    sortie = []
    for s in saisies or []:
        r = analyser(s)
        if r:
            sortie.append({**r, "cle": cle_de(r), "tags": {origine}})
    return sortie


def _choisir(candidats, recents, graine, version, frais_seulement=False):
    """Passage frais (hors fenêtre) choisi par la graine ; sinon le moins récemment donné (sauf `frais_seulement` :
    le niveau suivant prend alors le relais plutôt que de répéter un petit vivier). Texte requis."""
    uniques = {}
    for c in candidats:
        uniques.setdefault(c["cle"], c)
    tries = sorted(uniques.values(), key=lambda c: c["cle"])
    frais = [c for c in tries if c["cle"] not in recents]
    if frais:
        ordre = frais[graine % len(frais):] + frais[:graine % len(frais)]
    elif frais_seulement:
        return None
    else:
        ordre = sorted(tries, key=lambda c: (recents[c["cle"]], c["cle"]))
    for c in ordre:
        texte = texte_passage(version, c["livre"], c["chapitre"], c["verset"], c.get("verset_fin"))
        if texte:
            return {**c, "texte": texte}
    return None


# ------------------------------------------------------------------------------------------------ décision
def decider(jour, eglise=None, version=VERSION, simules=None):
    """Décision (non enregistrée) : dict prêt pour ParoleDuJour, ou None si aucune édition n'est disponible.
    Un jour de fête reste présenté comme tel même si le passage vient d'un niveau inférieur (référentiel sans
    verset propre à la fête). `simules` : {clé: date} des jours prévisionnels précédents (aperçu de la console)."""
    d = _decider(jour, eglise, version, simules or {})
    fete = calendrier.fete(jour)
    if d and fete and d["source"] in (ParoleDuJour.Source.EVENEMENT, ParoleDuJour.Source.THEME):
        d.update(circonstance=fete, contexte=calendrier.libelle(fete), fond=calendrier.fond(fete))
    elif d and fete and d["source"] in (ParoleDuJour.Source.QUOTIDIEN, ParoleDuJour.Source.SECOURS):
        d.update(fond=calendrier.fond(fete))  # passage sans lien avec la fête : fond de fête, sans l'annoncer
    return d


def _decider(jour, eglise, version, simules):
    eid = eglise.pk if eglise else "national"
    annuel, mensuel = themes_actifs(jour)
    fete, saison = calendrier.fete(jour), calendrier.saison(jour)
    theme_du_jour = mensuel or annuel

    # 1. Verset officiel programmé (national)
    p = verset_programme(jour)
    if p:
        return {"source": ParoleDuJour.Source.PROGRAMME, "cle": cle_de(p), "livre": p["livre"],
                "chapitre": p["chapitre"], "verset": p["verset"], "verset_fin": p.get("verset_fin"),
                "version": p["version"], "texte": p["texte"], "circonstance": fete or saison or "",
                "contexte": calendrier.libelle(fete) if fete else "Parole officielle du jour",
                "fond": calendrier.fond(fete or saison, theme_du_jour.fond if theme_du_jour else _fond_quotidien(jour)),
                "meditation": p.get("meditation") or "", "theme": theme_du_jour, "temps_fort": None}

    recents = {**_recents(jour, eglise), **{c: d for c, d in simules.items() if d < jour}}

    # 2. Célébration chrétienne (nationale)
    if fete:
        c = (_choisir(_candidats_referentiel([fete]), recents, _graine(jour, "fete", fete), version)
             or _choisir(_candidats_referentiel(calendrier.THEMES_LIES.get(fete, [])), recents,
                         _graine(jour, "fete-theme", fete), version))
        if c:
            return _decision(c, ParoleDuJour.Source.CELEBRATION, version, fete, calendrier.libelle(fete),
                             calendrier.fond(fete), theme_du_jour)

    # 3. Temps forts ABMCI (assemblée d'abord)
    for t in temps_forts(jour, eglise):
        refs = _candidats_references(t.references, t.type)
        if refs:  # passages du temps fort, en rotation sur sa durée
            ordre = refs[(jour - t.debut).days % len(refs):] + refs[:(jour - t.debut).days % len(refs)]
            c = _choisir(ordre[:1], {}, 0, version) or _choisir(refs, recents, _graine(jour, "tf", t.pk), version)
        else:
            tags = list(t.themes or []) + ([t.type] if t.type in ("jeune", "priere", "convention") else [])
            c = _choisir(_candidats_referentiel(tags), recents, _graine(jour, eid, "tf", t.pk), version)
        if c:
            return _decision(c, ParoleDuJour.Source.EVENEMENT, version, t.type, t.titre,
                             FOND_TEMPS_FORT.get(t.type, "olivier"), theme_du_jour, temps_fort=t)

    # 4. Thème spirituel : jour de lancement → passage du thème ; sinon vivier du mois, de l'année et du temps
    for theme in (mensuel, annuel):
        if theme and theme.debut == jour:
            c = _choisir(_candidats_references(theme.references, "theme"), {}, 0, theme.version or version)
            if c:
                return _decision(c, ParoleDuJour.Source.THEME, theme.version or version, "",
                                 _contexte_theme(theme), theme.fond, theme)
    vivier = []
    for theme in (mensuel, annuel):
        if theme:
            vivier += _candidats_references(theme.references, f"theme:{theme.pk}")
            vivier += [{**c, "tags": c["tags"] | {f"theme:{theme.pk}"}} for c in _candidats_referentiel(theme.themes)]
    if saison:
        vivier += [{**c, "tags": c["tags"] | {saison}}
                   for c in _candidats_referentiel([saison] + calendrier.THEMES_LIES.get(saison, []))]
    c = _choisir(vivier, recents, _graine(jour, eid, "theme"), version, frais_seulement=True)
    if c:
        source_theme = next((t for t in (mensuel, annuel) if t and f"theme:{t.pk}" in c["tags"]), None)
        if source_theme:
            return _decision(c, ParoleDuJour.Source.THEME, version, saison or "", _contexte_theme(source_theme),
                             source_theme.fond, source_theme)
        return _decision(c, ParoleDuJour.Source.THEME, version, saison, calendrier.libelle(saison),
                         calendrier.fond(saison), theme_du_jour)

    # 5. Sélection quotidienne dans le référentiel validé
    tous = [{"cle": v.cle, "livre": v.livre, "chapitre": v.chapitre, "verset": v.verset, "verset_fin": v.verset_fin,
             "tags": set()} for v in VersetReferentiel.objects.filter(statut=VersetReferentiel.Statut.VALIDE)]
    c = _choisir(tous, recents, _graine(jour, eid, "quotidien"), version)
    if c:
        return _decision(c, ParoleDuJour.Source.QUOTIDIEN, version, "", "Parole du jour", _fond_quotidien(jour),
                         theme_du_jour)

    # 6. Secours : verset de l'édition (livres de méditation), sans répétition
    return _secours(jour, eid, recents, version, theme_du_jour)


def _contexte_theme(theme):
    return f"{'Thème du mois' if theme.niveau == ThemeSpirituel.Niveau.MENSUEL else 'Thème de l’année'} · {theme.titre}"


def _decision(c, source, version, circonstance, contexte, fond, theme, temps_fort=None):
    return {"source": source, "cle": c["cle"], "livre": c["livre"], "chapitre": c["chapitre"], "verset": c["verset"],
            "verset_fin": c.get("verset_fin"), "version": version, "texte": c["texte"],
            "circonstance": circonstance or "", "contexte": contexte[:200], "fond": fond or "aube", "meditation": "",
            "theme": theme, "temps_fort": temps_fort}


def _secours(jour, eid, recents, version, theme):
    """Verset des livres de méditation ; éditions anciennes sans code de livre : tout verset de longueur lisible."""
    from bible.livres import code_de
    from django.db.models.functions import Length
    from fidele.models import BibleVerse
    lisibles = BibleVerse.objects.filter(version__code=version).annotate(n=Length("text")).filter(n__gte=40, n__lte=240)
    qs = lisibles.filter(book_code__in=LIVRES_SECOURS).order_by("id")
    if not qs.exists():
        qs = lisibles.order_by("id")
    total = qs.count()
    if not total:
        return None
    graine = _graine(jour, eid, "secours")
    c = None
    for essai in range(12):
        v = qs[(graine + essai * 7919) % total]
        livre = v.book_code or code_de(v.book)
        if not livre:
            continue
        c = {"cle": f"{livre}.{v.chapter}.{v.verse}", "livre": livre, "chapitre": v.chapter,
             "verset": v.verse, "verset_fin": None, "texte": v.text}
        if c["cle"] not in recents:
            break
    if c is None:
        return None
    return _decision(c, ParoleDuJour.Source.SECOURS, version, "", "Parole du jour", _fond_quotidien(jour), theme)


# ------------------------------------------------------------------------------------------------ enregistrement
def _enregistrer(jour, eglise, d):
    langue = "fr"
    try:
        with transaction.atomic():
            return ParoleDuJour.objects.create(
                date=jour, eglise=eglise, cle=d["cle"], livre=d["livre"], chapitre=d["chapitre"], verset=d["verset"],
                verset_fin=d.get("verset_fin"), version=d["version"],
                reference=libelle(d["livre"], d["chapitre"], d["verset"], d.get("verset_fin"), langue),
                texte=d["texte"], source=d["source"], circonstance=d["circonstance"], contexte=d["contexte"],
                fond=d["fond"], meditation=d.get("meditation") or "", theme=d.get("theme"),
                temps_fort=d.get("temps_fort"))
    except IntegrityError:  # calcul concurrent : la première décision enregistrée fait foi
        return ParoleDuJour.objects.filter(date=jour, eglise=eglise).first()


def _propre_a(jour, eglise):
    """Une assemblée a sa propre parole seulement si un temps fort local l'emporte ce jour-là."""
    if verset_programme(jour) or calendrier.fete(jour):
        return False
    return any(t.eglise_id == eglise.pk for t in temps_forts(jour, eglise)[:1])


def parole(jour=None, eglise=None, version=VERSION):
    """Parole du jour (enregistrée à la première demande) : celle de l'assemblée si un temps fort local s'applique,
    sinon la parole nationale. None si aucune édition n'est disponible."""
    jour = jour or timezone.localdate()
    if eglise is not None:
        existante = ParoleDuJour.objects.filter(date=jour, eglise=eglise).first()
        if existante:
            return existante
        if _propre_a(jour, eglise):
            d = decider(jour, eglise, version)
            return _enregistrer(jour, eglise, d) if d else None
    existante = ParoleDuJour.objects.filter(date=jour, eglise__isnull=True).first()
    if existante:
        return existante
    d = decider(jour, None, version)
    return _enregistrer(jour, None, d) if d else None


def apercu(jour, eglise=None, version=VERSION, simules=None):
    """Décision prévisionnelle (console) sans rien enregistrer ; la parole déjà donnée si elle existe.
    `simules` (dict mis à jour) : passages prévus les jours précédents, pour un aperçu fidèle à l'anti-répétition."""
    p = ParoleDuJour.objects.filter(date=jour, eglise=eglise).first() if eglise else \
        ParoleDuJour.objects.filter(date=jour, eglise__isnull=True).first()
    if p:
        return {"enregistree": True, **presenter(p)}
    d = decider(jour, eglise, version, simules)
    if not d:
        return None
    if simules is not None:
        simules[d["cle"]] = jour
    return {"enregistree": False, "date": jour, "source": d["source"],
            "source_libelle": ParoleDuJour.Source(d["source"]).label, "contexte": d["contexte"], "fond": d["fond"],
            "reference": libelle(d["livre"], d["chapitre"], d["verset"], d.get("verset_fin")), "texte": d["texte"],
            "circonstance": d["circonstance"], "temps_fort": d["temps_fort"].titre if d.get("temps_fort") else None}


def presenter(p, request=None):
    from .references import identifiant_partage
    r = {"livre": p.livre, "chapitre": p.chapitre, "verset": p.verset, "verset_fin": p.verset_fin}
    audio = None
    if p.source == ParoleDuJour.Source.PROGRAMME:
        prog = verset_programme(p.date)
        audio = prog.get("audio") if prog else None
        if audio and request is not None:
            audio = request.build_absolute_uri(audio)
    return {"date": p.date, "reference": p.reference, "texte": p.texte, "version": p.version, "livre": p.livre,
            "chapitre": p.chapitre, "verset": p.verset, "verset_fin": p.verset_fin, "source": p.source,
            "source_libelle": ParoleDuJour.Source(p.source).label, "circonstance": p.circonstance,
            "contexte": p.contexte, "fond": p.fond, "meditation": p.meditation, "audio": audio,
            "theme": {"id": p.theme_id, "titre": p.theme.titre} if p.theme_id else None,
            "partage": {"type": "verset", "id": identifiant_partage(p.version, r)}}


def synchroniser_eglises(jour=None):
    """Remplit le verset du jour historique (VerseOfDay) de chaque assemblée à partir de la Parole du jour :
    l'ancien point d'accès et l'envoi par assemblée restent cohérents avec le nouveau moteur."""
    from fidele.models import Eglise, VerseOfDay
    jour = jour or timezone.localdate()
    n = 0
    for e in Eglise.objects.all().only("id"):
        try:
            p = parole(jour, e)
            if not p:
                continue
            obj, cree = VerseOfDay.objects.get_or_create(date=jour, eglise=e, defaults={
                "version": p.version, "language": "fr", "context_key": f"VISION:{p.source}"[:64],
                "text": p.texte, "reference": p.reference})
            if not cree and obj.notified_at is None and obj.reference != p.reference:
                VerseOfDay.objects.filter(pk=obj.pk).update(text=p.texte, reference=p.reference, version=p.version,
                                                            context_key=f"VISION:{p.source}"[:64])
            n += 1
        except Exception:
            logger.exception("Parole du jour non synchronisée pour l'assemblée %s", e.pk)
    return n

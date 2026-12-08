"""Partage universel Alliance Connect : références structurées aux contenus sources.

Un partage ne copie jamais un contenu : il enregistre une référence `{"type", "id", options}` (publication, média,
événement, salon, témoignage, formation, plan de lecture, verset). La carte d'aperçu est recalculée pour chaque
lecteur avec SES droits : un destinataire qui ne peut pas voir le contenu source reçoit une carte « indisponible »
(aucun titre, aucun texte, aucun auteur).

Versets : le texte vient toujours de la base (jamais du client), uniquement pour une édition du domaine public ou
sous licence dont le contrat autorise le partage (`BibleVersion.partage_autorise`, nombre de versets limité, mention
obligatoire). Une édition « licence requise » n'a aucun texte : la carte ne donne que la référence.
"""
from __future__ import annotations

import re

from django.conf import settings
from django.db.models import Q

TYPES = ("publication", "media", "evenement", "salon", "temoignage", "formation", "plan", "verset", "vision")
ALIAS = {"predication": "media", "video": "media", "audio": "media", "cours": "formation", "plan_lecture": "plan",
         "event": "evenement", "theme": "vision"}
LIBELLES = {"publication": "Publication", "media": "Prédication", "evenement": "Événement", "salon": "Salon de prière",
            "temoignage": "Témoignage", "formation": "Formation", "plan": "Plan de lecture", "verset": "Verset",
            "vision": "Vision spirituelle"}
FONDS = ("aube", "nuit", "olivier", "pourpre", "sable", "ocean")  # cartes bibliques (dégradés de la charte)
MAX_VERSETS = 20  # domaine public : une carte reste lisible
INDISPONIBLE = "Ce contenu n'est plus disponible ou ne vous est pas accessible."


class ReferenceInvalide(Exception):
    pass


def _origine():
    return getattr(settings, "SITE_ORIGIN", "").rstrip("/")


def _absolu(request, url):
    if not url:
        return None
    if url.startswith(("http://", "https://")):
        return url
    return request.build_absolute_uri(url) if request is not None else f"{_origine()}{url}"


def _court(texte, n=280):
    t = " ".join((texte or "").split())
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def _eglise(user):
    f = getattr(user, "fidele", None) if user is not None and user.is_authenticated else None
    return f.eglise_id if f else None


# ------------------------------------------------------------------------------------------------ versets
_VERSET = re.compile(r"^([A-Za-z0-9]{2,16}):([1-3A-Z][A-Z0-9]{2}):(\d{1,3}):([\d,\-]{1,80})$")


def analyser_versets(brut):
    """« 16-18,20 » → [16, 17, 18, 20] (ordonnés, sans doublon)."""
    numeros = set()
    for morceau in brut.split(","):
        if not morceau:
            continue
        if "-" in morceau:
            a, _, b = morceau.partition("-")
            if not (a.isdigit() and b.isdigit()) or int(a) > int(b) or int(b) - int(a) > 200:
                raise ReferenceInvalide("Plage de versets invalide.")
            numeros.update(range(int(a), int(b) + 1))
        elif morceau.isdigit():
            numeros.add(int(morceau))
        else:
            raise ReferenceInvalide("Versets invalides.")
    if not numeros or min(numeros) < 1:
        raise ReferenceInvalide("Versets invalides.")
    return sorted(numeros)


def plages(numeros):
    """[16, 17, 18, 20] → « 16-18, 20 » (libellé de référence)."""
    morceaux, debut, prec = [], None, None
    for n in numeros:
        if debut is None:
            debut = prec = n
        elif n == prec + 1:
            prec = n
        else:
            morceaux.append(f"{debut}-{prec}" if prec != debut else f"{debut}")
            debut = prec = n
    if debut is not None:
        morceaux.append(f"{debut}-{prec}" if prec != debut else f"{debut}")
    return ", ".join(morceaux)


def ident_versets(version, livre, chapitre, numeros):
    return f"{version}:{livre}:{chapitre}:{plages(numeros).replace(' ', '')}"


def _version_partageable(v):
    from fidele.models import BibleVersion
    if v.licence == BibleVersion.Licence.DOMAINE_PUBLIC:
        return True, MAX_VERSETS
    if v.licence == BibleVersion.Licence.LICENCE_ACCORDEE and v.partage_autorise:
        return True, max(1, min(v.partage_max_versets, MAX_VERSETS))
    return False, 0


def _carte_verset(request, user, ident, ref):
    from bible.livres import PAR_CODE
    from fidele.models import BibleVerse, BibleVersion
    m = _VERSET.match((ident or "").upper())
    if not m:
        raise ReferenceInvalide("Référence biblique invalide.")
    code_version, livre, chapitre, brut = m.group(1).upper(), m.group(2).upper(), int(m.group(3)), m.group(4)
    infos = PAR_CODE.get(livre)
    if infos is None or not 1 <= chapitre <= infos["chapitres"]:
        raise ReferenceInvalide("Livre ou chapitre inconnu.")
    numeros = analyser_versets(brut)
    v = BibleVersion.objects.filter(code__iexact=code_version).first()
    if v is None:
        raise ReferenceInvalide("Édition biblique inconnue.")
    nom = infos["nom_fr"] if v.language.startswith("fr") else infos["nom_en"]
    titre = f"{nom} {chapitre}:{plages(numeros)}"
    autorise, maximum = _version_partageable(v)
    versets = []
    if autorise and v.publiee:
        lignes = {b.verse: b.text for b in BibleVerse.objects.filter(version=v, book_code=livre, chapter=chapitre,
                                                                      verse__in=numeros[:maximum])}
        versets = [{"numero": n, "texte": lignes[n].strip()} for n in numeros[:maximum] if n in lignes]
    if autorise and v.publiee and not versets:
        raise ReferenceInvalide("Versets introuvables dans cette édition.")
    tronque = autorise and len(numeros) > maximum
    fond = ref.get("fond") if ref.get("fond") in FONDS else "aube"
    lien = f"{_origine()}/portail/bible/{v.code}/{nom}/{chapitre}#v{numeros[0]}"
    return {
        "titre": titre, "sous_titre": v.name, "texte": " ".join(x["texte"] for x in versets),
        "versets": versets, "tronque": tronque, "texte_disponible": bool(versets),
        "mention": (v.mention_partage or "") if v.licence != BibleVersion.Licence.DOMAINE_PUBLIC else "",
        "licence": v.licence, "fond": fond, "lien": lien.replace(" ", "%20"),
        "app": {"ecran": "bible", "version": v.code, "livre": livre, "chapitre": chapitre, "verset": numeros[0]},
        "image": None,
    }


# ------------------------------------------------------------------------------------------------ autres contenus
def salons_visibles(user):
    from communaute.models import Adhesion
    from spiritualite.models import InscriptionSalon, SalonPriere as S
    regles = Q(visibilite=S.Visibilite.TOUS)
    eglise = _eglise(user)
    if eglise:
        regles |= Q(visibilite=S.Visibilite.ASSEMBLEE, eglise_id=eglise)
    regles |= Q(visibilite=S.Visibilite.GROUPE, groupe_id__in=Adhesion.objects.filter(
        user=user, statut=Adhesion.Statut.ACTIF).values("groupe_id"))
    regles |= Q(organisateur=user) | Q(moderateurs=user) | Q(inscriptions__user=user)
    exclus = InscriptionSalon.objects.filter(user=user, exclu=True).values("salon_id")
    return S.objects.filter(regles, annule=False).exclude(pk__in=exclus).distinct()


def _objet(type_, user, ident):
    """Objet source si `user` peut le voir, sinon None (aucune distinction « inexistant » / « interdit »)."""
    connecte = user is not None and user.is_authenticated
    if type_ == "publication":
        from .api import publications_publiques, publications_visibles
        if not str(ident).isdigit():
            return None
        qs = publications_visibles(user) if connecte else publications_publiques()
        return qs.select_related("auteur__fidele").filter(pk=int(ident)).first()
    if type_ == "media":
        from mediatheque.models import Media
        filtre = Q(pk=int(ident)) if str(ident).isdigit() else Q(slug=str(ident)[:80])
        return Media.objects.filter(filtre, publie=True).select_related("serie").first()
    if type_ == "evenement":
        from event.models import Evenement
        if not str(ident).isdigit():
            return None
        regles = Q(public=True) | Q(parent__public=True)
        if connecte:
            regles |= Q(eglise__isnull=True) | Q(eglise_id=_eglise(user))
        return Evenement.objects.filter(regles, pk=int(ident)).first()
    if type_ == "salon":
        if not connecte or not str(ident).isdigit():
            return None
        return salons_visibles(user).select_related("eglise", "organisateur").filter(pk=int(ident)).first()
    if type_ == "temoignage":
        from fidele.models import PrayerRequest
        if not connecte or not str(ident).isdigit():
            return None
        return (PrayerRequest.objects.filter(pk=int(ident), exaucee=True, prive=False, masque=False)
                .exclude(temoignage="").select_related("user").first())
    if type_ == "formation":
        from formation.models import Formation
        return Formation.objects.filter(slug=str(ident)[:80], actif=True).first()
    if type_ == "plan":
        from spiritualite.models import PlanLecture
        return PlanLecture.objects.filter(slug=str(ident)[:80], publie=True).first()
    if type_ == "vision":
        from vision.services import visibles
        return visibles().filter(pk=int(ident)).first() if str(ident).isdigit() else None
    return None


def _nom(u):
    return (u.get_full_name() or u.username).strip() if u else ""


def _carte_objet(request, type_, o):
    if type_ == "publication":
        from . import apercus
        from .api import lien_publication
        image = next((i.image.url for i in o.images.all()[:1]), None)
        if not image:
            image = next((l.get("image") for l in apercus.apercus_pour([o.texte])[o.texte] if l.get("image")), None)
        f = getattr(o.auteur, "fidele", None)
        return {"titre": f"Publication de {_nom(o.auteur)}", "sous_titre": o.created_at.strftime("%d/%m/%Y"),
                "texte": _court(o.texte), "image": _absolu(request, image), "lien": lien_publication(o),
                "auteur": {"nom": _nom(o.auteur), "photo": _absolu(request, f.photo.url) if f and f.photo else None},
                "app": {"ecran": "publication", "id": o.pk}}
    if type_ == "media":
        libelle = {"video": "Prédication vidéo", "audio": "Prédication audio", "document": "Document"}.get(o.type, "Média")
        image = f"https://i.ytimg.com/vi/{o.youtube_id}/hqdefault.jpg" if o.youtube_id else None
        sous = " · ".join(x for x in (o.orateur, o.date.strftime("%d/%m/%Y") if o.date else "") if x)
        return {"titre": o.titre, "sous_titre": sous or libelle, "libelle": libelle, "texte": _court(o.description, 200),
                "image": image, "lien": f"{_origine()}/portail/mediatheque/{o.slug}",
                "app": {"ecran": "media", "slug": o.slug}}
    if type_ == "evenement":
        from django.utils import timezone
        debut = timezone.localtime(o.date_debut) if o.date_debut else None
        sous = " · ".join(x for x in (debut.strftime("%d/%m/%Y %H:%M") if debut else "", o.lieu) if x)
        return {"titre": o.titre, "sous_titre": sous, "texte": _court(o.description, 200),
                "image": _absolu(request, o.banner.url) if o.banner else None,
                "lien": f"{_origine()}/portail/evenements/{o.code}", "app": {"ecran": "evenement", "id": o.pk}}
    if type_ == "salon":
        from django.utils import timezone
        statut = {"en_direct": "En direct", "termine": "Terminé"}.get(o.statut, "Programmé")
        debut = timezone.localtime(o.debut).strftime("%d/%m/%Y %H:%M")
        return {"titre": o.titre, "sous_titre": f"{statut} · {debut}", "texte": _court(o.sujets, 200), "image": None,
                "statut": o.statut, "lien": f"{_origine()}/portail/espace/salons/{o.pk}", "app": {"ecran": "salon", "id": o.pk}}
    if type_ == "temoignage":
        auteur = "Témoignage anonyme" if o.is_anonymous else f"Témoignage de {_nom(o.user)}"
        return {"titre": o.title, "sous_titre": auteur, "texte": _court(o.temoignage), "image": None,
                "lien": f"{_origine()}/portail/espace/prieres", "app": {"ecran": "temoignage", "id": o.pk}}
    if type_ == "formation":
        cours = getattr(o, "cours_en_ligne", None)
        en_ligne = bool(cours and cours.publie)
        image = cours.image.url if en_ligne and cours.image else None
        return {"titre": o.nom, "sous_titre": "Formation en ligne" if en_ligne else f"Formation · {o.duree_mois} mois",
                "texte": _court(o.description, 200), "image": _absolu(request, image),
                "lien": f"{_origine()}/portail/{'academy' if en_ligne else 'formations'}/{o.slug}",
                "app": {"ecran": "formation", "slug": o.slug, "en_ligne": en_ligne}}
    if type_ == "plan":
        jours = o.jours.count() if hasattr(o, "jours") else None
        return {"titre": o.titre, "sous_titre": f"Plan de lecture{f' · {jours} jours' if jours else ''}",
                "texte": _court(o.description, 200), "image": None, "lien": f"{_origine()}/portail/espace/parcours",
                "app": {"ecran": "plan", "slug": o.slug}}
    if type_ == "vision":
        from vision.services import periode
        image = o.visuel_web or o.visuel
        return {"titre": o.titre, "sous_titre": ("Thème de l'année · " if o.niveau == "annuel" else "Thème du mois · ")
                + periode(o), "texte": " · ".join(o.references), "image": _absolu(request, image.url) if image else None,
                "fond": o.fond, "lien": f"{_origine()}/portail/vision/{o.pk}", "app": {"ecran": "vision", "id": o.pk}}
    raise ReferenceInvalide("Type de contenu inconnu.")


# ------------------------------------------------------------------------------------------------ API du module
def normaliser(ref):
    """Référence reçue d'un client → forme stockée {type, id, fond?} ; lève ReferenceInvalide."""
    if not isinstance(ref, dict):
        raise ReferenceInvalide("Référence attendue.")
    type_ = ALIAS.get(str(ref.get("type") or ""), str(ref.get("type") or ""))
    if type_ not in TYPES:
        raise ReferenceInvalide("Type de contenu inconnu.")
    ident = str(ref.get("id") or "").strip()[:120]
    if not ident:
        raise ReferenceInvalide("Identifiant attendu.")
    propre = {"type": type_, "id": ident}
    if type_ == "verset":
        m = _VERSET.match(ident.upper())
        if not m:
            raise ReferenceInvalide("Référence biblique invalide.")
        propre["id"] = f"{m.group(1).upper()}:{m.group(2).upper()}:{int(m.group(3))}:" \
                       f"{plages(analyser_versets(m.group(4))).replace(' ', '')}"
        if ref.get("fond") in FONDS:
            propre["fond"] = ref["fond"]
    if ref.get("libelle") in ("predication", "video", "audio"):
        propre["libelle"] = ref["libelle"]
    return propre


def objet(ref, user):
    """Objet source visible par `user` (None : indisponible). Les versets n'ont pas d'objet."""
    return None if ref["type"] == "verset" else _objet(ref["type"], user, ref["id"])


def auteur_de(ref, obj):
    """Auteur à prévenir d'un partage (contenus créés par un membre seulement)."""
    if ref["type"] == "publication" and obj is not None:
        return obj.auteur
    if ref["type"] == "temoignage" and obj is not None and not obj.is_anonymous:
        return obj.user
    return None


def carte(request, ref, user=None):
    """Carte d'aperçu interactive de `ref` pour `user` (défaut : l'utilisateur de la requête)."""
    if not ref:
        return None
    user = user if user is not None else getattr(request, "user", None)
    try:
        ref = normaliser(ref)
        if ref["type"] == "verset":
            donnees = _carte_verset(request, user, ref["id"], ref)
        else:
            o = _objet(ref["type"], user, ref["id"])
            if o is None:
                return {"type": ref["type"], "id": ref["id"], "disponible": False, "motif": INDISPONIBLE,
                        "libelle": LIBELLES[ref["type"]]}
            donnees = _carte_objet(request, ref["type"], o)
    except ReferenceInvalide as e:
        return {"type": (ref or {}).get("type"), "id": (ref or {}).get("id"), "disponible": False, "motif": str(e),
                "libelle": "Contenu"}
    libelle = donnees.pop("libelle", None) or LIBELLES[ref["type"]]
    if ref.get("libelle") == "video":
        libelle = "Vidéo"
    return {"type": ref["type"], "id": ref["id"], "disponible": True, "libelle": libelle, **donnees}


def compteur(ref):
    """Nombre réel d'actions de partage du contenu (toutes destinations confondues)."""
    from .models import PartageContenu, PartagePublication
    if ref["type"] == "publication" and str(ref["id"]).isdigit():
        return PartagePublication.objects.filter(publication_id=int(ref["id"])).count()
    return PartageContenu.objects.filter(type=ref["type"], ident=ref["id"]).count()


def compter(ref, user, canal):
    from .models import PartageContenu, PartagePublication
    if ref["type"] == "publication" and str(ref["id"]).isdigit():
        canal_pub = {"fil": "republication", "message": "messagerie"}.get(canal, canal)
        canal_pub = canal_pub if canal_pub in PartagePublication.Canal.values else PartagePublication.Canal.NATIF
        PartagePublication.objects.create(publication_id=int(ref["id"]), user=user, canal=canal_pub)
    else:
        PartageContenu.objects.create(type=ref["type"], ident=ref["id"], user=user, canal=canal)

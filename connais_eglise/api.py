"""API publique « Connais ton Église » (sans compte) : uniquement les versions publiées (validées).

GET /api/v2/eglise/                       tout le module en une réponse (cache hors ligne de l'application,
                                          portail) — ETag : `If-None-Match` → 304
GET /api/v2/eglise/rubriques/<code>/      une rubrique (liens directs, référencement)
GET /api/v2/eglise/recherche/?q=…         recherche plein texte dans les contenus publiés

Avant l'activation du module (drapeau « connais_eglise »), seuls les responsables Communication y ont accès
(aperçu), comme pour le portail."""
import hashlib
import json
import re
import unicodedata

from django.core.files.storage import default_storage
from django.http import Http404
from django.utils.cache import patch_cache_control
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from portail.models import ParametresPortail
from portail.public import apercu_autorise
from rbac.models import FeatureFlag

from . import balisage
from .models import Article, Dirigeant, Media, Ministere, Rubrique


def module_actif():
    return FeatureFlag.objects.filter(code="connais_eglise", enabled=True).exists()


def _url(request, chemin):
    return request.build_absolute_uri(default_storage.url(chemin)) if chemin else None


def _video(url):
    ident = balisage.identifiant_youtube(url)
    if not ident:
        return None
    return {"url": f"https://www.youtube.com/watch?v={ident}", "youtube_id": ident,
            "miniature": f"https://i.ytimg.com/vi/{ident}/hqdefault.jpg"}


def _publies(modele):
    return [o for o in modele.objects.exclude(version_publiee=None).order_by("ordre", "pk")]


def contenu_public(request):
    """Tout le contenu publié, prêt à afficher (blocs) et à rechercher (texte brut)."""
    medias = {}
    for m in _publies(Media):
        v = m.version_publiee
        medias[m.pk] = {"id": m.pk, "genre": v["type"], "titre": v["titre"], "legende": v["legende"],
                        "credit": v["credit"], "image": _url(request, v["image"]),
                        "video": _video(v["video_url"]) if v["type"] == "video" else None, "rubrique": v["rubrique"]}
    rubriques = []
    articles_par_rubrique = {}
    for a in _publies(Article):
        v = a.version_publiee
        articles_par_rubrique.setdefault(v["rubrique"], []).append({
            "id": a.pk, "titre": v["titre"], "slug": v["slug"], "resume": v["resume"],
            "blocs": balisage.en_blocs(v["contenu"], medias), "texte": balisage.texte_brut(v["contenu"]),
            "references": balisage.references_de(v["contenu"]), "image": _url(request, v["image"]),
            "video": _video(v["video_url"])})
    for r in _publies(Rubrique):
        v = r.version_publiee
        rubriques.append({
            "code": v["code"], "titre": v["titre"], "sous_titre": v["sous_titre"], "icone": v["icone"],
            "image": _url(request, v["image"]), "introduction": balisage.en_blocs(v["introduction"], medias),
            "introduction_texte": balisage.texte_brut(v["introduction"]), "module_lie": v["module_lie"],
            "lien_externe": v["lien_externe"] if balisage.lien_autorise(v["lien_externe"]) else "",
            "libelle_lien": v["libelle_lien"], "articles": articles_par_rubrique.get(r.pk, []),
            "medias": [m for m in medias.values() if m["rubrique"] == r.pk]})
    dirigeants = [{"id": d.pk, "nom": d.version_publiee["nom"], "fonction": d.version_publiee["fonction"],
                   "resume": d.version_publiee["resume"],
                   "biographie": balisage.en_blocs(d.version_publiee["biographie"], medias),
                   "biographie_texte": balisage.texte_brut(d.version_publiee["biographie"]),
                   "photo": _url(request, d.version_publiee["photo"])} for d in _publies(Dirigeant)]
    ministeres = [{"id": m.pk, "nom": m.version_publiee["nom"], "slug": m.version_publiee["slug"],
                   "accroche": m.version_publiee["accroche"],
                   "description": balisage.en_blocs(m.version_publiee["description"], medias),
                   "description_texte": balisage.texte_brut(m.version_publiee["description"]),
                   "image": _url(request, m.version_publiee["image"])} for m in _publies(Ministere)]
    p = ParametresPortail.courant()
    contacts = {"email": p.email_contact, "telephone": p.telephone_contact, "adresse": p.adresse,
                "youtube": p.lien_youtube, "facebook": p.lien_facebook}
    donnees = {"rubriques": rubriques, "dirigeants": dirigeants, "ministeres": ministeres, "contacts": contacts}
    version = hashlib.sha256(json.dumps(donnees, sort_keys=True, default=str).encode()).hexdigest()[:16]
    return {"version": version, **donnees}


class EgliseBase(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []  # contenu public : aucun cookie / jeton nécessaire
    throttle_scope = "portail-public"

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not module_actif() and not apercu_autorise(self._utilisateur(request)):
            raise Http404

    @staticmethod
    def _utilisateur(request):
        # Aperçu avant ouverture : la session de la console suffit (authentification lue ici seulement)
        from django.contrib.auth import get_user
        return get_user(request._request)


class ContenuView(EgliseBase):
    def get(self, request):
        donnees = contenu_public(request)
        etag = f'"{donnees["version"]}"'
        if request.headers.get("If-None-Match") == etag:
            reponse = Response(status=304)
        else:
            reponse = Response(donnees)
        reponse["ETag"] = etag
        patch_cache_control(reponse, public=module_actif(), max_age=300)
        return reponse


class RubriqueView(EgliseBase):
    def get(self, request, code):
        donnees = contenu_public(request)
        rubrique = next((r for r in donnees["rubriques"] if r["code"] == code), None)
        if not rubrique:
            raise Http404
        extra = {}
        if code == "dirigeants":
            extra["dirigeants"] = donnees["dirigeants"]
        elif code == "ministeres":
            extra["ministeres"] = donnees["ministeres"]
        elif code == "contacts":
            extra["contacts"] = donnees["contacts"]
        return Response({**rubrique, **extra, "rubriques": [
            {"code": r["code"], "titre": r["titre"], "icone": r["icone"]} for r in donnees["rubriques"]]})


def _norm(texte):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFD", (texte or "").lower()).encode("ascii", "ignore").decode())


def _extrait(texte, mots, taille=180):
    plat = re.sub(r"\s+", " ", texte or "")
    norm = _norm(plat)
    i = min((norm.find(m) for m in mots if norm.find(m) >= 0), default=0)
    debut = max(0, i - 60)
    return ("…" if debut else "") + plat[debut:debut + taille].strip() + ("…" if debut + taille < len(plat) else "")


def rechercher(donnees, requete):
    mots = [m for m in _norm(requete).split() if len(m) > 1]
    if not mots:
        return []
    candidats = []
    for r in donnees["rubriques"]:
        candidats.append(("rubrique", r["code"], r["titre"], r["titre"] + " " + r["sous_titre"] + " " +
                          r["introduction_texte"], None))
        for a in r["articles"]:
            candidats.append(("article", r["code"], a["titre"], a["titre"] + " " + a["resume"] + " " + a["texte"],
                              a["slug"]))
    for d in donnees["dirigeants"]:
        candidats.append(("dirigeant", "dirigeants", d["nom"], f'{d["nom"]} {d["fonction"]} {d["resume"]} '
                                                            f'{d["biographie_texte"]}', str(d["id"])))
    for m in donnees["ministeres"]:
        candidats.append(("ministere", "ministeres", m["nom"], f'{m["nom"]} {m["accroche"]} {m["description_texte"]}',
                          m["slug"]))
    resultats = []
    for genre, rubrique, titre, texte, ancre in candidats:
        norm = _norm(texte)
        if all(m in norm for m in mots):
            score = sum(3 if m in _norm(titre) else 1 for m in mots)
            resultats.append({"type": genre, "rubrique": rubrique, "titre": titre, "ancre": ancre,
                              "extrait": _extrait(texte, mots), "score": score})
    resultats.sort(key=lambda x: -x["score"])
    return resultats[:30]


class RechercheView(EgliseBase):
    def get(self, request):
        q = (request.query_params.get("q") or "")[:100]
        return Response({"q": q, "resultats": rechercher(contenu_public(request), q)})

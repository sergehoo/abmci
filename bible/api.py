"""API Bible 2.0 (INN-32). Publique (sans compte) sauf les données personnelles. Les API historiques
(/api/versions/, /api/verses/, /api/v2/public/bible/…) restent inchangées pour l'application publiée.

GET  /api/v2/bible/versions/                         éditions (disponibles et catalogue sous licence)
GET  /api/v2/bible/<ed>/livres/                      livres et chapitres de l'édition
GET  /api/v2/bible/<ed>/<livre>/<chapitre>/          lecture d'un chapitre
GET  /api/v2/bible/comparer/?versions=LSG,KJV&livre=JHN&chapitre=3   comparaison alignée (numérotations différentes)
GET  /api/v2/bible/recherche/?q=…&version=LSG        recherche plein texte (sans accents, racinisation)
GET  /api/v2/bible/references/?version=…&livre=…&chapitre=…&verset=…  références croisées (OpenBible.info, CC BY)
GET  /api/v2/bible/<ed>/telecharger/                 base SQLite hors ligne (éditions téléchargeables)
GET  /api/v2/bible/moi/  POST /api/v2/bible/moi/synchroniser/   données personnelles (compte requis)"""
import unicodedata

from django.core.cache import cache
from django.contrib.postgres.search import SearchHeadline, SearchQuery, SearchRank
from abmci.services.stockage_prive import stockage_prive as stockage
from django.db import transaction
from django.db.models import Case, F, Func, IntegerField, Max, Q, TextField, Value, When
from django.http import FileResponse, Http404
from django.utils import timezone
from django.utils.cache import patch_cache_control
from django.utils.dateparse import parse_datetime
from dj_rest_auth.jwt_auth import JWTCookieAuthentication
from rest_framework import serializers
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from fidele.models import BibleVerse, BibleVersion

from .correspondances import convertir, depuis_reference
from .importeurs import config_recherche, generer_sqlite, normaliser_requete
from .livres import CODES, PAR_CODE
from .models import (FavoriBible, LectureBible, NoteBible, PreferencesBible, ReferenceCroisee, StatistiqueBible,
                     SurlignageBible)
from .services import compter, edition_ou_none, nom_livre, resoudre_livre


class Publique(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "bible"

    def edition(self, code):
        v = edition_ou_none(code)
        if v is None:
            raise Http404("Édition indisponible.")
        return v


def presenter_edition(v):
    disponible = v.publiee and v.texte_autorise and v.total_verses > 0
    return {
        "code": v.code, "nom": v.name, "langue": v.language, "edition": v.edition, "licence": v.licence,
        "licence_label": v.get_licence_display(), "disponible": disponible,
        "telechargeable": disponible and v.telechargeable, "versets": v.total_verses if disponible else 0,
        "taille": v.fichier_sqlite_taille if disponible else 0, "etag": v.etag if disponible else "",
        "source": v.source_url, "ordre": v.ordre,
        "mention": "Domaine public" if v.licence == BibleVersion.Licence.DOMAINE_PUBLIC else
        (v.licence_detail if disponible else "Disponible prochainement, sous réserve d'un accord de licence."),
    }


class VersionsView(Publique):
    def get(self, request):
        editions = BibleVersion.objects.order_by("ordre", "code")
        r = Response([presenter_edition(v) for v in editions if v.publiee or v.licence == BibleVersion.Licence.LICENCE_REQUISE])
        patch_cache_control(r, public=True, max_age=600)
        return r


class LivresView(Publique):
    def get(self, request, edition):
        v = self.edition(edition)
        chapitres = dict(BibleVerse.objects.filter(version=v).values_list("book_code").annotate(m=Max("chapter"))
                         .values_list("book_code", "m"))
        r = Response([{"code": c, "nom": nom_livre(c, v.language), "nom_fr": PAR_CODE[c]["nom_fr"],
                       "testament": PAR_CODE[c]["testament"], "chapitres": chapitres[c]}
                      for c in CODES if c in chapitres])
        patch_cache_control(r, public=True, max_age=3600)
        return r


def _voisins(v, livre, chapitre):
    """Chapitres précédent et suivant réellement présents dans l'édition (en passant d'un livre à l'autre)."""
    cle = f"bible:chapitres:{v.code}:{v.etag}"
    tous = cache.get(cle)
    if tous is None:
        tous = sorted(set(BibleVerse.objects.filter(version=v).values_list("book_code", "chapter")),
                      key=lambda x: (CODES.index(x[0]) if x[0] in CODES else 999, x[1]))
        cache.set(cle, tous, 86400)
    i = tous.index((livre, chapitre))
    fmt = lambda p: {"livre": p[0], "nom": nom_livre(p[0], v.language), "nom_fr": PAR_CODE[p[0]]["nom_fr"],  # noqa: E731
                     "chapitre": p[1]}
    return (fmt(tous[i - 1]) if i > 0 else None), (fmt(tous[i + 1]) if i + 1 < len(tous) else None)


class ChapitreView(Publique):
    def get(self, request, edition, livre, chapitre):
        v = self.edition(edition)
        code = resoudre_livre(livre)
        versets = list(BibleVerse.objects.filter(version=v, book_code=code, chapter=chapitre).order_by("verse")
                       .values_list("verse", "text"))
        if not versets:
            raise Http404("Chapitre introuvable.")
        compter(v.code, StatistiqueBible.Metrique.LECTURE)
        precedent, suivant = _voisins(v, code, chapitre)
        r = Response({"version": v.code, "langue": v.language, "livre": code, "nom": nom_livre(code, v.language),
                      "chapitre": chapitre, "versets": [{"numero": n, "texte": t} for n, t in versets],
                      "precedent": precedent, "suivant": suivant, "etag": v.etag})
        patch_cache_control(r, public=True, max_age=3600)
        return r


class ComparerView(Publique):
    MAX = 4

    def get(self, request):
        codes = [c.strip() for c in (request.query_params.get("versions") or "").split(",") if c.strip()][:self.MAX]
        editions = [self.edition(c) for c in dict.fromkeys(codes)]
        if len(editions) < 2:
            raise ValidationError({"versions": "Choisissez au moins deux éditions."})
        livre = resoudre_livre(request.query_params.get("livre"))
        try:
            chapitre = int(request.query_params.get("chapitre") or 0)
        except ValueError:
            chapitre = 0
        if not livre or chapitre < 1:
            raise ValidationError({"livre": "Livre et chapitre requis."})
        ref = editions[0]
        textes = {}
        for e in editions:
            textes[e.code] = {(c, n): t for c, n, t in BibleVerse.objects.filter(version=e, book_code=livre).filter(
                chapter__in=range(max(1, chapitre - 1), chapitre + 2)).values_list("chapter", "verse", "text")}
        lignes = []
        for (c, n), texte in sorted((k, t) for k, t in textes[ref.code].items() if k[0] == chapitre):
            cellules = {ref.code: {"numero": f"{c}:{n}", "texte": texte}}
            for e in editions[1:]:
                cible = convertir(ref.code, e.code, livre, c, n)
                if cible and cible not in textes[e.code]:
                    textes[e.code].update({(cc, nn): t for cc, nn, t in BibleVerse.objects.filter(
                        version=e, book_code=livre, chapter=cible[0]).values_list("chapter", "verse", "text")})
                cellules[e.code] = ({"numero": f"{cible[0]}:{cible[1]}", "texte": textes[e.code].get(cible, "")}
                                    if cible else {"numero": "", "texte": ""})
            lignes.append({"verset": n, "textes": cellules})
        if not lignes:
            raise Http404("Chapitre introuvable.")
        for e in editions:
            compter(e.code, StatistiqueBible.Metrique.COMPARAISON)
        return Response({"reference": ref.code, "livre": livre, "nom": nom_livre(livre, ref.language),
                         "chapitre": chapitre,
                         "versions": [{"code": e.code, "nom": e.name, "langue": e.language} for e in editions],
                         "lignes": lignes})


class RechercheView(Publique):
    PAR_PAGE = 20

    def get(self, request):
        q = (request.query_params.get("q") or "").strip()[:120]
        v = self.edition(request.query_params.get("version") or "LSG")
        if len(q) < 2:
            return Response({"q": q, "total": 0, "resultats": []})
        config = config_recherche(v)
        requete = SearchQuery(normaliser_requete(q), config=config, search_type="websearch")
        qs = BibleVerse.objects.filter(version=v, recherche=requete)
        if request.query_params.get("testament") in ("AT", "NT"):
            qs = qs.filter(book_code__in=[c for c in CODES if PAR_CODE[c]["testament"] == request.query_params["testament"]])
        if request.query_params.get("livre"):
            qs = qs.filter(book_code=resoudre_livre(request.query_params["livre"]))
        try:
            page = max(1, int(request.query_params.get("page") or 1))
        except ValueError:
            page = 1
        total = qs.count()
        # Les versets contenant l'expression exacte (mots dans l'ordre) passent devant, puis rang de pertinence
        # (texte littéral, insensible aux accents et à la forme de l'apostrophe ; puis expression racinisée)
        expression = SearchQuery(normaliser_requete(q), config=config, search_type="phrase")
        sans_accents = "".join(c for c in unicodedata.normalize("NFKD", q) if not unicodedata.combining(c))
        litteral = Q()
        for x in {sans_accents, sans_accents.replace("'", "’"), sans_accents.replace("’", "'")}:
            litteral |= Q(texte_sans_accents__icontains=x)
        lignes = (qs.alias(texte_sans_accents=Func(F("text"), function="unaccent", output_field=TextField()))
                  .annotate(exact=Case(When(litteral, then=Value(2)), When(recherche=expression, then=Value(1)),
                                         default=Value(0), output_field=IntegerField()),
                              rang=SearchRank(F("recherche"), requete, cover_density=True, normalization=2),
                              extrait=SearchHeadline("text", requete, config=config, start_sel="[[", stop_sel="]]",
                                                     max_words=40, min_words=20, highlight_all=True))
                  .order_by("-exact", "-rang", "id")[(page - 1) * self.PAR_PAGE: page * self.PAR_PAGE])
        compter(v.code, StatistiqueBible.Metrique.RECHERCHE)
        return Response({"q": q, "version": v.code, "total": total, "page": page, "resultats": [
            {"livre": x.book_code, "nom": nom_livre(x.book_code, v.language), "chapitre": x.chapter,
             "verset": x.verse, "texte": x.text, "extrait": x.extrait} for x in lignes]})


class ReferencesView(Publique):
    def get(self, request):
        v = self.edition(request.query_params.get("version") or "LSG")
        livre = resoudre_livre(request.query_params.get("livre"))
        try:
            chapitre, verset = int(request.query_params["chapitre"]), int(request.query_params["verset"])
        except (KeyError, ValueError):
            raise ValidationError({"verset": "Chapitre et verset requis."})
        from .correspondances import vers_reference
        ref = vers_reference(v.code, livre, chapitre, verset)
        if ref is None:
            return Response({"source": "OpenBible.info (CC BY)", "references": []})
        sortie = []
        for r in ReferenceCroisee.objects.filter(livre=livre, chapitre=ref[0], verset=ref[1]).order_by("-votes")[:15]:
            debut = depuis_reference(v.code, r.vers_livre, r.vers_chapitre, r.vers_verset)
            if not debut:
                continue
            fin = (depuis_reference(v.code, r.vers_livre, r.vers_chapitre_fin, r.vers_verset_fin)
                   if r.vers_verset_fin else None)
            fin = fin if fin and fin[0] == debut[0] and fin[1] >= debut[1] else None
            texte = " ".join(BibleVerse.objects.filter(
                version=v, book_code=r.vers_livre, chapter=debut[0], verse__gte=debut[1],
                verse__lte=(fin or debut)[1]).order_by("verse").values_list("text", flat=True)[:6])
            sortie.append({"livre": r.vers_livre, "nom": nom_livre(r.vers_livre, v.language), "chapitre": debut[0],
                           "verset": debut[1], "verset_fin": fin[1] if fin else None, "texte": texte, "votes": r.votes})
        return Response({"source": "OpenBible.info (CC BY)", "references": sortie})


class TelechargerView(Publique):
    def get(self, request, edition):
        v = self.edition(edition)
        if not v.telechargeable:
            raise Http404("Édition non téléchargeable.")
        etag = f'"{v.etag}"'
        if v.etag and request.headers.get("If-None-Match") == etag:
            return Response(status=304)
        if not v.fichier_sqlite or not stockage.exists(v.fichier_sqlite):
            generer_sqlite(v)
        compter(v.code, StatistiqueBible.Metrique.TELECHARGEMENT)
        r = FileResponse(stockage.open(v.fichier_sqlite, "rb"), as_attachment=True, filename=f"bible-{v.code}.sqlite",
                         content_type="application/vnd.sqlite3")
        r["ETag"] = etag
        r["X-Empreinte-SHA256"] = v.fichier_sqlite_empreinte
        return r


# ------------------------------------------------------------------------------------- données personnelles
MODELES = {"surlignages": SurlignageBible, "notes": NoteBible, "favoris": FavoriBible, "lectures": LectureBible}
CHAMPS = {
    "surlignages": ("version", "livre", "chapitre", "verset", "couleur"),
    "notes": ("version", "livre", "chapitre", "verset", "verset_fin", "texte"),
    "favoris": ("version", "livre", "chapitre", "verset", "verset_fin"),
    "lectures": ("version", "livre", "chapitre", "verset"),
}


class ElementSerializer(serializers.Serializer):
    uuid = serializers.UUIDField()
    modifie_le = serializers.DateTimeField()
    supprime = serializers.BooleanField(default=False)
    version = serializers.CharField(max_length=16, required=False, allow_blank=True, default="")
    livre = serializers.ChoiceField(choices=CODES)
    chapitre = serializers.IntegerField(min_value=1, max_value=150)
    verset = serializers.IntegerField(min_value=1, max_value=200, required=False, default=1)
    verset_fin = serializers.IntegerField(min_value=1, max_value=200, required=False, allow_null=True)
    couleur = serializers.ChoiceField(choices=SurlignageBible.COULEURS, required=False, default="jaune")
    texte = serializers.CharField(max_length=10_000, required=False, allow_blank=True, default="")


def _presenter(type_, o):
    d = {"uuid": str(o.uuid), "modifie_le": o.modifie_le, "supprime": o.supprime}
    for c in CHAMPS[type_]:
        d[c] = getattr(o, c)
    return d


def etat_personnel(user, depuis=None):
    sortie = {}
    for type_, modele in MODELES.items():
        qs = modele.objects.filter(user=user)
        if depuis:
            qs = qs.filter(modifie_le__gt=depuis)
        elif type_ != "lectures":
            qs = qs.filter(supprime=False)
        if type_ == "lectures":
            qs = qs.order_by("-modifie_le")[:100]
        sortie[type_] = [_presenter(type_, o) for o in qs]
    prefs = PreferencesBible.objects.filter(user=user).first()
    sortie["preferences"] = {"donnees": prefs.donnees, "modifie_le": prefs.modifie_le} if prefs else None
    derniere = LectureBible.objects.filter(user=user, supprime=False).order_by("-modifie_le").first()
    sortie["reprise"] = _presenter("lectures", derniere) if derniere else None
    return sortie


class MoiView(APIView):
    # Application (jeton) et portail (session ; CSRF vérifié par DRF sur les écritures)
    authentication_classes = [JWTCookieAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]
    throttle_scope = "bible-sync"

    def get(self, request):
        return Response({"curseur": timezone.now(), **etat_personnel(request.user)})


class SynchroniserView(APIView):
    """Synchronisation idempotente : chaque élément porte un identifiant choisi par l'appareil ; le plus récent gagne
    (modifie_le) ; une suppression est propagée (supprime=true). Un identifiant appartenant à un autre compte est
    ignoré (aucune écriture sur les données d'autrui)."""
    authentication_classes = [JWTCookieAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]
    throttle_scope = "bible-sync"
    MAX_ELEMENTS = 500

    def post(self, request):
        depuis = parse_datetime(str(request.data.get("depuis") or "")) if request.data.get("depuis") else None
        bilan = {}
        with transaction.atomic():
            for type_, modele in MODELES.items():
                elements = request.data.get(type_) or []
                if not isinstance(elements, list) or len(elements) > self.MAX_ELEMENTS:
                    raise ValidationError({type_: f"Liste de {self.MAX_ELEMENTS} éléments au plus attendue."})
                appliques = 0
                for brut in elements:
                    ser = ElementSerializer(data=brut)
                    if not ser.is_valid():
                        continue
                    d = ser.validated_data
                    existant = modele.objects.filter(uuid=d["uuid"]).first()
                    if existant and existant.user_id != request.user.pk:
                        continue
                    if existant and existant.modifie_le >= d["modifie_le"]:
                        continue
                    o = existant or modele(uuid=d["uuid"], user=request.user)
                    o.modifie_le, o.supprime = min(d["modifie_le"], timezone.now()), d["supprime"]
                    for c in CHAMPS[type_]:
                        if c in d:
                            setattr(o, c, d[c])
                    o.save()
                    appliques += 1
                bilan[type_] = appliques
            prefs = request.data.get("preferences")
            if isinstance(prefs, dict) and isinstance(prefs.get("donnees"), dict) and len(str(prefs["donnees"])) < 5000:
                quand = parse_datetime(str(prefs.get("modifie_le") or "")) or timezone.now()
                p, _ = PreferencesBible.objects.get_or_create(user=request.user)
                if quand > p.modifie_le or not p.donnees:
                    p.donnees, p.modifie_le = prefs["donnees"], min(quand, timezone.now())
                    p.save()
                    bilan["preferences"] = 1
        return Response({"curseur": timezone.now(), "appliques": bilan, **etat_personnel(request.user, depuis)})

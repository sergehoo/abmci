"""API publique du portail (cahier §10) — lecture seule, sans compte, limitée et mise en cache.

Seules des données destinées au public sont exposées : événements explicitement publiés, assemblées
(nom, ville, pasteur, position), formations actives, pages publiées, Bible et verset du jour.
Aucune donnée de fidèle n'est renvoyée (l'invitation n'affiche que le prénom de l'invitant)."""
from datetime import timedelta
from datetime import timezone as dt_timezone

from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.core.cache import cache
from django.db.models import Count, F, Max, Min, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.cache import add_never_cache_headers, patch_cache_control
from rest_framework.authentication import SessionAuthentication
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from event.models import Evenement
from fidele.models import BibleVerse, BibleVersion, Eglise, VerseOfDay
from formation.models import Formation, FormationInscription, FormationSession
from rbac.models import FeatureFlag, ParametresMobile
from rbac.services import resolve_grants

from abmci.services.acces import ouvert_au_public

from .medias import predications
from .models import Invitation, PagePortail, ParametresPortail


def portail_ouvert():
    return FeatureFlag.objects.filter(code="portail", enabled=True).exists()


def apercu_autorise(user):
    """Avant l'ouverture publique, les responsables Communication prévisualisent le portail."""
    return bool(user and user.is_authenticated and resolve_grants(user).has("communication.view"))


def evenements_publics():
    """Événements publiés (une occurrence hérite de la publication de sa série)."""
    from invitations.models import CampagneInvitation
    reserves = CampagneInvitation.objects.filter(acces=CampagneInvitation.Acces.INVITATION).values("evenement_id")
    return (Evenement.objects.filter(Q(public=True) | Q(parent__public=True)).exclude(pk__in=reserves)
            .select_related("eglise", "type"))


def absolu(request, fichier):
    try:
        return request.build_absolute_uri(fichier.url) if fichier else None
    except ValueError:
        return None


def ref_eglise(e):
    return {"id": e.pk, "nom": e.name or "", "ville": e.ville or ""} if e else None


def evenement_public(request, e, detail=False):
    data = {
        "code": e.code, "titre": e.titre, "debut": e.date_debut, "fin": e.date_fin, "lieu": e.lieu,
        "eglise": ref_eglise(e.eglise), "type": e.type.name if e.type_id else None,
        "banniere": absolu(request, e.banner),
    }
    if detail:
        from event.api_v2 import programme
        data["description"] = e.description
        data["programme"] = programme(e)
    return data


def assemblee_publique(e, distance=None):
    return {
        "id": e.pk, "nom": e.name or "", "ville": e.ville or "", "pasteur": e.pasteur or "",
        "position": {"lat": e.location.y, "lng": e.location.x} if e.location else None,
        "distance_km": round(distance.km, 1) if distance is not None else None,
    }


def page_publique(request, p, detail=False):
    data = {"slug": p.slug, "titre": p.titre, "resume": p.resume, "image": absolu(request, p.image),
            "mise_a_jour": p.updated_at}
    if detail:
        data["contenu"] = p.contenu
    return data


def verset_du_jour(eglise_id=None):
    aujourd_hui = timezone.localdate()
    from bible.services import verset_programme
    programme = verset_programme(aujourd_hui)
    if programme:
        return {"texte": programme["texte"], "reference": programme["reference"], "date": aujourd_hui}
    qs = VerseOfDay.objects.filter(date=aujourd_hui)
    if eglise_id:
        qs = qs.filter(eglise_id=eglise_id)
    v = qs.order_by("eglise_id").first()
    if v:
        return {"texte": v.text, "reference": v.reference, "date": v.date}
    eglises = Eglise.objects.exclude(verse_du_jour__isnull=True).exclude(verse_du_jour="")
    if eglise_id:
        eglises = eglises.filter(pk=eglise_id)
    e = eglises.order_by("-verse_date", "pk").first()
    if e:
        return {"texte": e.verse_du_jour, "reference": e.verse_reference or "", "date": e.verse_date}
    return None


def sessions_ouvertes():
    return (FormationSession.objects
            .filter(Q(statut=FormationSession.Statut.EN_COURS) |
                    Q(statut=FormationSession.Statut.PLANIFIEE, date_debut__gte=timezone.localdate()))
            .annotate(inscrits=Count("inscriptions", filter=Q(inscriptions__statut=FormationInscription.Statut.ACTIF)))
            .order_by("date_debut"))


def formation_publique(f, sessions, detail=False):
    data = {
        "slug": f.slug, "nom": f.nom, "theme": f.get_theme_display(), "duree_mois": f.duree_mois,
        "format": f.format, "resume": (f.description or "")[:220],
        "prochaine_session": None,
    }
    liste = [{"nom": s.nom, "debut": s.date_debut, "fin": s.date_fin, "lieu": s.lieu,
              "statut": s.get_statut_display(), "places_restantes": max(s.capacite_max - s.inscrits, 0)}
             for s in sessions]
    if liste:
        data["prochaine_session"] = liste[0]
    if detail:
        data.update({"description": f.description, "sessions": liste})
    return data


class PublicPagination(PageNumberPagination):
    page_size = 12
    max_page_size = 48
    page_size_query_param = "taille"

    def get_paginated_response(self, data):
        return Response({"count": self.page.paginator.count, "page": self.page.number,
                         "pages": self.page.paginator.num_pages, "results": data})


class PublicView(APIView):
    """Lecture seule et anonyme ; le cookie de session ne sert qu'à l'aperçu avant ouverture."""
    authentication_classes = [SessionAuthentication]
    permission_classes = [AllowAny]
    throttle_scope = "portail-public"
    duree_cache = 300

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.apercu = False
        if not portail_ouvert():
            if not apercu_autorise(request.user):
                raise Http404("Portail non ouvert.")
            self.apercu = True

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["X-Robots-Tag"] = "noindex"
        if response.status_code == 200 and request.method == "GET":
            if getattr(self, "apercu", False) or not self.duree_cache:
                add_never_cache_headers(response)
            else:
                patch_cache_control(response, public=True, max_age=self.duree_cache)
        return response


class AccueilView(PublicView):
    def get(self, request):
        maintenant = timezone.now()
        evenements = evenements_publics().filter(date_fin__gte=maintenant).order_by("date_debut")[:6]
        sessions = list(sessions_ouvertes().select_related("formation").filter(formation__actif=True))
        vues, formations = set(), []
        for s in sessions:
            if s.formation_id not in vues and len(formations) < 4:
                vues.add(s.formation_id)
                formations.append(formation_publique(s.formation, [s]))
        p = ParametresMobile.courant()
        reglages = ParametresPortail.courant()
        return Response({
            "verset": verset_du_jour(),
            "evenements": [evenement_public(request, e) for e in evenements],
            "formations": formations,
            "pages": [page_publique(request, pg) for pg in PagePortail.objects.filter(publiee=True)[:6]],
            "chiffres": {"assemblees": Eglise.objects.count(),
                         "evenements_a_venir": evenements_publics().filter(date_fin__gte=maintenant).count()},
            "application": {"android": p.url_android or None, "ios": p.url_ios or None},
            "predications": predications(reglages, limite=3)["videos"],
            "mediatheque": mediatheque_accueil(request),
            "campagnes": campagnes_accueil(request),
            "modules": {"emploi": ouvert_au_public("emploi"), "annuaire": ouvert_au_public("business"),
                        "academy": ouvert_au_public("academy"), "eglise": _connais_eglise_actif()},
            "contact": contact(reglages),
            "apercu": self.apercu,
        })


def _connais_eglise_actif():
    from connais_eglise.api import module_actif
    return module_actif()


def mediatheque_accueil(request):
    from mediatheque.api import ouverte, presenter, publies
    if not ouverte():
        return None
    return [presenter(request, m) for m in publies().order_by("-date", "-created_at")[:3]]


def campagnes_accueil(request):
    from financement.api import active, avec_collecte, ouvert, presenter
    from financement.models import Campagne
    if not ouvert():
        return None
    return [presenter(request, c) for c in avec_collecte(Campagne.objects.filter(publiee=True, cloturee=False)
                                                         .select_related("eglise")).order_by("-debut")[:6] if active(c)][:3]


def contact(r):
    return {"email": r.email_contact or None, "telephone": r.telephone_contact or None, "adresse": r.adresse or None,
            "facebook": r.lien_facebook or None, "youtube": r.lien_youtube or None}


class PredicationsView(PublicView):
    duree_cache = 600

    def get(self, request):
        return Response(predications(ParametresPortail.courant()))


class AssembleesView(PublicView):
    def get(self, request):
        qs = Eglise.objects.all()
        q = (request.query_params.get("q") or "").strip()[:80]
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(ville__icontains=q) | Q(pasteur__icontains=q))
        try:
            lat, lng = float(request.query_params["lat"]), float(request.query_params["lng"])
            if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                raise ValueError
        except (KeyError, ValueError):
            return Response([assemblee_publique(e) for e in qs.order_by("name")])
        origine = Point(lng, lat, srid=4326)
        qs = qs.filter(location__isnull=False).annotate(distance=Distance("location", origine)).order_by("distance")
        return Response([assemblee_publique(e, e.distance) for e in qs[:30]])


class AssembleeView(PublicView):
    def get(self, request, pk):
        e = get_object_or_404(Eglise, pk=pk)
        a_venir = evenements_publics().filter(eglise=e, date_fin__gte=timezone.now()).order_by("date_debut")[:10]
        return Response({**assemblee_publique(e), "verset": verset_du_jour(e.pk),
                         "evenements": [evenement_public(request, ev) for ev in a_venir]})


class EvenementsView(PublicView):
    def get(self, request):
        p = request.query_params
        qs = evenements_publics()
        if p.get("periode") == "passes":
            qs = qs.filter(date_fin__lt=timezone.now(), date_fin__gte=timezone.now() - timedelta(days=365))
            qs = qs.order_by("-date_debut")
        else:
            qs = qs.filter(date_fin__gte=timezone.now()).order_by("date_debut")
        if (p.get("eglise") or "").isdigit():
            qs = qs.filter(eglise_id=int(p["eglise"]))
        if p.get("q"):
            q = p["q"].strip()[:80]
            qs = qs.filter(Q(titre__icontains=q) | Q(lieu__icontains=q) | Q(eglise__ville__icontains=q))
        pagination = PublicPagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        return pagination.get_paginated_response([evenement_public(request, e) for e in page])


class EvenementView(PublicView):
    def get(self, request, code):
        e = get_object_or_404(evenements_publics(), code=code)
        return Response(evenement_public(request, e, detail=True))


def _ics_texte(v):
    return (v or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _ics_date(dt):
    return dt.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")  # django.utils.timezone.utc : retiré en Django 5


class EvenementIcsView(PublicView):
    """Ajout à l'agenda (fichier iCalendar)."""

    def get(self, request, code):
        e = get_object_or_404(evenements_publics(), code=code)
        lieu = ", ".join(x for x in [e.lieu, e.eglise.name if e.eglise_id else ""] if x)
        lignes = [
            "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ABMCI//Alliance Connect Portail//FR", "CALSCALE:GREGORIAN",
            "BEGIN:VEVENT", f"UID:{e.code}@alliance-connect", f"DTSTAMP:{_ics_date(timezone.now())}",
            f"DTSTART:{_ics_date(e.date_debut)}", f"DTEND:{_ics_date(e.date_fin)}",
            f"SUMMARY:{_ics_texte(e.titre)}", f"LOCATION:{_ics_texte(lieu)}",
            f"DESCRIPTION:{_ics_texte((e.description or '')[:1500])}",
            f"URL:{request.build_absolute_uri(f'/portail/evenements/{e.code}')}",
            "END:VEVENT", "END:VCALENDAR",
        ]
        resp = HttpResponse("\r\n".join(lignes) + "\r\n", content_type="text/calendar; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{e.code}.ics"'
        return resp


class FormationsView(PublicView):
    def get(self, request):
        sessions = {}
        for s in sessions_ouvertes().filter(formation__actif=True):
            sessions.setdefault(s.formation_id, []).append(s)
        formations = Formation.objects.filter(actif=True).order_by("nom")
        data = [formation_publique(f, sessions.get(f.pk, [])) for f in formations]
        # Les parcours avec une session ouverte d'abord
        data.sort(key=lambda d: (d["prochaine_session"] is None, str(d["prochaine_session"]["debut"])
                                 if d["prochaine_session"] else d["nom"]))
        return Response(data)


class FormationView(PublicView):
    def get(self, request, slug):
        f = get_object_or_404(Formation, slug=slug, actif=True)
        return Response(formation_publique(f, list(sessions_ouvertes().filter(formation=f)), detail=True))


class PagesView(PublicView):
    def get(self, request):
        return Response([page_publique(request, p) for p in PagePortail.objects.filter(publiee=True)])


class PageView(PublicView):
    def get(self, request, slug):
        return Response(page_publique(request, get_object_or_404(PagePortail, slug=slug, publiee=True), detail=True))


class BibleVersionsView(PublicView):
    duree_cache = 86400

    def get(self, request):
        from bible.services import editions_disponibles
        return Response([{"code": v.code, "nom": v.name, "langue": v.language} for v in editions_disponibles()])


class BibleLivresView(PublicView):
    duree_cache = 86400

    def get(self, request, version):
        v = get_object_or_404(BibleVersion, code=version)
        cle = f"portail:bible:livres:{v.code}:{v.etag or v.updated_at.timestamp()}"
        livres = cache.get(cle)
        if livres is None:
            # Ordre canonique (code USFM), noms Louis Segond pour toutes les éditions (adresses stables du portail)
            from bible.livres import CODES
            rang = {c: i for i, c in enumerate(CODES)}
            livres = [{"livre": r["book"], "chapitres": r["chapitres"]} for r in sorted(
                BibleVerse.objects.filter(version=v).values("book", "book_code").annotate(
                    premier=Min("id"), chapitres=Max("chapter")),
                key=lambda r: (rang.get(r["book_code"], 999), r["premier"]))]
            cache.set(cle, livres, 86400)
        return Response(livres)


class BibleChapitreView(PublicView):
    duree_cache = 86400

    def get(self, request, version, livre, chapitre):
        versets = list(BibleVerse.objects.filter(version__code=version, book=livre, chapter=chapitre)
                       .order_by("verse").values("verse", "text"))
        if not versets:
            raise Http404("Chapitre introuvable.")
        return Response({"version": version, "livre": livre, "chapitre": chapitre,
                         "versets": [{"numero": x["verse"], "texte": x["text"]} for x in versets]})


class VersetDuJourView(PublicView):
    duree_cache = 600

    def get(self, request):
        e = request.query_params.get("eglise") or ""
        return Response(verset_du_jour(int(e) if e.isdigit() else None))


class InvitationPubliqueView(PublicView):
    """Lien partagé « X vous invite » : prénom de l'invitant et, s'il y a lieu, l'événement publié."""
    duree_cache = 0

    def get(self, request, jeton):
        inv = get_object_or_404(Invitation.objects.select_related("auteur__fidele__eglise", "evenement__eglise",
                                                                  "evenement__type"), jeton=jeton, active=True)
        Invitation.objects.filter(pk=inv.pk).update(vues=F("vues") + 1)
        return Response(invitation_publique(request, inv))


def prenom(user):
    return (user.first_name or "").strip().split(" ")[0] or "Un membre"


def invitation_publique(request, inv):
    evenement = inv.evenement
    if evenement and not evenements_publics().filter(pk=evenement.pk).exists():
        evenement = None  # dépublié depuis : l'invitation reste valable sans l'événement
    fidele = getattr(inv.auteur, "fidele", None)
    return {
        "jeton": inv.jeton, "prenom": prenom(inv.auteur), "message": inv.message,
        "eglise": ref_eglise(fidele.eglise) if fidele and fidele.eglise_id else None,
        "evenement": evenement_public(request, evenement) if evenement else None,
    }

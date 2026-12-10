"""Service du portail web : coquille React + référencement rendu côté serveur (cahier §10).

Pour chaque route publique, Django injecte dans index.html le titre, la description, l'URL canonique,
les balises de partage (Open Graph) et un pré-rendu HTML du contenu (lisible sans JavaScript) ; React
remplace ce pré-rendu au chargement. Les pages privées (espace membre, connexion, invitations) sont
marquées « noindex » et exclues de robots.txt et du plan du site. Toute valeur est échappée."""
import json
import mimetypes
import re
from pathlib import Path

from django.conf import settings
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404, HttpResponse
from django.utils import timezone
from django.utils.cache import add_never_cache_headers, patch_cache_control
from django.utils.html import escape, format_html, format_html_join
from django.utils.text import Truncator

from fidele.models import BibleVerse, Eglise
from formation.models import Formation

from .medias import predications
from .models import Invitation, PagePortail, ParametresPortail
from .public import apercu_autorise, evenements_publics, portail_ouvert, prenom

SITE = "ABMCI"
DESCRIPTION = ("Assemblées, événements, formations et Bible de l'ABMCI : retrouvez la communauté "
               "Alliance Connect près de chez vous.")
def csp(request):
    """WebSocket de messagerie limité à l'hôte du portail ; lecteur vidéo limité à youtube-nocookie."""
    ws = f"{'wss' if request.is_secure() else 'ws'}://{request.get_host()}"
    return ("default-src 'self'; img-src 'self' data: blob: https:; media-src 'self' blob:; "
            "style-src 'self' 'unsafe-inline'; font-src 'self' data:; "
            f"connect-src 'self' {ws}; manifest-src 'self'; worker-src 'self'; "
            "frame-src https://www.youtube-nocookie.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
PRIVEES = re.compile(r"^(espace|connexion|inscription|mot-de-passe-oublie|projection|invitation|presence)(/|$)")
TITRES_PRIVES = {"connexion": "Connexion", "inscription": "Créer un compte", "mot-de-passe-oublie": "Mot de passe oublié",
                 "projection": "Projection — Live Bible", "invitation": "Invitation",  # lien personnel d'un invité
                 "presence": "Confirmer ma présence"}  # QR de l'événement lu par l'appareil photo
DEBUT_TETE, FIN_TETE = "<!--portail:head-->", "<!--/portail:head-->"
PRERENDU = "<!--portail:ssr-->"


def _dist():
    return Path(getattr(settings, "PORTAIL_DIST_DIR", settings.BASE_DIR / "portail-web" / "dist")).resolve()


def _court(texte, n=180):
    return Truncator(" ".join((texte or "").split())).chars(n)


def _date(dt):
    return timezone.localtime(dt).strftime("%d/%m/%Y à %H:%M") if dt else ""


class Meta:
    def __init__(self, titre, description=DESCRIPTION, image=None, type_og="website", statut=200,
                 indexable=True, jsonld=None, corps=""):
        self.titre, self.description, self.image, self.type_og = titre, description, image, type_og
        self.statut, self.indexable, self.jsonld, self.corps = statut, indexable, jsonld, corps


def _liens(items):
    return format_html("<ul>{}</ul>", format_html_join("", '<li><a href="{}">{}</a>{}</li>', items))


def _introuvable():
    return Meta("Page introuvable", "Cette page n'existe pas ou n'est plus publiée.", statut=404, indexable=False,
                corps=format_html("<h1>Page introuvable</h1><p>{}</p>", "Cette page n'existe pas ou n'est plus publiée."))


def _evenement_jsonld(request, e):
    lieu = {"@type": "Place", "name": e.lieu or (e.eglise.name if e.eglise_id else SITE)}
    if e.eglise_id and e.eglise.ville:
        lieu["address"] = {"@type": "PostalAddress", "addressLocality": e.eglise.ville, "addressCountry": "CI"}
    data = {
        "@context": "https://schema.org", "@type": "Event", "name": e.titre,
        "startDate": timezone.localtime(e.date_debut).isoformat(), "endDate": timezone.localtime(e.date_fin).isoformat(),
        "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
        "eventStatus": "https://schema.org/EventScheduled", "location": lieu,
        "description": _court(e.description, 500), "organizer": {"@type": "Organization", "name": SITE},
        "url": request.build_absolute_uri(f"/portail/evenements/{e.code}"),
    }
    if e.banner:
        data["image"] = [request.build_absolute_uri(e.banner.url)]
    return data


CONTRATS_SCHEMA = {"cdi": "FULL_TIME", "cdd": "TEMPORARY", "stage": "INTERN", "alternance": "INTERN",
                   "freelance": "CONTRACTOR", "interim": "TEMPORARY", "benevolat": "VOLUNTEER"}


def _offre_jsonld(request, o):
    data = {"@context": "https://schema.org", "@type": "JobPosting", "title": o.titre,
            "description": _court(o.description, 3000), "datePosted": timezone.localtime(o.publie_le).date().isoformat()
            if o.publie_le else None, "employmentType": CONTRATS_SCHEMA.get(o.type_contrat, "OTHER"),
            "hiringOrganization": {"@type": "Organization", "name": o.organisation},
            "jobLocation": {"@type": "Place", "address": {"@type": "PostalAddress", "addressLocality": o.localisation,
                                                           "addressCountry": "CI"}},
            "url": request.build_absolute_uri(f"/portail/emploi/{o.pk}")}
    if o.date_limite:
        data["validThrough"] = o.date_limite.isoformat()
    if o.teletravail:
        data["jobLocationType"] = "TELECOMMUTE"
    return data


def _media_jsonld(request, m):
    url = request.build_absolute_uri(f"/portail/mediatheque/{m.slug}")
    base = {"@context": "https://schema.org", "name": m.titre, "description": _court(m.description or m.titre, 500),
            "url": url, "inLanguage": "fr"}
    if m.date:
        base["uploadDate" if m.youtube_id else "datePublished"] = m.date.isoformat()
    if m.youtube_id:
        return {**base, "@type": "VideoObject",
                "thumbnailUrl": [f"https://i.ytimg.com/vi/{m.youtube_id}/hqdefault.jpg"],
                "embedUrl": f"https://www.youtube-nocookie.com/embed/{m.youtube_id}",
                "uploadDate": m.date.isoformat() if m.date else timezone.localtime(m.created_at).date().isoformat()}
    if m.type == "audio" and m.fichier:
        return {**base, "@type": "AudioObject", "contentUrl": request.build_absolute_uri(m.fichier.url)}
    return None


def meta_pour(request, chemin):
    morceaux = [m for m in chemin.strip("/").split("/") if m]
    tete = morceaux[0] if morceaux else ""
    maintenant = timezone.now()

    if not morceaux:
        evenements = evenements_publics().filter(date_fin__gte=maintenant).order_by("date_debut")[:10]
        pages = PagePortail.objects.filter(publiee=True)[:10]
        corps = format_html(
            "<h1>{}</h1><p>{}</p><h2>Prochains événements</h2>{}<h2>Découvrir</h2>{}"
            '<p><a href="/portail/assemblees">Trouver une assemblée</a> · <a href="/portail/formations">Formations</a>'
            ' · <a href="/portail/bible">Lire la Bible</a></p>',
            f"{SITE} — Alliance Connect", DESCRIPTION,
            _liens((f"/portail/evenements/{e.code}", e.titre, f" — {_date(e.date_debut)}") for e in evenements),
            _liens((f"/portail/decouvrir/{p.slug}", p.titre, "") for p in pages))
        return Meta(f"{SITE} — Portail communautaire", corps=corps)

    if tete == "evenements":
        if len(morceaux) == 1:
            evenements = evenements_publics().filter(date_fin__gte=maintenant).order_by("date_debut")[:50]
            return Meta("Événements", "Cultes, conférences et rencontres ouverts à tous dans les assemblées ABMCI.",
                        corps=format_html("<h1>Événements</h1>{}", _liens(
                            (f"/portail/evenements/{e.code}", e.titre, f" — {_date(e.date_debut)}") for e in evenements)))
        e = evenements_publics().filter(code=morceaux[1]).first()
        if not e or len(morceaux) > 2:
            return _introuvable()
        lieu = " · ".join(x for x in [e.lieu, e.eglise.name if e.eglise_id else ""] if x)
        description = _court(f"{_date(e.date_debut)} — {lieu}. {e.description}")
        return Meta(e.titre, description, image=request.build_absolute_uri(e.banner.url) if e.banner else None,
                    type_og="article", jsonld=_evenement_jsonld(request, e),
                    corps=format_html("<h1>{}</h1><p>{} — {}</p><p>{}</p>", e.titre, _date(e.date_debut), lieu,
                                      e.description))

    if tete == "assemblees":
        if len(morceaux) == 1:
            eglises = Eglise.objects.order_by("name")[:300]
            return Meta("Trouver une assemblée", "Toutes les assemblées ABMCI, sur la carte et par ville.",
                        corps=format_html("<h1>Assemblées</h1>{}", _liens(
                            (f"/portail/assemblees/{e.pk}", e.name or "Assemblée", f" — {e.ville}" if e.ville else "")
                            for e in eglises)))
        e = Eglise.objects.filter(pk=morceaux[1]).first() if morceaux[1].isdigit() else None
        if not e or len(morceaux) > 2:
            return _introuvable()
        description = " · ".join(x for x in [e.ville, f"Pasteur {e.pasteur}" if e.pasteur else ""] if x)
        return Meta(e.name or "Assemblée", description or DESCRIPTION,
                    corps=format_html("<h1>{}</h1><p>{}</p>", e.name or "Assemblée", description))

    if tete == "formations":
        if len(morceaux) == 1:
            formations = Formation.objects.filter(actif=True).order_by("nom")
            return Meta("Formations", "Parcours de formation de l'ABMCI : sessions ouvertes et inscriptions.",
                        corps=format_html("<h1>Formations</h1>{}", _liens(
                            (f"/portail/formations/{f.slug}", f.nom, "") for f in formations)))
        f = Formation.objects.filter(slug=morceaux[1], actif=True).first()
        if not f or len(morceaux) > 2:
            return _introuvable()
        return Meta(f.nom, _court(f.description) or DESCRIPTION,
                    corps=format_html("<h1>{}</h1><p>{}</p>", f.nom, f.description))

    if tete == "decouvrir":
        if len(morceaux) == 1:
            pages = PagePortail.objects.filter(publiee=True)
            return Meta("Découvrir l'ABMCI", corps=format_html("<h1>Découvrir</h1>{}", _liens(
                (f"/portail/decouvrir/{p.slug}", p.titre, "") for p in pages)))
        p = PagePortail.objects.filter(slug=morceaux[1], publiee=True).first()
        if not p or len(morceaux) > 2:
            return _introuvable()
        paragraphes = [b.strip() for b in (p.contenu or "").split("\n\n") if b.strip()]
        return Meta(p.titre, p.resume or _court(p.contenu), image=request.build_absolute_uri(p.image.url) if p.image else None,
                    type_og="article", corps=format_html("<h1>{}</h1>{}", p.titre, format_html_join(
                        "", "<{}>{}</{}>", ((("h2", b[3:], "h2") if b.startswith("## ") else ("p", b, "p"))
                                            for b in paragraphes))))

    if tete == "vision":  # lien de partage d'un thème de la Vision spirituelle (validé et commencé)
        from vision.services import periode, visibles
        t = visibles().filter(pk=int(morceaux[1])).first() if len(morceaux) == 2 and morceaux[1].isdigit() else None
        if not t:
            return _introuvable()
        etiquette = "Thème de l'année" if t.niveau == "annuel" else "Thème du mois"
        refs = " · ".join(t.references)
        image = t.visuel_web or t.visuel
        return Meta(t.titre, _court(f"{etiquette} · {periode(t)}. {refs}"),
                    image=request.build_absolute_uri(image.url) if image else None, type_og="article",
                    corps=format_html("<article><h1>{}</h1><p>{} · {}</p><p>{}</p></article>", t.titre, etiquette,
                                      periode(t), refs))

    if tete == "eglise":
        from connais_eglise import balisage
        from connais_eglise.api import module_actif
        from connais_eglise.models import Article, Rubrique
        if not module_actif():
            return _introuvable()
        rubriques = [r for r in Rubrique.objects.exclude(version_publiee=None).order_by("ordre", "pk")]
        if len(morceaux) == 1:
            return Meta("Connais ton Église", "Histoire, vision, doctrine, dirigeants, ministères et assemblées de "
                        "l'Alliance Biblique Missionnaire (ABMCI).",
                        corps=format_html("<h1>Connais ton Église</h1>{}", _liens(
                            (f"/portail/eglise/{r.version_publiee['code']}", r.version_publiee["titre"],
                             f" — {r.version_publiee['sous_titre']}" if r.version_publiee["sous_titre"] else "")
                            for r in rubriques)))
        r = next((x for x in rubriques if x.version_publiee["code"] == morceaux[1]), None)
        if not r or len(morceaux) > 2:
            return _introuvable()
        v = r.version_publiee
        articles = [a.version_publiee for a in Article.objects.filter(rubrique=r).exclude(version_publiee=None)
                    .order_by("ordre", "pk")]
        intro = balisage.texte_brut(v["introduction"])
        return Meta(v["titre"], _court(v["sous_titre"] + ". " + intro if v["sous_titre"] else intro),
                    image=request.build_absolute_uri(default_storage.url(v["image"])) if v["image"] else None,
                    type_og="article", corps=format_html("<h1>{}</h1><p>{}</p>{}", v["titre"], intro, format_html_join(
                        "", "<h2>{}</h2><p>{}</p>", ((a["titre"], balisage.texte_brut(a["contenu"])) for a in articles))))

    if tete == "bible":
        if len(morceaux) == 4 and morceaux[3].isdigit():
            version, livre, chapitre = morceaux[1], morceaux[2], int(morceaux[3])
            versets = list(BibleVerse.objects.filter(version__code=version, book=livre, chapter=chapitre)
                           .order_by("verse").values_list("verse", "text"))
            if not versets:
                return _introuvable()
            titre = f"{livre} {chapitre} ({version})"
            return Meta(titre, _court(" ".join(t for _, t in versets[:3])),
                        corps=format_html("<h1>{}</h1>{}", titre, format_html_join(
                            "", "<p><sup>{}</sup> {}</p>", versets)))
        if len(morceaux) == 1:
            return Meta("La Bible en ligne", "Lire la Bible gratuitement, livre par livre et chapitre par chapitre.",
                        corps=format_html("<h1>{}</h1>", "La Bible en ligne"))
        return Meta("La Bible en ligne", indexable=False)

    if tete == "mediatheque":
        from mediatheque.api import ouverte, publies
        if not ouverte():
            return _introuvable()
        if len(morceaux) == 1:
            contenus = publies().order_by("-date", "-created_at")[:60]
            return Meta("Médiathèque", "Prédications, enseignements, podcasts et documents de l'ABMCI.",
                        corps=format_html("<h1>Médiathèque</h1>{}", _liens(
                            (f"/portail/mediatheque/{m.slug}", m.titre, f" — {m.orateur}" if m.orateur else "")
                            for m in contenus)))
        m = publies().filter(slug=morceaux[1]).first()
        if not m or len(morceaux) > 2:
            return _introuvable()
        return Meta(m.titre, _court(" · ".join(x for x in [m.orateur, m.references, m.description] if x)),
                    image=f"https://i.ytimg.com/vi/{m.youtube_id}/hqdefault.jpg" if m.youtube_id else None,
                    type_og="video.other" if m.youtube_id else "article", jsonld=_media_jsonld(request, m),
                    corps=format_html("<h1>{}</h1><p>{}</p><p>{}</p><p>{}</p>", m.titre,
                                      " · ".join(x for x in [m.orateur, m.date.strftime("%d/%m/%Y") if m.date else ""] if x),
                                      m.references, m.description))

    if tete == "campagnes":
        from financement.api import avec_collecte, ouvert
        from financement.models import Campagne
        if not ouvert():
            return _introuvable()
        campagnes = avec_collecte(Campagne.objects.filter(publiee=True))
        if len(morceaux) == 1:
            return Meta("Soutenir un projet", "Campagnes de financement participatif de l'ABMCI : objectifs, progression, justificatifs.",
                        corps=format_html("<h1>Campagnes</h1>{}", _liens(
                            (f"/portail/campagnes/{c.slug}", c.titre, f" — {c.collecte or 0} / {c.objectif} {c.devise}")
                            for c in campagnes.order_by("-debut")[:50])))
        c = campagnes.filter(slug=morceaux[1]).first()
        if not c or len(morceaux) > 2:
            return _introuvable()
        return Meta(c.titre, c.resume or _court(c.description),
                    image=request.build_absolute_uri(c.image.url) if c.image else None, type_og="article",
                    corps=format_html("<h1>{}</h1><p>{}</p><p>Collecté : {} / {} {}</p><p>{}</p>", c.titre, c.resume,
                                      c.collecte or 0, c.objectif, c.devise, c.description))

    if tete == "emploi":
        from abmci.services.acces import ouvert_au_public
        from emploi.api import offres_publiees
        if not ouvert_au_public("emploi"):
            return _introuvable()
        if len(morceaux) == 1:
            return Meta("Alliance Emploi", "Offres d'emploi, stages et missions publiées par les membres et partenaires de l'ABMCI.",
                        corps=format_html("<h1>Alliance Emploi</h1>{}", _liens(
                            (f"/portail/emploi/{o.pk}", o.titre, f" — {o.organisation}, {o.localisation}")
                            for o in offres_publiees().order_by("-publie_le")[:60])))
        o = offres_publiees().filter(pk=int(morceaux[1]) if morceaux[1].isdigit() else 0).first()
        if not o or len(morceaux) > 2:
            return _introuvable()
        return Meta(f"{o.titre} — {o.organisation}", _court(f"{o.get_type_contrat_display()} · {o.localisation} · {o.description}"),
                    type_og="article", jsonld=_offre_jsonld(request, o),
                    corps=format_html("<h1>{}</h1><p>{} — {} — {}</p><p>{}</p>", o.titre, o.organisation,
                                      o.get_type_contrat_display(), o.localisation, o.description))

    if tete == "academy":
        from abmci.services.acces import ouvert_au_public
        from academy.api import publies
        if not ouvert_au_public("academy"):
            return _introuvable()
        if len(morceaux) == 1:
            return Meta("Alliance Academy", "Cours en ligne de l'ABMCI : vidéos, audios, documents, évaluations et certificats.",
                        corps=format_html("<h1>Alliance Academy</h1>{}", _liens(
                            (f"/portail/academy/{c.formation.slug}", c.formation.nom, f" — {c.resume}" if c.resume else "")
                            for c in publies()[:60])))
        c = publies().filter(formation__slug=morceaux[1]).first()
        if not c:
            return _introuvable()
        if len(morceaux) > 2:
            return Meta(c.formation.nom, indexable=False)
        return Meta(c.formation.nom, _court(c.resume or c.formation.description), type_og="article",
                    corps=format_html("<h1>{}</h1><p>{}</p><p>{}</p>", c.formation.nom, c.resume, c.formation.description))

    if tete == "annuaire":
        from abmci.services.acces import ouvert_au_public
        from business.api import verifiees
        if not ouvert_au_public("business"):
            return _introuvable()
        if len(morceaux) == 1:
            return Meta("Annuaire Alliance Business", "Entreprises, entrepreneurs, artisans et professionnels vérifiés du réseau ABMCI.",
                        corps=format_html("<h1>Annuaire Alliance Business</h1>{}", _liens(
                            (f"/portail/annuaire/{e.slug}", e.nom, f" — {e.ville}" if e.ville else "")
                            for e in verifiees().order_by("nom")[:100])))
        e = verifiees().filter(slug=morceaux[1]).first()
        if not e or len(morceaux) > 2:
            return _introuvable()
        return Meta(e.nom, _court(e.description or f"{e.get_type_display()} — {e.ville}"),
                    image=request.build_absolute_uri(e.logo.url) if e.logo else None, type_og="profile",
                    corps=format_html("<h1>{}</h1><p>{} — {}</p><p>{}</p>", e.nom, e.get_type_display(), e.ville,
                                      e.description))

    if tete == "predications" and len(morceaux) == 1:
        d = predications(ParametresPortail.courant(), limite=15)
        return Meta("Prédications", "Les dernières prédications et cultes de l'ABMCI en vidéo.",
                    corps=format_html("<h1>Prédications</h1>{}", _liens(
                        (f"https://www.youtube.com/watch?v={v['id']}", v["titre"], "") for v in d["videos"])))

    if tete == "i" and len(morceaux) == 2:
        inv = (Invitation.objects.select_related("auteur", "evenement").filter(jeton=morceaux[1], active=True).first())
        if not inv:
            return _introuvable()
        e = inv.evenement if inv.evenement_id and evenements_publics().filter(pk=inv.evenement_id).exists() else None
        titre = f"{prenom(inv.auteur)} vous invite" + (f" : {e.titre}" if e else f" à rejoindre l'{SITE}")
        description = inv.message or (f"{_date(e.date_debut)} — {e.lieu}" if e else DESCRIPTION)
        return Meta(titre, _court(description), indexable=False,
                    image=request.build_absolute_uri(e.banner.url) if e and e.banner else None,
                    corps=format_html("<h1>{}</h1><p>{}</p>", titre, description))

    if tete == "p":
        return _meta_publication(request, morceaux)

    if m := PRIVEES.match(chemin.strip("/")):
        return Meta(TITRES_PRIVES.get(m.group(1), "Mon espace"), indexable=False)
    return _introuvable()


def _meta_publication(request, morceaux):
    """Lien permanent d'une publication : aperçu riche seulement si l'auteur l'a rendue publique ; sinon un aperçu
    générique, sans auteur ni contenu (réservée aux membres). Jamais indexé par les moteurs de recherche."""
    from communaute import apercus
    from communaute.api import publications_publiques, reseau_ouvert
    pk = morceaux[1] if len(morceaux) == 2 and morceaux[1].isdigit() else None
    p = (publications_publiques().select_related("auteur", "origine__auteur").prefetch_related("images")
         .filter(pk=pk).first() if pk and reseau_ouvert() else None)
    if p is None:
        return Meta("Publication de la communauté", "Connectez-vous à Alliance Connect pour voir cette publication.",
                    indexable=False, corps=format_html("<h1>{}</h1><p>{}</p>", "Publication réservée aux membres",
                                                       "Connectez-vous à Alliance Connect pour la voir."))
    nom = (p.auteur.get_full_name() or p.auteur.username).strip()
    source = p.origine if p.republication and p.origine_id and publications_publiques().filter(pk=p.origine_id).exists() else None
    texte = p.texte or (source.texte if source else "")
    image = None
    for pub in (p, source):
        if pub is None or image:
            continue
        premiere = pub.images.first()
        if premiere:
            image = request.build_absolute_uri(premiere.image.url)
        else:
            liens = apercus.apercus_pour([pub.texte])[pub.texte]
            image = next((l["image"] for l in liens if l.get("image")), None)
    titre = f"{nom} sur Alliance Connect" + (" (republication)" if p.republication else "")
    return Meta(titre, _court(texte, 200) or DESCRIPTION, image=image, type_og="article", indexable=False,
                corps=format_html("<article><h1>{}</h1><p>{}</p></article>", titre, texte))


def _tete(request, chemin, meta):
    canonique = request.build_absolute_uri("/portail/" + chemin.strip("/"))
    image = meta.image or request.build_absolute_uri("/portail/icons/og-image.png")
    titre = meta.titre if meta.titre.startswith(SITE) else f"{meta.titre} · {SITE}"
    lignes = [
        format_html("<title>{}</title>", titre),
        format_html('<meta name="description" content="{}" />', meta.description),
        format_html('<meta name="robots" content="{}" />', "index, follow" if meta.indexable else "noindex, nofollow"),
        format_html('<meta property="og:site_name" content="{}" />', f"{SITE} — Alliance Connect"),
        format_html('<meta property="og:locale" content="{}" />', "fr_FR"),
        format_html('<meta property="og:type" content="{}" />', meta.type_og),
        format_html('<meta property="og:title" content="{}" />', meta.titre),
        format_html('<meta property="og:description" content="{}" />', meta.description),
        format_html('<meta property="og:url" content="{}" />', canonique),
        format_html('<meta property="og:image" content="{}" />', image),
        format_html('<meta name="twitter:card" content="{}" />', "summary_large_image"),
    ]
    if meta.indexable:
        lignes.append(format_html('<link rel="canonical" href="{}" />', canonique))
    if meta.jsonld:
        # « < » échappé : le JSON ne peut pas refermer la balise <script>
        brut = json.dumps(meta.jsonld, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
        lignes.append(f'<script type="application/ld+json">{brut}</script>')
    return "\n    ".join(str(x) for x in lignes)


def _ferme():
    """Portail désactivé (feature flag « portail ») : rien n'est exposé, rien n'est indexé."""
    resp = HttpResponse("<!doctype html><html lang=\"fr\"><head><meta charset=\"utf-8\">"
                        "<meta name=\"robots\" content=\"noindex, nofollow\"><title>ABMCI</title></head>"
                        "<body><p>Le portail communautaire ouvrira prochainement.</p></body></html>",
                        status=404, content_type="text/html; charset=utf-8")
    resp["X-Robots-Tag"] = "noindex, nofollow"
    add_never_cache_headers(resp)
    return resp


def portail_spa(request, path=""):
    dist = _dist()
    if path:
        fichier = (dist / path).resolve()
        if dist not in fichier.parents:
            raise Http404()
        if fichier.is_file():
            ctype, _ = mimetypes.guess_type(str(fichier))
            if fichier.suffix == ".webmanifest":
                ctype = "application/manifest+json"
            resp = FileResponse(open(fichier, "rb"), content_type=ctype or "application/octet-stream")
            if "/assets/" in f"/{path}":
                resp["Cache-Control"] = "public, max-age=31536000, immutable"
            elif fichier.name in ("sw.js", "registerSW.js", "manifest.webmanifest", "index.html"):
                add_never_cache_headers(resp)  # coquille du service worker : version à jour sans délai
            if fichier.name == "index.html":
                resp["X-Robots-Tag"] = "noindex"
            return resp
        if "." in Path(path).name:
            raise Http404()
    apercu = False
    if not portail_ouvert():
        if not apercu_autorise(request.user):
            return _ferme()
        apercu = True
    index = dist / "index.html"
    if not index.is_file():
        return HttpResponse("Portail non construit : lancer « npm run build » dans portail-web/.",
                            status=503, content_type="text/plain; charset=utf-8")
    meta = meta_pour(request, path)
    if apercu:
        meta.indexable = False
    html = index.read_text(encoding="utf-8")
    debut, fin = html.find(DEBUT_TETE), html.find(FIN_TETE)
    if debut != -1 and fin != -1:
        html = html[:debut] + _tete(request, path, meta) + html[fin + len(FIN_TETE):]
    if meta.corps:
        html = html.replace(PRERENDU, f'<main class="prerendu">{meta.corps}</main>', 1)
    resp = HttpResponse(html, status=meta.statut, content_type="text/html; charset=utf-8")
    resp["Content-Security-Policy"] = csp(request)
    resp["X-Frame-Options"] = "DENY"
    resp["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if not meta.indexable:
        resp["X-Robots-Tag"] = "noindex, nofollow"
    if meta.indexable and meta.statut == 200 and not apercu and not request.user.is_authenticated:
        patch_cache_control(resp, public=True, max_age=120)
    else:
        add_never_cache_headers(resp)
    return resp


# Pages légales déclarées sur Google Play (règles de confidentialité, normes de sécurité des enfants) : toujours
# lisibles par les robots, sinon l'examen automatique de Google ne peut pas relire leur version à jour.
PAGES_LEGALES = ("/fidele/politique/", "/fidele/safety-policy/")


def robots_txt(request):
    legales = [f"Allow: {chemin}" for chemin in PAGES_LEGALES]
    lignes = ["User-agent: *", *legales, "Disallow: /"]
    if portail_ouvert():
        lignes = ["User-agent: *", "Allow: /portail/", "Allow: /media/event/banner/", "Allow: /media/portail/", *legales,
                  "Disallow: /portail/espace", "Disallow: /portail/connexion", "Disallow: /portail/inscription", "Disallow: /portail/projection",
                  "Disallow: /portail/mot-de-passe-oublie", "Disallow: /portail/i/",
                  "Disallow: /", "", f"Sitemap: {request.build_absolute_uri('/portail/sitemap.xml')}"]
    resp = HttpResponse("\n".join(lignes) + "\n", content_type="text/plain; charset=utf-8")
    patch_cache_control(resp, public=True, max_age=3600)
    return resp


def sitemap_xml(request):
    if not portail_ouvert():
        raise Http404()
    base = request.build_absolute_uri("/portail/")
    rubriques = ("evenements", "assemblees", "formations", "predications", "decouvrir", "bible")
    urls = [(base, None)] + [(f"{base}{p}", None) for p in rubriques]
    urls += [(f"{base}evenements/{code}", None) for code in
             evenements_publics().filter(date_fin__gte=timezone.now()).order_by("date_debut")
             .values_list("code", flat=True)[:2000]]
    urls += [(f"{base}assemblees/{pk}", None) for pk in Eglise.objects.order_by("pk").values_list("pk", flat=True)]
    urls += [(f"{base}formations/{slug}", None) for slug in
             Formation.objects.filter(actif=True).values_list("slug", flat=True)]
    from financement.api import ouvert as financement_ouvert
    from financement.models import Campagne
    if financement_ouvert():
        urls.append((f"{base}campagnes", None))
        urls += [(f"{base}campagnes/{slug}", None) for slug in Campagne.objects.filter(publiee=True).values_list("slug", flat=True)]
    from connais_eglise.api import module_actif as eglise_active
    if eglise_active():
        from connais_eglise.models import Rubrique
        urls.append((f"{base}eglise", None))
        urls += [(f"{base}eglise/{r.version_publiee['code']}", None)
                 for r in Rubrique.objects.exclude(version_publiee=None).order_by("ordre")]
    from abmci.services.acces import ouvert_au_public
    if ouvert_au_public("emploi"):
        from emploi.api import offres_publiees
        urls.append((f"{base}emploi", None))
        urls += [(f"{base}emploi/{pk}", maj.date()) for pk, maj in offres_publiees().values_list("pk", "updated_at")[:2000]]
    if ouvert_au_public("academy"):
        from academy.api import publies as cours_publies
        urls.append((f"{base}academy", None))
        urls += [(f"{base}academy/{slug}", None) for slug in cours_publies().values_list("formation__slug", flat=True)[:500]]
    if ouvert_au_public("business"):
        from business.api import verifiees
        urls.append((f"{base}annuaire", None))
        urls += [(f"{base}annuaire/{slug}", maj.date()) for slug, maj in verifiees().values_list("slug", "updated_at")[:2000]]
    from mediatheque.api import ouverte, publies
    if ouverte():
        urls.append((f"{base}mediatheque", None))
        urls += [(f"{base}mediatheque/{slug}", maj.date()) for slug, maj in
                 publies().values_list("slug", "updated_at")[:2000]]
    urls += [(f"{base}decouvrir/{slug}", maj.date()) for slug, maj in
             PagePortail.objects.filter(publiee=True).values_list("slug", "updated_at")]
    corps = "".join(
        f"<url><loc>{escape(u)}</loc>" + (f"<lastmod>{d.isoformat()[:10]}</lastmod>" if d else "") + "</url>"
        for u, d in urls)
    resp = HttpResponse('<?xml version="1.0" encoding="UTF-8"?>'
                        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{corps}</urlset>',
                        content_type="application/xml; charset=utf-8")
    patch_cache_control(resp, public=True, max_age=3600)
    return resp


def assetlinks_json(request):
    """Digital Asset Links : rend vérifiables les liens https de l'application Android (android:autoVerify), ex.
    /app/reset-password et /donations/thanks. Empreinte(s) SHA-256 du certificat de signature Play (Play Console →
    Intégrité de l'application) dans ANDROID_CERT_SHA256, séparées par des virgules. Sans empreinte : 404."""
    empreintes = [e.strip().upper() for e in getattr(settings, "ANDROID_CERT_SHA256", "").split(",") if e.strip()]
    if not empreintes:
        raise Http404
    corps = [{"relation": ["delegate_permission/common.handle_all_urls"],
              "target": {"namespace": "android_app", "package_name": settings.ANDROID_PACKAGE_NAME,
                         "sha256_cert_fingerprints": empreintes}}]
    resp = HttpResponse(json.dumps(corps), content_type="application/json")
    patch_cache_control(resp, public=True, max_age=3600)
    return resp

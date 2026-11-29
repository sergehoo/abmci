"""Aperçus de liens du fil d'actualité : détection des URL dans le texte, classement (YouTube, Shorts, TikTok,
Facebook, Instagram, vidéo, audio, image, PDF, page web), récupération asynchrone des métadonnées (oEmbed, Open Graph)
et cache en base (`ApercuLien`).

Protection contre la falsification de requêtes côté serveur (SSRF) :
- http ou https seulement, ports 80/443, aucun identifiant dans l'URL ;
- toutes les adresses résolues doivent être publiques (ni privées, ni locales, ni réservées, ni lien local,
  ni multicast, ni partagées opérateur) : `localhost`, les noms Docker internes, 169.254.169.254… sont refusés ;
- connexion épinglée sur l'adresse vérifiée (aucune seconde résolution DNS : pas de « DNS rebinding »), SNI et
  certificat vérifiés sur le nom d'hôte ;
- 3 redirections au plus, chacune revérifiée ; 512 Ko lus au plus ; délais courts ; aucun cookie transmis.
"""
from __future__ import annotations

import hashlib
import html
import http.client
import ipaddress
import json
import re
import socket
import ssl
from dataclasses import dataclass, field
from datetime import timedelta
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from django.utils import timezone

MAX_LIENS = 3  # aperçus par publication
MAX_OCTETS = 512 * 1024
MAX_OCTETS_YOUTUBE = 1536 * 1024  # page de la vidéo : durée dans les microdonnées
DELAI = 5
MAX_REDIRECTIONS = 3
AGENT = "Mozilla/5.0 (compatible; AllianceConnectApercu/1.0; +https://administration.abmci.com)"
FRAICHEUR = timedelta(days=7)
REESSAI = timedelta(hours=6)
MAX_ESSAIS = 5

# URL dans un texte libre (« www. » accepté) ; la ponctuation finale est retirée ensuite
_URL = re.compile(r"(?i)\b((?:https?://|www\.)[^\s<>\"'«»]+)")
_PONCTUATION = ".,;:!?…»)]}'\""
_SUIVI = {"si", "fbclid", "gclid", "igshid", "igsh", "mc_cid", "mc_eid", "feature", "pp", "ref_src", "_r", "is_from_webapp",
          "sender_device"}
_YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_EXTENSIONS = {
    "video": (".mp4", ".m4v", ".webm", ".mov"),
    "audio": (".mp3", ".m4a", ".aac", ".ogg", ".oga", ".wav", ".opus"),
    "image": (".jpg", ".jpeg", ".png", ".webp", ".gif"),
    "pdf": (".pdf",),
}


class LienRefuse(Exception):
    """URL non autorisée (schéma, port, adresse non publique, trop de redirections…)."""


# ------------------------------------------------------------------------------------------------ détection
def extraire_urls(texte, limite=MAX_LIENS):
    """URL distinctes du texte, dans l'ordre, normalisées (au plus `limite`)."""
    vues, liste = set(), []
    for brute in _URL.findall(texte or ""):
        url = _nettoyer(brute)
        try:
            n = normaliser(url)
        except LienRefuse:
            continue
        if n not in vues:
            vues.add(n)
            liste.append(n)
            if len(liste) >= limite:
                break
    return liste


def _nettoyer(brute):
    """Retire la ponctuation finale, sauf une parenthèse fermante appariée (liens Wikipédia…)."""
    url = brute
    while url and url[-1] in _PONCTUATION:
        if url[-1] == ")" and url.count("(") >= url.count(")"):
            break
        url = url[:-1]
    return url


def normaliser(url):
    """Forme canonique : https:// ajouté devant « www. », schéma et hôte en minuscules, hôte IDNA, fragment et
    paramètres de pistage retirés (dont « si » des liens de partage YouTube)."""
    url = (url or "").strip()
    if url.lower().startswith("www."):
        url = "https://" + url
    p = urlsplit(url)
    if p.scheme.lower() not in ("http", "https") or not p.hostname:
        raise LienRefuse("Lien non pris en charge.")
    if p.username or p.password:
        raise LienRefuse("Lien non pris en charge.")
    try:
        hote = p.hostname.encode("idna").decode("ascii").lower()
    except UnicodeError as e:
        raise LienRefuse("Nom de domaine invalide.") from e
    try:
        port = p.port
    except ValueError as e:
        raise LienRefuse("Port invalide.") from e
    netloc = hote if port in (None, 80, 443) else f"{hote}:{port}"
    requete = urlencode([(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                         if k.lower() not in _SUIVI and not k.lower().startswith("utm_")])
    chemin = p.path or "/"
    return urlunsplit((p.scheme.lower(), netloc, chemin, requete, ""))


def cle(url):
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------------------------------------ classement
def youtube(url):
    """(identifiant, vertical, départ en secondes) d'une URL YouTube, sinon None."""
    p = urlsplit(url)
    hote = (p.hostname or "").removeprefix("www.").removeprefix("m.").removeprefix("music.")
    segments = [s for s in p.path.split("/") if s]
    q = dict(parse_qsl(p.query))
    ident, vertical = None, False
    if hote == "youtu.be" and segments:
        ident = segments[0]
    elif hote in ("youtube.com", "youtube-nocookie.com"):
        if segments[:1] == ["watch"]:
            ident = q.get("v")
        elif len(segments) >= 2 and segments[0] in ("shorts", "embed", "live", "v", "e"):
            ident, vertical = segments[1], segments[0] == "shorts"
    if not ident or not _YOUTUBE_ID.match(ident):
        return None
    depart = q.get("t") or q.get("start") or ""
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?", depart)
    secondes = (int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)) if m and depart else 0
    return ident, vertical, secondes


def classer(url):
    """Type et informations connues sans réseau (affichage immédiat, avant la récupération)."""
    p = urlsplit(url)
    hote = (p.hostname or "").removeprefix("www.")
    base = {"url": url, "site": hote, "fournisseur": hote, "type": "page", "video_id": None, "vertical": False,
            "image": None, "media_url": None, "depart": 0}
    yt = youtube(url)
    if yt:
        ident, vertical, depart = yt
        return base | {"type": "youtube", "fournisseur": "YouTube", "video_id": ident, "vertical": vertical, "depart": depart,
                       "image": f"https://i.ytimg.com/vi/{ident}/hqdefault.jpg"}
    if hote.endswith("tiktok.com"):
        return base | {"type": "tiktok", "fournisseur": "TikTok", "vertical": True}
    if hote.endswith("facebook.com") or hote == "fb.watch" or hote == "fb.com":
        return base | {"type": "facebook", "fournisseur": "Facebook"}
    if hote.endswith("instagram.com"):
        return base | {"type": "instagram", "fournisseur": "Instagram"}
    chemin = p.path.lower()
    for type_, extensions in _EXTENSIONS.items():
        if chemin.endswith(extensions):
            return base | {"type": type_, "media_url": url, "image": url if type_ == "image" else None}
    return base


# ------------------------------------------------------------------------------------------------ réseau sûr
def adresse_publique(ip):
    a = ipaddress.ip_address(ip)
    if isinstance(a, ipaddress.IPv6Address) and a.ipv4_mapped:
        a = a.ipv4_mapped
    return a.is_global and not (a.is_private or a.is_loopback or a.is_link_local or a.is_multicast or a.is_reserved
                                or a.is_unspecified)


def resoudre(hote, port):
    """Adresses de l'hôte ; refus si l'une d'elles n'est pas publique (un nom mixte est suspect)."""
    try:
        infos = socket.getaddrinfo(hote, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise LienRefuse("Nom de domaine introuvable.") from e
    adresses = list(dict.fromkeys(i[4][0] for i in infos))
    if not adresses or not all(adresse_publique(a) for a in adresses):
        raise LienRefuse("Adresse non publique refusée.")
    # IPv4 d'abord (réseaux IPv6 incomplets)
    return sorted(adresses, key=lambda a: ":" in a)


class _HTTPSEpingle(http.client.HTTPSConnection):
    """Connexion HTTPS vers une adresse déjà vérifiée, SNI et certificat contrôlés sur le nom d'hôte."""

    def __init__(self, ip, port, nom, timeout, context):
        super().__init__(ip, port, timeout=timeout, context=context)
        self._nom = nom

    def connect(self):
        sock = socket.create_connection((self.host, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self._nom)


@dataclass
class Reponse:
    url: str
    statut: int
    mime: str = ""
    taille: int | None = None
    corps: bytes = b""
    entetes: dict = field(default_factory=dict)

    def texte(self):
        charset = "utf-8"
        m = re.search(r"charset=([\w-]+)", self.entetes.get("content-type", ""), re.I)
        if m:
            charset = m.group(1)
        else:
            m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", self.corps[:4096], re.I)
            if m:
                charset = m.group(1).decode("ascii", "ignore")
        try:
            return self.corps.decode(charset, errors="replace")
        except LookupError:
            return self.corps.decode("utf-8", errors="replace")


def recuperer(url, *, max_octets=MAX_OCTETS, lire=True, accept="text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
              connecteur=None):
    """GET sûr (voir l'en-tête du module). `lire=False` : en-têtes seulement (fichier média)."""
    courante = url
    for _ in range(MAX_REDIRECTIONS + 1):
        p = urlsplit(courante)
        if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
            raise LienRefuse("Lien non pris en charge.")
        securise = p.scheme == "https"
        port = p.port or (443 if securise else 80)
        if port not in (80, 443):
            raise LienRefuse("Port non autorisé.")
        hote = p.hostname.encode("idna").decode("ascii")
        ip = resoudre(hote, port)[0]
        if connecteur:
            conn = connecteur(ip, port, hote, securise)
        elif securise:
            conn = _HTTPSEpingle(ip, port, hote, DELAI, ssl.create_default_context())
        else:
            conn = http.client.HTTPConnection(ip, port, timeout=DELAI)
        chemin = (p.path or "/") + (f"?{p.query}" if p.query else "")
        try:
            conn.request("GET", chemin, headers={
                "Host": hote if port in (80, 443) else f"{hote}:{port}", "User-Agent": AGENT, "Accept": accept,
                "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.6", "Accept-Encoding": "identity"})
            r = conn.getresponse()
            entetes = {k.lower(): v for k, v in r.getheaders()}
            if r.status in (301, 302, 303, 307, 308) and entetes.get("location"):
                courante = urljoin(courante, entetes["location"])
                continue
            mime = entetes.get("content-type", "").split(";")[0].strip().lower()
            taille = int(entetes["content-length"]) if entetes.get("content-length", "").isdigit() else None
            corps = r.read(max_octets) if lire and r.status == 200 else b""
            return Reponse(url=courante, statut=r.status, mime=mime, taille=taille, corps=corps, entetes=entetes)
        except (OSError, http.client.HTTPException, ssl.SSLError) as e:
            raise LienRefuse(f"Site injoignable ({e.__class__.__name__}).") from e
        finally:
            conn.close()
    raise LienRefuse("Trop de redirections.")


# ------------------------------------------------------------------------------------------------ analyse
class _Meta(HTMLParser):
    """Balises Open Graph / Twitter / description et <title> de l'en-tête HTML."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.titre, self._dans_titre, self.fini = {}, "", False, False

    def handle_starttag(self, tag, attrs):
        if self.fini:
            return
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "meta":
            nom = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if nom and "content" in a and nom not in self.meta:
                self.meta[nom] = a["content"].strip()
        elif tag == "title":
            self._dans_titre = True
        elif tag == "body":
            self.fini = True

    def handle_endtag(self, tag):
        if tag == "title":
            self._dans_titre = False
        elif tag == "head":
            self.fini = True

    def handle_data(self, data):
        if self._dans_titre and len(self.titre) < 300:
            self.titre += data


def analyser_html(texte, base_url):
    m = _Meta()
    try:
        m.feed(texte[:MAX_OCTETS])
    except Exception:  # HTML invalide : on garde ce qui a été lu
        pass
    g = m.meta.get

    def absolue(u):
        u = (u or "").strip()
        if not u:
            return None
        u = urljoin(base_url, u)
        return u if u.startswith(("http://", "https://")) and len(u) <= 2000 else None

    return {
        "titre": _court(g("og:title") or g("twitter:title") or html.unescape(m.titre).strip(), 300),
        "description": _court(g("og:description") or g("twitter:description") or g("description"), 500),
        "image": absolue(g("og:image:secure_url") or g("og:image") or g("twitter:image") or g("twitter:image:src")),
        "site": _court(g("og:site_name"), 120),
        "video": absolue(g("og:video:secure_url") or g("og:video:url") or g("og:video")),
        "duree": duree_iso(g("duration")) or (int(g("video:duration")) if (g("video:duration") or "").isdigit() else None),
    }


def _court(texte, n):
    t = " ".join((texte or "").split())
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def duree_iso(valeur):
    """PT1H2M3S → 3723 (microdonnée « duration » des pages vidéo)."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", (valeur or "").strip())
    if not m or not any(m.groups()):
        return None
    j, h, mi, s = (int(x or 0) for x in m.groups())
    return j * 86400 + h * 3600 + mi * 60 + s


def _oembed(point, url, **kw):
    r = recuperer(f"{point}?{urlencode({'url': url, 'format': 'json'})}", accept="application/json", **kw)
    if r.statut != 200:
        return r.statut, {}
    try:
        return 200, json.loads(r.texte())
    except ValueError:
        return 200, {}


# ------------------------------------------------------------------------------------------------ construction
def construire(url, **kw):
    """Aperçu complet d'une URL normalisée (réseau). Lève LienRefuse si le lien est inaccessible ou interdit."""
    a = classer(url)
    a.update({"titre": "", "description": "", "auteur": "", "duree": None, "integrable": False, "mime": "", "taille": None})
    if a["type"] == "youtube":
        ident = a["video_id"]
        statut, o = _oembed("https://www.youtube.com/oembed", f"https://www.youtube.com/watch?v={ident}", **kw)
        if statut == 404:
            raise LienRefuse("Vidéo YouTube indisponible.")
        a.update(titre=_court(o.get("title"), 300), auteur=_court(o.get("author_name"), 120),
                 integrable=statut == 200, image=o.get("thumbnail_url") or a["image"])
        try:  # durée : microdonnée de la page (meilleur effort ; la page de consentement ne la porte pas)
            page = recuperer(f"https://www.youtube.com/watch?v={ident}", max_octets=MAX_OCTETS_YOUTUBE, **kw)
            texte = page.texte()
            m = re.search(r'itemprop="duration" content="([^"]+)"', texte)
            a["duree"] = duree_iso(m.group(1)) if m else None
            if a["duree"] is None:
                m = re.search(r'"lengthSeconds":"(\d+)"', texte)
                a["duree"] = int(m.group(1)) if m else None
        except LienRefuse:
            pass
        return a
    if a["type"] == "tiktok":
        statut, o = _oembed("https://www.tiktok.com/oembed", url, **kw)
        if statut == 200 and o:
            a.update(titre=_court(o.get("title"), 300), auteur=_court(o.get("author_name"), 120),
                     image=o.get("thumbnail_url"), integrable=False)
            return a
    r = recuperer(url, **kw) if a["type"] not in ("video", "audio", "pdf") else recuperer(url, lire=False, **kw)
    if r.statut >= 400:
        raise LienRefuse(f"Page inaccessible ({r.statut}).")
    a["url_finale"] = r.url
    a.update(mime=r.mime, taille=r.taille)
    # Le type réel prime sur l'extension (un .php peut servir un PDF, un lien court une vidéo)
    for prefixe, type_ in (("video/", "video"), ("audio/", "audio"), ("image/", "image")):
        if r.mime.startswith(prefixe):
            return a | {"type": type_, "media_url": r.url, "image": r.url if type_ == "image" else None,
                        "titre": a["titre"] or urlsplit(r.url).path.rsplit("/", 1)[-1][:300]}
    if r.mime == "application/pdf":
        return a | {"type": "pdf", "media_url": r.url, "titre": urlsplit(r.url).path.rsplit("/", 1)[-1][:300] or "Document PDF"}
    if a["type"] in ("video", "audio", "pdf", "image"):
        return a | {"type": "page", "media_url": None}  # extension trompeuse : simple page
    m = analyser_html(r.texte(), r.url)
    a.update(titre=m["titre"], description=m["description"], image=m["image"], duree=m["duree"])
    if m["site"]:
        a["site"] = m["site"]
    return a


def depuis_modele(o):
    """Aperçu publié par l'API (modèle `ApercuLien`)."""
    return {
        "url": o.url, "type": o.type, "statut": o.statut, "titre": o.titre, "description": o.description,
        "image": o.image or None, "site": o.site, "fournisseur": o.fournisseur, "auteur": o.auteur,
        "duree": o.duree, "video_id": o.video_id or None, "vertical": o.vertical, "integrable": o.integrable,
        "media_url": o.media_url or None, "mime": o.mime, "taille": o.taille, "depart": o.depart,
    }


def provisoire(url, statut="en_attente"):
    """Aperçu immédiat (sans réseau) en attendant la récupération : YouTube déjà jouable, autres liens cliquables."""
    a = classer(url)
    return {"url": url, "type": a["type"], "statut": statut, "titre": "", "description": "", "image": a["image"],
            "site": a["site"], "fournisseur": a["fournisseur"], "auteur": "", "duree": None, "video_id": a["video_id"],
            "vertical": a["vertical"], "integrable": a["type"] == "youtube", "media_url": a["media_url"], "mime": "",
            "taille": None, "depart": a["depart"]}


def enregistrer(o, apercu):
    """Met à jour le modèle depuis un aperçu construit."""
    for champ, n in (("titre", 300), ("description", 500), ("site", 120), ("fournisseur", 60), ("auteur", 120), ("mime", 100)):
        setattr(o, champ, (apercu.get(champ) or "")[:n])
    o.type = apercu["type"]
    o.image = (apercu.get("image") or "")[:2000]
    o.media_url = (apercu.get("media_url") or "")[:2000]
    o.video_id = apercu.get("video_id") or ""
    o.vertical = bool(apercu.get("vertical"))
    o.integrable = bool(apercu.get("integrable"))
    o.duree = apercu.get("duree")
    o.taille = apercu.get("taille")
    o.depart = apercu.get("depart") or 0
    o.statut, o.erreur, o.recupere_le = "ok", "", timezone.now()


def actualiser(cle_, **kw):
    """Récupère (ou rafraîchit) un aperçu en cache ; les échecs sont mémorisés et retentés plus tard."""
    from .models import ApercuLien
    o = ApercuLien.objects.filter(cle=cle_).first()
    if o is None:
        return None
    try:
        enregistrer(o, construire(o.url, **kw))
    except LienRefuse as e:
        o.statut, o.erreur, o.recupere_le = "erreur", str(e)[:200], timezone.now()
    except Exception as e:  # noqa: BLE001 — un site mal formé ne doit jamais casser la tâche
        o.statut, o.erreur, o.recupere_le = "erreur", f"Erreur inattendue ({e.__class__.__name__})."[:200], timezone.now()
    o.essais += 1
    o.save()
    return o


def a_rafraichir(o, maintenant=None):
    maintenant = maintenant or timezone.now()
    if o.statut == "en_attente":
        return o.recupere_le is None or maintenant - o.recupere_le > REESSAI
    if o.statut == "erreur":
        return o.essais < MAX_ESSAIS and (o.recupere_le is None or maintenant - o.recupere_le > REESSAI)
    return o.recupere_le is None or maintenant - o.recupere_le > FRAICHEUR


def apercus_pour(textes):
    """{texte: [aperçus]} pour une page du fil, en une requête ; crée les aperçus manquants et planifie leur
    récupération (asynchrone, après validation de la transaction)."""
    from django.db import transaction

    from .models import ApercuLien
    from .tasks import recuperer_apercu
    urls_par_texte = {t: extraire_urls(t) for t in textes}
    toutes = {u for us in urls_par_texte.values() for u in us}
    if not toutes:
        return {t: [] for t in textes}
    cles = {u: cle(u) for u in toutes}
    connus = {o.cle: o for o in ApercuLien.objects.filter(cle__in=cles.values())}
    manquants = [ApercuLien(cle=k, url=u, type=classer(u)["type"]) for u, k in cles.items() if k not in connus]
    if manquants:
        ApercuLien.objects.bulk_create(manquants, ignore_conflicts=True)
    maintenant = timezone.now()
    a_planifier = [k for k in cles.values() if k not in connus or a_rafraichir(connus[k], maintenant)][:10]
    if a_planifier:
        # Marque la tentative pour ne pas replanifier à chaque affichage pendant la récupération
        ApercuLien.objects.filter(cle__in=a_planifier, statut="en_attente").update(recupere_le=maintenant)
        transaction.on_commit(lambda: [recuperer_apercu.delay(k) for k in a_planifier])
    resultat = {}
    for t, us in urls_par_texte.items():
        liste = []
        for u in us:
            o = connus.get(cles[u])
            if o is not None and o.statut == "ok":
                liste.append(depuis_modele(o))
            elif o is not None and o.statut == "erreur":
                liste.append(provisoire(u, "erreur"))
            else:
                liste.append(provisoire(u))
        resultat[t] = liste
    return resultat

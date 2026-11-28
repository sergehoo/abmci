"""Texte enrichi des contenus institutionnels — format restreint, jamais interprété comme du HTML.

Syntaxe (saisie par l'éditeur de la console) :
  ## Intertitre            ### Sous-intertitre
  - élément de liste       1. élément numéroté          > citation
  **gras**  *italique*     [texte du lien](https://abmci.com/…)
  ![légende](media:12)     (image ou vidéo de la galerie, seule sur sa ligne)
Une ligne vide sépare les paragraphes. Les références bibliques (« Jean 3:16 ») sont détectées automatiquement.

Le serveur nettoie le texte à l'enregistrement (balises HTML, caractères de contrôle, liens hors liste blanche,
publicités parasites) puis le convertit en blocs JSON que l'application, le portail et l'aperçu de la console
affichent nœud par nœud : aucun client n'injecte de HTML."""
import html
import re
from html.parser import HTMLParser
from urllib.parse import urlparse

from django.conf import settings

from .references import trouver as trouver_references

DOMAINES_AUTORISES = ("abmci.com", "alexandreamazou.com", "youtube.com", "youtu.be", "facebook.com",
                      "instagram.com", "wa.me", "whatsapp.com")
# Publicités injectées constatées sur le site officiel (site compromis) et motifs courants de spam
MOTS_SPAM = ("replica", "rolex", "watches", "casino", "viagra", "cialis", "escort", "porn", "betting", "loan",
             "crypto-trading", "high-endrolex", "watchesbuy")
LONGUEUR_MAX = 60_000


def domaines():
    return tuple(getattr(settings, "CONNAIS_EGLISE_DOMAINES", DOMAINES_AUTORISES))


def lien_autorise(url):
    try:
        u = urlparse((url or "").strip())
    except ValueError:
        return False
    if u.scheme == "mailto":
        return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", u.path or "", re.IGNORECASE))
    if u.scheme == "tel":
        return bool(re.fullmatch(r"\+?[0-9 .()-]{6,20}", u.path or ""))
    hote = (u.hostname or "").lower()
    return u.scheme == "https" and any(hote == d or hote.endswith("." + d) for d in domaines())


def est_spam(texte):
    t = (texte or "").lower()
    return any(m in t for m in MOTS_SPAM)


_URL_NUE = re.compile(r"https?://[^\s<>()\[\]]+", re.IGNORECASE)
_LIEN = re.compile(r"\[([^\]\n]{1,300})\]\(([^)\s]{1,500})\)")
_BALISE = re.compile(r"<[^>]{0,2000}>")
_CONTROLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f​-‏‪-‮⁦-⁩]")


def nettoyer(texte):
    """Texte enrichi sûr : sans HTML, sans caractères de contrôle ni texte bidirectionnel trompeur, sans liens
    hors liste blanche (le texte du lien est conservé), sans ligne publicitaire, longueur bornée."""
    t = _CONTROLE.sub("", (texte or "").replace("\r\n", "\n").replace("\r", "\n"))
    t = _BALISE.sub("", t)
    t = html.unescape(t)
    t = _BALISE.sub("", t)  # balises encodées (&lt;script&gt;) révélées par unescape

    def lien(m):
        libelle_lien, url = m.group(1), m.group(2)
        if url.startswith("media:") and url[6:].isdigit():
            return m.group(0)
        if lien_autorise(url) and not est_spam(libelle_lien + url):
            return m.group(0)
        return "" if est_spam(libelle_lien + url) or _URL_NUE.fullmatch(libelle_lien.strip()) else libelle_lien

    t = _LIEN.sub(lien, t)
    t = _URL_NUE.sub(lambda m: m.group(0) if lien_autorise(m.group(0)) and not est_spam(m.group(0)) else "", t)
    lignes = [l.rstrip() for l in t.split("\n") if not est_spam(l)]
    t = re.sub(r"\n{3,}", "\n\n", "\n".join(lignes)).strip()
    return t[:LONGUEUR_MAX]


# ---------------------------------------------------------------- HTML importé → texte enrichi
class _VersBalisage(HTMLParser):
    IGNORER = {"script", "style", "iframe", "object", "embed", "noscript", "form", "svg", "button", "select",
               "textarea", "template", "head", "nav", "footer"}
    BLOCS = {"p", "div", "section", "article", "br", "tr", "table"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.sortie, self.ignorer, self.lien, self.liste = [], 0, None, []

    def handle_starttag(self, tag, attrs):
        if tag in self.IGNORER:
            self.ignorer += 1
            return
        if self.ignorer:
            return
        a = dict(attrs)
        if tag in ("h1", "h2"):
            self.sortie.append("\n\n## ")
        elif tag in ("h3", "h4", "h5", "h6"):
            self.sortie.append("\n\n### ")
        elif tag in ("strong", "b"):
            self.sortie.append("**")
        elif tag in ("em", "i"):
            self.sortie.append("*")
        elif tag == "blockquote":
            self.sortie.append("\n\n> ")
        elif tag in ("ul", "ol"):
            self.liste.append([tag, 0])
        elif tag == "li":
            if self.liste and self.liste[-1][0] == "ol":
                self.liste[-1][1] += 1
                self.sortie.append(f"\n{self.liste[-1][1]}. ")
            else:
                self.sortie.append("\n- ")
        elif tag == "a":
            self.lien = (a.get("href") or "", len(self.sortie))
        elif tag in self.BLOCS:
            self.sortie.append("\n\n" if tag != "br" else "\n")

    def handle_endtag(self, tag):
        if tag in self.IGNORER:
            self.ignorer = max(0, self.ignorer - 1)
            return
        if self.ignorer:
            return
        if tag in ("strong", "b"):
            self.sortie.append("**")
        elif tag in ("em", "i"):
            self.sortie.append("*")
        elif tag in ("ul", "ol") and self.liste:
            self.liste.pop()
            self.sortie.append("\n\n")
        elif tag == "a" and self.lien:
            href, debut = self.lien
            texte = "".join(self.sortie[debut:]).strip()
            del self.sortie[debut:]
            if texte and not est_spam(texte + " " + href):  # lien publicitaire : retiré avec son texte
                self.sortie.append(f"[{texte}]({href})" if lien_autorise(href) else texte)
            self.lien = None
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "blockquote", "div", "section"):
            self.sortie.append("\n\n")

    def handle_data(self, data):
        if not self.ignorer:
            self.sortie.append(re.sub(r"\s+", " ", data))


def html_vers_balisage(contenu_html):
    p = _VersBalisage()
    p.feed(contenu_html or "")
    p.close()
    texte = "".join(p.sortie)
    texte = re.sub(r"\*\*\s*\*\*", "", texte)
    texte = "\n".join(l.strip() for l in texte.split("\n"))
    return nettoyer(texte)


# ---------------------------------------------------------------- texte enrichi → blocs JSON
_INLINE = re.compile(r"\*\*(?P<gras>[^*\n]+?)\*\*|\*(?P<ital>[^*\n]+?)\*|\[(?P<lt>[^\]\n]+)\]\((?P<lu>[^)\s]+)\)")


def _texte_et_references(texte, style=None):
    noeuds, pos = [], 0
    for debut, fin, cite, ref in trouver_references(texte):
        if debut > pos:
            noeuds.append({"t": "texte", "v": texte[pos:debut], **({"style": style} if style else {})})
        noeuds.append({"t": "ref", "v": cite, "ref": ref})
        pos = fin
    if pos < len(texte):
        noeuds.append({"t": "texte", "v": texte[pos:], **({"style": style} if style else {})})
    return noeuds


def en_ligne(texte):
    """Nœuds en ligne : texte, gras, italique, lien (liste blanche), référence biblique."""
    noeuds, pos = [], 0
    for m in _INLINE.finditer(texte):
        if m.start() > pos:
            noeuds += _texte_et_references(texte[pos:m.start()])
        if m.group("gras") is not None:
            noeuds += _texte_et_references(m.group("gras"), "gras")
        elif m.group("ital") is not None:
            noeuds += _texte_et_references(m.group("ital"), "italique")
        else:
            url = m.group("lu")
            if lien_autorise(url):
                noeuds.append({"t": "lien", "v": m.group("lt"), "url": url})
            else:
                noeuds += _texte_et_references(m.group("lt"))
        pos = m.end()
    if pos < len(texte):
        noeuds += _texte_et_references(texte[pos:])
    return [n for n in noeuds if n.get("v")]


_MEDIA = re.compile(r"^!\[([^\]]{0,300})\]\(media:(\d{1,9})\)$")


def en_blocs(texte, medias=None):
    """Blocs : titre, paragraphe, liste, citation, media. `medias` : {id: dict public} pour résoudre ![…](media:id)
    (un média inconnu ou non publié est ignoré)."""
    blocs, paragraphe, liste = [], [], None

    def fermer_paragraphe():
        nonlocal paragraphe
        if paragraphe:
            blocs.append({"type": "paragraphe", "contenu": en_ligne("\n".join(paragraphe))})
            paragraphe = []

    def fermer_liste():
        nonlocal liste
        if liste:
            blocs.append(liste)
            liste = None

    for ligne in nettoyer(texte).split("\n"):
        brute = ligne.strip()
        titre = re.match(r"^(#{2,3})\s+(.+)$", brute)
        puce = re.match(r"^[-•]\s+(.+)$", brute)
        numero = re.match(r"^\d{1,3}[.)]\s+(.+)$", brute)
        media = _MEDIA.match(brute)
        if not brute:
            fermer_paragraphe()
            fermer_liste()
        elif titre:
            fermer_paragraphe()
            fermer_liste()
            blocs.append({"type": "titre", "niveau": len(titre.group(1)), "contenu": en_ligne(titre.group(2))})
        elif puce or numero:
            fermer_paragraphe()
            ordonnee = bool(numero)
            if not liste or liste["ordonnee"] != ordonnee:
                fermer_liste()
                liste = {"type": "liste", "ordonnee": ordonnee, "elements": []}
            liste["elements"].append(en_ligne((numero or puce).group(1)))
        elif brute.startswith(">"):
            fermer_paragraphe()
            fermer_liste()
            blocs.append({"type": "citation", "contenu": en_ligne(brute.lstrip("> ").strip())})
        elif media:
            fermer_paragraphe()
            fermer_liste()
            m = (medias or {}).get(int(media.group(2)))
            if m:
                blocs.append({"type": "media", "legende": media.group(1) or m.get("legende", ""), **m})
        else:
            fermer_liste()
            paragraphe.append(brute)
    fermer_paragraphe()
    fermer_liste()
    return blocs


def texte_brut(texte):
    """Texte sans syntaxe (recherche, résumé, partage)."""
    t = re.sub(r"!\[[^\]]*\]\(media:\d+\)", "", nettoyer(texte))
    t = _LIEN.sub(r"\1", t)
    t = re.sub(r"^#{2,3}\s+|^[-•]\s+|^>\s*", "", t, flags=re.MULTILINE)
    return re.sub(r"\*\*|\*", "", t)


def references_de(texte):
    """Références bibliques citées (dédoublonnées, ordre d'apparition)."""
    vues, sortie = set(), []
    for _, _, _, ref in trouver_references(texte_brut(texte)):
        cle = (ref["livre"], ref["chapitre"], ref["verset"], ref.get("fin"))
        if cle not in vues:
            vues.add(cle)
            sortie.append({k: ref[k] for k in ("livre", "chapitre", "verset", "fin")})
    return sortie


_YOUTUBE = re.compile(r"^https://(?:www\.|m\.)?(?:youtube\.com/(?:watch\?(?:.*&)?v=|embed/|live/|shorts/)|youtu\.be/)"
                      r"([A-Za-z0-9_-]{11})(?:[?&#].*)?$")


def identifiant_youtube(url):
    m = _YOUTUBE.match((url or "").strip())
    return m.group(1) if m else None

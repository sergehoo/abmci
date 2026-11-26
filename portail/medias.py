"""Prédications : dernières vidéos de la chaîne YouTube officielle, lues côté serveur dans le flux public de la
chaîne (aucune clé d'API, aucun quota), mises en cache 30 min avec une copie de secours de 7 jours.
Seuls des identifiants de vidéo validés sont renvoyés ; miniatures et lecteur sont construits à partir d'eux."""
import logging
import re
import xml.etree.ElementTree as ET

import requests
from django.core.cache import cache

logger = logging.getLogger(__name__)

FLUX = "https://www.youtube.com/feeds/videos.xml"
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "media": "http://search.yahoo.com/mrss/"}
ID_VIDEO = re.compile(r"^[A-Za-z0-9_-]{11}$")
TAILLE_MAX = 2_000_000
INDISPONIBLE = "indisponible"


def analyser(contenu):
    racine = ET.fromstring(contenu)
    videos = []
    for e in racine.findall("a:entry", NS):
        vid = (e.findtext("yt:videoId", default="", namespaces=NS) or "").strip()
        if not ID_VIDEO.match(vid):
            continue
        groupe = e.find("media:group", NS)
        description = groupe.findtext("media:description", default="", namespaces=NS) if groupe is not None else ""
        videos.append({
            "id": vid,
            "titre": (e.findtext("a:title", default="", namespaces=NS) or "").strip()[:200],
            "publie": e.findtext("a:published", default=None, namespaces=NS),
            "miniature": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "description": " ".join((description or "").split())[:500],
        })
    return videos


def videos_chaine(chaine):
    """Liste des dernières vidéos, ou None si la chaîne est momentanément illisible (sans copie de secours)."""
    cle = f"portail:youtube:{chaine}"
    en_cache = cache.get(cle)
    if en_cache == INDISPONIBLE:
        return None
    if en_cache is not None:
        return en_cache
    try:
        r = requests.get(FLUX, params={"channel_id": chaine}, timeout=5,
                         headers={"User-Agent": "AllianceConnect-Portail/1.0"})
        r.raise_for_status()
        if len(r.content) > TAILLE_MAX:
            raise ValueError("flux trop volumineux")
        videos = analyser(r.content)
    except Exception as e:
        logger.warning("Flux YouTube illisible pour %s : %s", chaine, e)
        secours = cache.get(f"{cle}:secours")
        cache.set(cle, secours if secours is not None else INDISPONIBLE, 300)  # pas de nouvel essai avant 5 min
        return secours
    cache.set(cle, videos, 1800)
    cache.set(f"{cle}:secours", videos, 7 * 86400)
    return videos


def predications(parametres, limite=None):
    chaine = parametres.youtube_chaine
    if not chaine:
        return {"configure": False, "disponible": False, "videos": [], "chaine": parametres.lien_youtube or None,
                "direct": None}
    videos = videos_chaine(chaine)
    page = parametres.lien_youtube or f"https://www.youtube.com/channel/{chaine}"
    return {"configure": True, "disponible": videos is not None, "videos": (videos or [])[:limite] if limite else videos or [],
            "chaine": page, "direct": f"https://www.youtube.com/channel/{chaine}/live"}

"""Sous-titres WebVTT / SRT : lecture (horodatage + texte) et écriture."""
import re

HORODATAGE = re.compile(r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})[.,](\d{3})\s*-->\s*(?:(\d{1,2}):)?(\d{1,2}):(\d{2})[.,](\d{3})")
BALISES = re.compile(r"<[^>]+>")


def _secondes(h, m, s, ms):
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def lire(contenu):
    """Renvoie [{debut, fin, texte}] ; liste vide si le contenu n'est pas un fichier de sous-titres."""
    segments, courant = [], None
    for ligne in contenu.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        m = HORODATAGE.search(ligne)
        if m:
            g = m.groups()
            courant = {"debut": round(_secondes(*g[:4]), 3), "fin": round(_secondes(*g[4:]), 3), "texte": ""}
            segments.append(courant)
        elif courant is not None and ligne.strip():
            courant["texte"] = (courant["texte"] + " " + BALISES.sub("", ligne.strip())).strip()
        elif not ligne.strip():
            courant = None
    return [s for s in segments if s["texte"]]


def horodatage(secondes, separateur="."):
    ms = int(round(secondes * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{separateur}{ms:03d}"


def ecrire_vtt(segments):
    return "WEBVTT\n\n" + "\n".join(f"{horodatage(s['debut'])} --> {horodatage(s['fin'])}\n{s['texte']}\n" for s in segments)


def ecrire_srt(segments):
    return "\n".join(f"{i}\n{horodatage(s['debut'], ',')} --> {horodatage(s['fin'], ',')}\n{s['texte']}\n"
                     for i, s in enumerate(segments, 1))


def mm_ss(secondes):
    secondes = int(secondes)
    return f"{secondes // 3600}:{secondes % 3600 // 60:02d}:{secondes % 60:02d}" if secondes >= 3600 else f"{secondes // 60:02d}:{secondes % 60:02d}"

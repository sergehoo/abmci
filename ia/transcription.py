"""Transcription automatique de l'audio des prédications (fichiers de la médiathèque).

Fournisseur configurable (IA_TRANSCRIPTION_FOURNISSEUR) : « aucun » (par défaut) ou « whisper_http », un service
compatible avec la route /v1/audio/transcriptions (Whisper auto-hébergé de préférence : l'audio ne quitte pas
l'infrastructure de l'Église). Les vidéos sont hébergées sur YouTube : leurs sous-titres s'importent en VTT/SRT.
Le résultat est une transcription horodatée, relue par l'équipe avant toute analyse ou publication."""
import logging

import requests
from django.conf import settings
from django.utils import timezone

from . import client as ia
from .models import AnalysePredication, Utilisation

logger = logging.getLogger(__name__)
FORMATS_AUDIO = (".mp3", ".m4a", ".aac", ".ogg")
TAILLE_MAX = 200 * 1024 * 1024


class TranscriptionImpossible(Exception):
    pass


def disponible():
    return (settings.IA_TRANSCRIPTION_FOURNISSEUR == "whisper_http" and bool(settings.IA_TRANSCRIPTION_URL)
            and ia.fonction_active("transcription"))


def transcriptible(media):
    return bool(media.fichier) and media.fichier.name.lower().endswith(FORMATS_AUDIO)


def appeler_whisper(fichier, nom):
    entetes = {"Authorization": f"Bearer {settings.IA_TRANSCRIPTION_CLE}"} if settings.IA_TRANSCRIPTION_CLE else {}
    try:
        r = requests.post(settings.IA_TRANSCRIPTION_URL.rstrip("/") + "/v1/audio/transcriptions", headers=entetes,
                          files={"file": (nom, fichier)}, timeout=900,
                          data={"model": settings.IA_TRANSCRIPTION_MODELE, "language": "fr",
                                "response_format": "verbose_json"})
    except requests.RequestException as e:
        raise TranscriptionImpossible("Le service de transcription ne répond pas.") from e
    if r.status_code != 200:
        logger.error("Transcription refusée : statut %s", r.status_code)
        raise TranscriptionImpossible("Le service de transcription a rencontré une erreur.")
    try:
        d = r.json()
    except ValueError as e:
        raise TranscriptionImpossible("Réponse illisible du service de transcription.") from e
    segments = [{"debut": round(float(s["start"]), 2), "fin": round(float(s["end"]), 2), "texte": str(s["text"]).strip()}
                for s in d.get("segments") or [] if str(s.get("text", "")).strip()]
    texte = (d.get("text") or " ".join(s["texte"] for s in segments)).strip()
    return texte, segments


def transcrire(media, user=None):
    """Transcrit l'audio d'un média et prépare l'analyse (statut « Transcription importée »)."""
    a, _ = AnalysePredication.objects.get_or_create(media=media, defaults={"transcription": ""})
    try:
        if not disponible():
            raise TranscriptionImpossible("La transcription automatique n'est pas configurée.")
        if not transcriptible(media):
            raise TranscriptionImpossible("Aucun fichier audio à transcrire pour ce contenu.")
        if media.fichier.size > TAILLE_MAX:
            raise TranscriptionImpossible("Fichier audio trop volumineux (200 Mo au plus).")
        with media.fichier.open("rb") as f:
            texte, segments = appeler_whisper(f, media.fichier.name.rsplit("/", 1)[-1])
        if len(texte) < 200:
            raise TranscriptionImpossible("Transcription trop courte : vérifiez la qualité de l'audio.")
    except TranscriptionImpossible as e:
        AnalysePredication.objects.filter(pk=a.pk).update(statut=AnalysePredication.Statut.ERREUR, erreur=str(e)[:300])
        Utilisation.objects.create(user=user, fonction="transcription", modele=settings.IA_TRANSCRIPTION_MODELE[:60],
                                   statut=Utilisation.Statut.ERREUR)
        return False
    AnalysePredication.objects.filter(pk=a.pk).update(
        transcription=texte[:200_000], segments=segments, source="audio", statut=AnalysePredication.Statut.TRANSCRIPTION,
        resume="", chapitres=[], versets=[], fiche={}, mots_cles=[], erreur="", valide_par=None, valide_le=None,
        updated_at=timezone.now())
    a.traductions.all().delete()
    Utilisation.objects.create(user=user, fonction="transcription", modele=settings.IA_TRANSCRIPTION_MODELE[:60])
    return True

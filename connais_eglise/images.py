"""Images des contenus institutionnels : vérifiées puis réencodées (sans métadonnées EXIF / GPS)."""
import io

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import serializers

IMAGE_MAX_OCTETS = 5 * 1024 * 1024
IMAGE_MAX_COTE = 2000
FORMATS = {"JPEG": ("jpg", "image/jpeg"), "PNG": ("png", "image/png"), "WEBP": ("webp", "image/webp")}


def preparer_image(fichier):
    """Image vérifiée puis réencodée : formats JPEG / PNG / WebP, 5 Mo, 2000 px, sans métadonnées (EXIF, GPS)."""
    if fichier.size > IMAGE_MAX_OCTETS:
        raise serializers.ValidationError("Image limitée à 5 Mo.")
    try:
        img = Image.open(fichier)
        img.verify()
        fichier.seek(0)
        img = Image.open(fichier)
        format_ = img.format
        img = ImageOps.exif_transpose(img)
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise serializers.ValidationError("Fichier image illisible.")
    if format_ not in FORMATS:
        raise serializers.ValidationError("Formats acceptés : JPEG, PNG, WebP.")
    img.thumbnail((IMAGE_MAX_COTE, IMAGE_MAX_COTE))
    if format_ == "JPEG" and img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    sortie = io.BytesIO()
    img.save(sortie, format=format_, **({"quality": 88, "optimize": True} if format_ == "JPEG" else {}))
    return ContentFile(sortie.getvalue(), name=f"image.{FORMATS[format_][0]}")

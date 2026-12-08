"""Services communs Bible 2.0 : éditions disponibles, textes, statistiques agrégées, verset du jour programmé."""
from django.db.models import F
from django.utils import timezone

from fidele.models import BibleVerse, BibleVersion

from .livres import PAR_CODE, code_de
from .models import StatistiqueBible, VersetDuJourProgramme


def editions_disponibles():
    """Éditions publiées, au texte autorisé (domaine public ou licence accordée) et non vides."""
    return BibleVersion.objects.filter(publiee=True, total_verses__gt=0,
                                       licence__in=[BibleVersion.Licence.DOMAINE_PUBLIC,
                                                    BibleVersion.Licence.LICENCE_ACCORDEE]).order_by("ordre", "code")


def edition_ou_none(code):
    return editions_disponibles().filter(code=code).first()


def nom_livre(code, langue):
    l = PAR_CODE.get(code)
    if not l:
        return code
    return l["nom_en"] if (langue or "").startswith("en") else l["nom_fr"]


def compter(version, metrique, n=1):
    """Compteur agrégé du jour (aucune donnée personnelle)."""
    jour = timezone.localdate()
    maj = StatistiqueBible.objects.filter(date=jour, version=version, metrique=metrique).update(compte=F("compte") + n)
    if not maj:
        StatistiqueBible.objects.get_or_create(date=jour, version=version, metrique=metrique, defaults={"compte": n})


def texte_passage(version_code, livre, chapitre, verset, verset_fin=None):
    qs = BibleVerse.objects.filter(version__code=version_code, book_code=livre, chapter=chapitre,
                                   verse__gte=verset, verse__lte=verset_fin or verset).order_by("verse")
    return " ".join(qs.values_list("text", flat=True))


def libelle(livre, chapitre, verset, verset_fin=None, langue="fr"):
    return f"{nom_livre(livre, langue)} {chapitre}:{verset}" + (f"-{verset_fin}" if verset_fin and verset_fin != verset else "")


def verset_programme(date=None):
    """Verset du jour choisi par la console pour cette date (prioritaire sur la sélection automatique)."""
    p = VersetDuJourProgramme.objects.filter(date=date or timezone.localdate(), statut="valide").first()
    if not p:
        return None
    texte = texte_passage(p.version, p.livre, p.chapitre, p.verset, p.verset_fin)
    if not texte:
        return None
    langue = BibleVersion.objects.filter(code=p.version).values_list("language", flat=True).first() or "fr"
    return {"texte": texte, "reference": libelle(p.livre, p.chapitre, p.verset, p.verset_fin, langue),
            "version": p.version, "langue": langue, "date": p.date,
            "livre": p.livre, "chapitre": p.chapitre, "verset": p.verset, "verset_fin": p.verset_fin,
            "meditation": p.meditation, "audio": p.audio.url if p.audio else None}


def resoudre_livre(valeur):
    return code_de(valeur)

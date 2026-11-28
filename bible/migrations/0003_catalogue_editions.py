"""Catalogue des éditions demandées (INN-32). Domaine public : texte importable depuis une source vérifiée.
Sous droits : fiche « licence requise » sans aucun texte, en attente d'un accord de l'éditeur. Rien n'est publié ici,
et aucune de ces fiches n'est exposée à l'API historique (l'application publiée ne les synchronise pas)."""
from django.db import migrations

EDITIONS = [
    # code, nom, langue, édition, licence, versification, ordre, source / éditeur
    ("LSG", "Louis Segond 1910", "fr", "1910", "domaine_public", "fr", 1, "https://ebible.org/find/details.php?id=fraLSG"),
    ("JND", "Darby (français)", "fr", "1885", "domaine_public", "fr", 2, "https://ebible.org/find/details.php?id=frajnd"),
    ("MAR", "David Martin", "fr", "1744", "domaine_public", "fr", 3, ""),
    ("OST", "Ostervald", "fr", "1877", "domaine_public", "fr", 4, "https://ebible.org/find/details.php?id=fra_fob"),
    ("BDS", "Bible du Semeur", "fr", "2015", "licence_requise", "fr", 5, "Biblica / Excelsis"),
    ("S21", "Segond 21", "fr", "2007", "licence_requise", "fr", 6, "Société biblique de Genève"),
    ("NBS", "Nouvelle Bible Segond", "fr", "2002", "licence_requise", "fr", 7, "Alliance biblique universelle"),
    ("BFC", "Bible en français courant", "fr", "1997", "licence_requise", "fr", 8, "Alliance biblique universelle"),
    ("PDV", "Parole de Vie", "fr", "2017", "licence_requise", "fr", 9, "Alliance biblique universelle"),
    ("NEG", "Nouvelle Édition de Genève", "fr", "1979", "licence_requise", "fr", 10, "Société biblique de Genève"),
    ("KJV", "King James Version", "en", "1769", "domaine_public", "en", 20, "https://ebible.org/find/details.php?id=eng-kjv2006"),
    ("NKJV", "New King James Version", "en", "1982", "licence_requise", "en", 21, "Thomas Nelson"),
    ("NIV", "New International Version", "en", "2011", "licence_requise", "en", 22, "Biblica"),
    ("ESV", "English Standard Version", "en", "2016", "licence_requise", "en", 23, "Crossway"),
    ("ASV", "American Standard Version", "en", "1901", "domaine_public", "en", 24, "https://ebible.org/find/details.php?id=eng-asv"),
    ("WEB", "World English Bible", "en", "2020", "domaine_public", "en", 25, "https://ebible.org/find/details.php?id=engwebp"),
    ("DBY", "Darby (English)", "en", "1890", "domaine_public", "en", 26, "https://ebible.org/find/details.php?id=engDBY"),
    ("NLT", "New Living Translation", "en", "2015", "licence_requise", "en", 27, "Tyndale House"),
]


def creer(apps, schema_editor):
    BibleVersion = apps.get_model("fidele", "BibleVersion")
    for code, nom, langue, edition, licence, versification, ordre, source in EDITIONS:
        v, cree = BibleVersion.objects.get_or_create(code=code, defaults={
            "name": nom, "language": langue, "edition": edition, "licence": licence, "versification": versification,
            "ordre": ordre, "publiee": False, "telechargeable": licence == "domaine_public",
            # Louis Segond reste la seule édition synchronisée en entier par l'application publiée
            "api_historique": code == "LSG",
            "source_url": source if source.startswith("http") else "",
            "licence_detail": "" if licence == "domaine_public" else
            f"Texte protégé — éditeur : {source}. Aucun texte importé : accord de licence écrit requis (diffusion "
            f"numérique, hors ligne, mention obligatoire) avant tout import.",
        })
        if not cree and not v.edition:  # édition déjà en base (ex. LSG) : métadonnées complétées, texte intact
            v.edition, v.versification, v.ordre = edition, versification, ordre
            v.save(update_fields=["edition", "versification", "ordre"])


class Migration(migrations.Migration):
    dependencies = [("bible", "0002_recherche_et_editions_existantes")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]

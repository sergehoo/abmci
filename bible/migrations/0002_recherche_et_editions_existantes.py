"""Recherche plein texte insensible aux accents (fr / en) et reprise des éditions existantes :
- extension unaccent (« fiable » depuis PostgreSQL 13 : utilisable sans super-utilisateur) et configurations
  fr_sans_accents / en_sans_accents ;
- les éditions déjà en base restent listées par l'API historique /api/versions/ (synchronisée par l'application
  publiée) ; Louis Segond 1910 est marquée domaine public, publiée et téléchargeable ;
- code USFM et vecteur de recherche calculés pour les versets existants (aucun texte modifié)."""
from django.db import migrations

from bible.livres import PAR_CODE

CONFIGURATIONS = """
CREATE EXTENSION IF NOT EXISTS unaccent;
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_ts_config WHERE cfgname = 'fr_sans_accents') THEN
    CREATE TEXT SEARCH CONFIGURATION fr_sans_accents (COPY = french);
    ALTER TEXT SEARCH CONFIGURATION fr_sans_accents ALTER MAPPING FOR hword, hword_part, word WITH unaccent, french_stem;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_ts_config WHERE cfgname = 'en_sans_accents') THEN
    CREATE TEXT SEARCH CONFIGURATION en_sans_accents (COPY = english);
    ALTER TEXT SEARCH CONFIGURATION en_sans_accents ALTER MAPPING FOR hword, hword_part, word WITH unaccent, english_stem;
  END IF;
END $$;
"""
SUPPRESSION = """
DROP TEXT SEARCH CONFIGURATION IF EXISTS fr_sans_accents;
DROP TEXT SEARCH CONFIGURATION IF EXISTS en_sans_accents;
"""


def reprendre(apps, schema_editor):
    BibleVersion = apps.get_model("fidele", "BibleVersion")
    with schema_editor.connection.cursor() as c:
        # Code USFM depuis le nom français (Louis Segond) des versets existants
        cas = " ".join(f"WHEN %s THEN %s" for _ in PAR_CODE)
        params = [x for code, l in PAR_CODE.items() for x in (l["nom_fr"], code)]
        c.execute(f"UPDATE fidele_bibleverse SET book_code = CASE book {cas} ELSE '' END WHERE book_code = ''", params)
        c.execute("""
            UPDATE fidele_bibleverse v SET recherche = to_tsvector(
                CASE WHEN ver.language LIKE 'en%%' THEN 'en_sans_accents' ELSE 'fr_sans_accents' END::regconfig,
                translate(v.text, '’‘ʼ''', '    '))
            FROM fidele_bibleversion ver WHERE v.version_id = ver.id
        """)
    for v in BibleVersion.objects.all():
        nb = v.verses.count()
        v.api_historique = True  # comportement inchangé pour l'application publiée
        v.publiee = nb > 0
        v.total_verses = nb or v.total_verses
        if v.code == "LSG":
            v.name = v.name or "Louis Segond 1910"
            v.edition, v.licence, v.telechargeable, v.versification = "1910", "domaine_public", True, "fr"
            v.source_url = v.source_url or "https://ebible.org/find/details.php?id=fraLSG"
            v.ordre = 1
        v.save()


class Migration(migrations.Migration):
    dependencies = [("bible", "0001_initial"), ("fidele", "0009_bible_multiversion")]
    operations = [
        migrations.RunSQL(CONFIGURATIONS, SUPPRESSION),
        migrations.RunPython(reprendre, migrations.RunPython.noop),
    ]

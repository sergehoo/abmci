"""Les 66 livres du canon protestant : code USFM (aligne toutes les éditions), noms français (Louis Segond, utilisés
par les API historiques) et anglais, testament, nombre de chapitres."""

LIVRES = [
    # code, nom français, nom anglais, chapitres
    ("GEN", "Genèse", "Genesis", 50), ("EXO", "Exode", "Exodus", 40), ("LEV", "Lévitique", "Leviticus", 27),
    ("NUM", "Nombres", "Numbers", 36), ("DEU", "Deutéronome", "Deuteronomy", 34), ("JOS", "Josué", "Joshua", 24),
    ("JDG", "Juges", "Judges", 21), ("RUT", "Ruth", "Ruth", 4), ("1SA", "1 Samuel", "1 Samuel", 31),
    ("2SA", "2 Samuel", "2 Samuel", 24), ("1KI", "1 Rois", "1 Kings", 22), ("2KI", "2 Rois", "2 Kings", 25),
    ("1CH", "1 Chroniques", "1 Chronicles", 29), ("2CH", "2 Chroniques", "2 Chronicles", 36),
    ("EZR", "Esdras", "Ezra", 10), ("NEH", "Néhémie", "Nehemiah", 13), ("EST", "Esther", "Esther", 10),
    ("JOB", "Job", "Job", 42), ("PSA", "Psaumes", "Psalms", 150), ("PRO", "Proverbes", "Proverbs", 31),
    ("ECC", "Ecclésiaste", "Ecclesiastes", 12), ("SNG", "Cantique des Cantiques", "Song of Solomon", 8),
    ("ISA", "Ésaïe", "Isaiah", 66), ("JER", "Jérémie", "Jeremiah", 52), ("LAM", "Lamentations", "Lamentations", 5),
    ("EZK", "Ézéchiel", "Ezekiel", 48), ("DAN", "Daniel", "Daniel", 12), ("HOS", "Osée", "Hosea", 14),
    ("JOL", "Joël", "Joel", 3), ("AMO", "Amos", "Amos", 9), ("OBA", "Abdias", "Obadiah", 1), ("JON", "Jonas", "Jonah", 4),
    ("MIC", "Michée", "Micah", 7), ("NAM", "Nahum", "Nahum", 3), ("HAB", "Habacuc", "Habakkuk", 3),
    ("ZEP", "Sophonie", "Zephaniah", 3), ("HAG", "Aggée", "Haggai", 2), ("ZEC", "Zacharie", "Zechariah", 14),
    ("MAL", "Malachie", "Malachi", 4),
    ("MAT", "Matthieu", "Matthew", 28), ("MRK", "Marc", "Mark", 16), ("LUK", "Luc", "Luke", 24), ("JHN", "Jean", "John", 21),
    ("ACT", "Actes", "Acts", 28), ("ROM", "Romains", "Romans", 16), ("1CO", "1 Corinthiens", "1 Corinthians", 16),
    ("2CO", "2 Corinthiens", "2 Corinthians", 13), ("GAL", "Galates", "Galatians", 6), ("EPH", "Éphésiens", "Ephesians", 6),
    ("PHP", "Philippiens", "Philippians", 4), ("COL", "Colossiens", "Colossians", 4),
    ("1TH", "1 Thessaloniciens", "1 Thessalonians", 5), ("2TH", "2 Thessaloniciens", "2 Thessalonians", 3),
    ("1TI", "1 Timothée", "1 Timothy", 6), ("2TI", "2 Timothée", "2 Timothy", 4), ("TIT", "Tite", "Titus", 3),
    ("PHM", "Philémon", "Philemon", 1), ("HEB", "Hébreux", "Hebrews", 13), ("JAS", "Jacques", "James", 5),
    ("1PE", "1 Pierre", "1 Peter", 5), ("2PE", "2 Pierre", "2 Peter", 3), ("1JN", "1 Jean", "1 John", 5),
    ("2JN", "2 Jean", "2 John", 1), ("3JN", "3 Jean", "3 John", 1), ("JUD", "Jude", "Jude", 1),
    ("REV", "Apocalypse", "Revelation", 22),
]
CODES = [l[0] for l in LIVRES]
PAR_CODE = {code: {"code": code, "ordre": i + 1, "nom_fr": fr, "nom_en": en, "chapitres": ch,
                   "testament": "AT" if i < 39 else "NT"} for i, (code, fr, en, ch) in enumerate(LIVRES)}
# Codes d'autres conventions (OSIS d'OpenBible, ebible VPL, abréviations courantes) → USFM
ALIAS_CODES = {
    "Gen": "GEN", "Exod": "EXO", "Lev": "LEV", "Num": "NUM", "Deut": "DEU", "Josh": "JOS", "Judg": "JDG", "Ruth": "RUT",
    "1Sam": "1SA", "2Sam": "2SA", "1Kgs": "1KI", "2Kgs": "2KI", "1Chr": "1CH", "2Chr": "2CH", "Ezra": "EZR",
    "Neh": "NEH", "Esth": "EST", "Job": "JOB", "Ps": "PSA", "Prov": "PRO", "Eccl": "ECC", "Song": "SNG", "Isa": "ISA",
    "Jer": "JER", "Lam": "LAM", "Ezek": "EZK", "Dan": "DAN", "Hos": "HOS", "Joel": "JOL", "Amos": "AMO",
    "Obad": "OBA", "Jonah": "JON", "Mic": "MIC", "Nah": "NAM", "Hab": "HAB", "Zeph": "ZEP", "Hag": "HAG",
    "Zech": "ZEC", "Mal": "MAL", "Matt": "MAT", "Mark": "MRK", "Luke": "LUK", "John": "JHN", "Acts": "ACT",
    "Rom": "ROM", "1Cor": "1CO", "2Cor": "2CO", "Gal": "GAL", "Eph": "EPH", "Phil": "PHP", "Col": "COL",
    "1Thess": "1TH", "2Thess": "2TH", "1Tim": "1TI", "2Tim": "2TI", "Titus": "TIT", "Phlm": "PHM", "Heb": "HEB",
    "Jas": "JAS", "1Pet": "1PE", "2Pet": "2PE", "1John": "1JN", "2John": "2JN", "3John": "3JN", "Jude": "JUD",
    "Rev": "REV",
}


def code_de(nom_ou_code):
    """« Jean », « John », « JHN », « John » (OSIS), « 1 Corinthiens » → code USFM ; None si inconnu."""
    import unicodedata

    def cle(s):
        return "".join(c for c in unicodedata.normalize("NFD", str(s)) if unicodedata.category(c) != "Mn").lower() \
            .replace(" ", "")
    if not nom_ou_code:
        return None
    brut = str(nom_ou_code).strip()
    if brut.upper() in PAR_CODE:
        return brut.upper()
    if brut in ALIAS_CODES:
        return ALIAS_CODES[brut]
    c = cle(brut)
    for code, l in PAR_CODE.items():
        if c in (cle(l["nom_fr"]), cle(l["nom_en"])):
            return code
    variantes = {"cantiquedescantiques": "SNG", "psaume": "PSA", "isaie": "ISA", "esaie": "ISA", "mathieu": "MAT",
                 "songofsongs": "SNG", "canticles": "SNG", "revelations": "REV", "apocalypsedejean": "REV"}
    return variantes.get(c)

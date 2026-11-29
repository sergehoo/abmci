"""Convertit un module SWORD (zText) en JSON lisible par `importer_bible <CODE> json` :
[{"book": <nom OSIS>, "chapter": n, "verse": n, "text": "..."}]. Aucune requête réseau.
Usage : sword_vers_json.py <racine_module> <nom_module> <versification> <sortie.json>"""
import json, re, sys
from pysword.modules import SwordModules

racine, nom, versif, sortie = sys.argv[1:5]
modules = SwordModules(racine)
modules.parse_modules()
bible = modules.get_bible_from_module(nom)
structure = bible.get_structure()
lignes, vides = [], 0
for testament in ("ot", "nt"):
    for livre in structure.get_books().get(testament, []):
        for ch in range(1, livre.num_chapters + 1):
            for v in range(1, livre.chapter_lengths[ch - 1] + 1):
                t = bible.get(books=[livre.osis_name], chapters=[ch], verses=[v], clean=True)
                t = re.sub(r"\s+", " ", t).strip()
                if not t:
                    vides += 1
                    continue
                lignes.append({"book": livre.osis_name, "chapter": ch, "verse": v, "text": t})
json.dump(lignes, open(sortie, "w", encoding="utf-8"), ensure_ascii=False)
print(f"{len(lignes)} versets, {vides} vides, {len({l['book'] for l in lignes})} livres → {sortie}")

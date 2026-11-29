"""Nettoyage du module CrossWire FreBDM1744 (David Martin 1744) converti en JSON. Corrections explicites et
journalisées, aucune réécriture du texte biblique au-delà des défauts de numérisation constatés.
Usage : nettoyer_martin.py entree.json sortie.json journal.txt"""
import json, re, sys

entree, sortie, journal = sys.argv[1:4]
lignes = json.load(open(entree, encoding="utf-8"))
log = []
idx = {(l["book"], l["chapter"], l["verse"]): l for l in lignes}

# 1. Versets fusionnés : (livre, chapitre, verset fusionné, début du verset suivant). Le reste du chapitre est
#    décalé d'un rang ; le dernier verset, vide dans la source, est ainsi rempli.
FUSIONS = [("Ps", 69, 2, "Je suis enfoncé"), ("Ps", 102, 1, "2.Eternel"), ("Ps", 108, 1, "Mon coeur est disposé"),
           ("Ps", 140, 1, "Eternel, délivre-moi"),
           # Versification « Calvin » de SWORD plus courte d'un verset que le texte (LSG et KJV : 31, 39, 23)
           ("Rom", 3, 22, "vu que tous ont péché"), ("Rom", 8, 20, "dans l’espérance qu’elles seront"),
           ("1Cor", 3, 22, "et vous à Christ")]
for livre, ch, v, debut in FUSIONS:
    fusion = idx[(livre, ch, v)]
    i = fusion["text"].index(debut)
    tete, suite = fusion["text"][:i].strip(), fusion["text"][i:].strip()
    suite = re.sub(r"^\d+\.\s*", "", suite)
    suite = suite[:1].upper() + suite[1:]
    tete = re.sub(r"[,;:]$", ".", tete) if livre != "Ps" else tete
    numeros = sorted(n for (b, c, n) in idx if b == livre and c == ch and n > v)
    for n in reversed(numeros):  # décalage +1, du dernier vers le premier
        idx[(livre, ch, n)]["verse"] = n + 1
    fusion["text"] = tete
    nouveau = {"book": livre, "chapter": ch, "verse": v + 1, "text": suite}
    lignes.append(nouveau)
    idx = {(l["book"], l["chapter"], l["verse"]): l for l in lignes}
    decales = f", versets {v + 1}–{numeros[-1]} décalés de +1" if numeros else ""
    log.append(f"fusion séparée : {livre} {ch}:{v} → {v} et {v + 1}{decales}")

# 2. Artefacts de numérisation (texte parasite d'un site web, séparateurs, coquilles d'OCR)
REMPLACEMENTS = [
    (r"\s*Retournez au Début.*$", ""), (r"\s*This Website is Hosted by.*$", ""), (r"\s*={3,}\s*", " "),
    (r"(?<![\w’'])1’", "l’"), (r"(?<!\w)0r\b", "Or"), (r"(?<!\w)0n\b", "On"), (r"(?<!\w)I1\b", "Il"),
    (r"\bpeup1e\b", "peuple"), (r"\bvoic1\b", "voici"), (r"\baujourd’hu1\b", "aujourd’hui"), (r"\+vous\b", "vous"),
    (r"\bJésusChrist\b", "Jésus-Christ"), (r"¨ô", "ô"), ("\x96", "–"), (r"(?<=\s)2\.(?=Eternel)", ""),
]
for l in lignes:
    avant = l["text"]
    t = avant
    for motif, rempl in REMPLACEMENTS:
        t = re.sub(motif, rempl, t)
    t = re.sub(r"\s+", " ", t).strip()
    if t != avant:
        log.append(f"{l['book']} {l['chapter']}:{l['verse']} : « {avant[-60:]} » → « {t[-60:]} »")
        l["text"] = t
lignes = [l for l in lignes if l["text"]]
lignes.sort(key=lambda l: (l["book"], l["chapter"], l["verse"]))
json.dump(lignes, open(sortie, "w", encoding="utf-8"), ensure_ascii=False)
open(journal, "w", encoding="utf-8").write("\n".join(log) + "\n")
restes = [l for l in lignes if re.search(r"\d|={2,}|Website|lilacs|[\x80-\x9f]", l["text"])]
print(f"{len(lignes)} versets, {len(log)} corrections ; restes suspects : {len(restes)}",
      [(r['book'], r['chapter'], r['verse'], r['text'][:60]) for r in restes[:5]])

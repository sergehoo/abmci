import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { PageTitre } from "@/components/Section";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import { type ResultatRecherche, segmentsExtrait, useEditions } from "./bible2";
import { cheminChapitre } from "./lecture";

const LIVRES_FR: Record<string, string> = {
  GEN: "Genèse", EXO: "Exode", LEV: "Lévitique", NUM: "Nombres", DEU: "Deutéronome", JOS: "Josué", JDG: "Juges", RUT: "Ruth", "1SA": "1 Samuel",
  "2SA": "2 Samuel", "1KI": "1 Rois", "2KI": "2 Rois", "1CH": "1 Chroniques", "2CH": "2 Chroniques", EZR: "Esdras", NEH: "Néhémie", EST: "Esther",
  JOB: "Job", PSA: "Psaumes", PRO: "Proverbes", ECC: "Ecclésiaste", SNG: "Cantique des Cantiques", ISA: "Ésaïe", JER: "Jérémie", LAM: "Lamentations",
  EZK: "Ézéchiel", DAN: "Daniel", HOS: "Osée", JOL: "Joël", AMO: "Amos", OBA: "Abdias", JON: "Jonas", MIC: "Michée", NAM: "Nahum", HAB: "Habacuc",
  ZEP: "Sophonie", HAG: "Aggée", ZEC: "Zacharie", MAL: "Malachie", MAT: "Matthieu", MRK: "Marc", LUK: "Luc", JHN: "Jean", ACT: "Actes",
  ROM: "Romains", "1CO": "1 Corinthiens", "2CO": "2 Corinthiens", GAL: "Galates", EPH: "Éphésiens", PHP: "Philippiens", COL: "Colossiens",
  "1TH": "1 Thessaloniciens", "2TH": "2 Thessaloniciens", "1TI": "1 Timothée", "2TI": "2 Timothée", TIT: "Tite", PHM: "Philémon", HEB: "Hébreux",
  JAS: "Jacques", "1PE": "1 Pierre", "2PE": "2 Pierre", "1JN": "1 Jean", "2JN": "2 Jean", "3JN": "3 Jean", JUD: "Jude", REV: "Apocalypse",
};

export default function RecherchePage() {
  useTitre("Rechercher dans la Bible");
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const version = params.get("version") ?? "LSG";
  const testament = params.get("testament") ?? "";
  const page = Number(params.get("page") ?? "1") || 1;
  const [saisie, setSaisie] = useState(q);
  const editions = useEditions();
  const res = useQuery({
    queryKey: ["bible2", "recherche", q, version, testament, page],
    queryFn: () =>
      api<{ total: number; page: number; resultats: ResultatRecherche[] }>(
        `/bible/recherche/?q=${encodeURIComponent(q)}&version=${version}&page=${page}${testament ? `&testament=${testament}` : ""}`,
      ),
    enabled: q.trim().length >= 2,
  });
  const lancer = (e: FormEvent) => {
    e.preventDefault();
    setParams({ q: saisie.trim(), version, ...(testament ? { testament } : {}) });
  };
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageTitre titre="Rechercher dans la Bible" sousTitre="Les accents et les majuscules sont ignorés ; « berger » trouve aussi « bergers »." />
      <form role="search" onSubmit={lancer} className="flex flex-wrap gap-2">
        <Input type="search" aria-label="Mots recherchés" placeholder="Ex. l'Éternel est mon berger" className="min-w-60 flex-1" value={saisie} onChange={(e) => setSaisie(e.target.value)} />
        <Select aria-label="Édition" value={version} onChange={(e) => setParams({ q, version: e.target.value })}>
          {(editions.data ?? []).filter((e) => e.disponible).map((e) => (
            <option key={e.code} value={e.code}>
              {e.code}
            </option>
          ))}
        </Select>
        <Select aria-label="Testament" value={testament} onChange={(e) => setParams({ q, version, ...(e.target.value ? { testament: e.target.value } : {}) })}>
          <option value="">Toute la Bible</option>
          <option value="AT">Ancien Testament</option>
          <option value="NT">Nouveau Testament</option>
        </Select>
        <Button type="submit">
          <Search /> Rechercher
        </Button>
      </form>
      {res.data && (
        <section aria-label="Résultats" className="space-y-3">
          <p className="text-sm text-muted">
            {res.data.total} verset{res.data.total > 1 ? "s" : ""} trouvé{res.data.total > 1 ? "s" : ""}
          </p>
          <ul className="space-y-2">
            {res.data.resultats.map((r) => (
              <li key={`${r.livre}-${r.chapitre}-${r.verset}`}>
                <Link
                  to={`${cheminChapitre({ version, livre: LIVRES_FR[r.livre] ?? r.nom, chapitre: r.chapitre })}#v${r.verset}`}
                  className="block rounded-xl border border-border bg-surface px-4 py-3 hover:shadow-md"
                >
                  <p className="font-semibold text-primary">
                    {r.nom} {r.chapitre}:{r.verset}
                  </p>
                  <p className="text-foreground">
                    {segmentsExtrait(r.extrait).map((s, i) =>
                      s.mis ? (
                        <mark key={i} className="rounded bg-accent px-0.5 text-primary">
                          {s.texte}
                        </mark>
                      ) : (
                        <span key={i}>{s.texte}</span>
                      ),
                    )}
                  </p>
                </Link>
              </li>
            ))}
          </ul>
          {res.data.total > page * 20 && (
            <Button variant="outline" onClick={() => setParams({ q, version, page: String(page + 1), ...(testament ? { testament } : {}) })}>
              Résultats suivants
            </Button>
          )}
        </section>
      )}
    </div>
  );
}

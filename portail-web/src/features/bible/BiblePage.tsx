import { BookOpen, Search } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Etat } from "@/components/Etat";
import { PageTitre } from "@/components/Section";
import { Label, Select } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { usePublic, useTitre } from "@/lib/queries";
import type { LivreBible, VersionBible } from "@/lib/types";
import { cn } from "@/lib/utils";
import { cheminChapitre, derniereLecture } from "./lecture";

export default function BiblePage() {
  useTitre("La Bible en ligne");
  const versions = usePublic<VersionBible[]>(["bible", "versions"], "/bible/versions/");
  const [choix, setChoix] = useState<string | null>(null);
  const version = choix ?? versions.data?.find((v) => v.code === "LSG")?.code ?? versions.data?.[0]?.code ?? null;
  const livres = usePublic<LivreBible[]>(["bible", "livres", version], version ? `/bible/${encodeURIComponent(version)}/livres/` : null);
  const [ouvert, setOuvert] = useState<string | null>(null);
  const reprise = derniereLecture();

  return (
    <div className="space-y-6">
      <PageTitre titre="La Bible en ligne" sousTitre="Plusieurs éditions, comparaison, recherche et références croisées.">
        <Link to={`/bible/recherche${version ? `?version=${version}` : ""}`} className="mr-4 inline-flex items-center gap-2 text-sm font-medium text-primary hover:underline">
          <Search className="size-4" aria-hidden /> Rechercher dans la Bible
        </Link>
        {reprise && (
          <Link to={cheminChapitre(reprise)} className="inline-flex items-center gap-2 text-sm font-medium text-primary hover:underline">
            <BookOpen className="size-4" aria-hidden /> Reprendre : {reprise.livre} {reprise.chapitre} ({reprise.version})
          </Link>
        )}
      </PageTitre>
      <Etat requete={versions} lignes={1}>
        {(liste) =>
          liste.length ? (
            <div className="flex items-center gap-3">
              <Label htmlFor="version">Version</Label>
              <Select id="version" value={version ?? ""} onChange={(e) => setChoix(e.target.value)}>
                {liste.map((v) => (
                  <option key={v.code} value={v.code}>
                    {v.nom} ({v.code})
                  </option>
                ))}
              </Select>
            </div>
          ) : (
            <EmptyState title="Aucune version de la Bible disponible" />
          )
        }
      </Etat>
      {version && (
        <Etat requete={livres} lignes={6}>
          {(liste) => (
            <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
              {liste.map((l) => (
                <li key={l.livre} className={cn(ouvert === l.livre && "col-span-full")}>
                  <button
                    type="button"
                    aria-expanded={ouvert === l.livre}
                    className={cn(
                      "w-full rounded-lg border border-border bg-surface px-3 py-2 text-left text-sm font-medium hover:bg-surface-muted",
                      ouvert === l.livre && "border-primary text-primary",
                    )}
                    onClick={() => setOuvert((o) => (o === l.livre ? null : l.livre))}
                  >
                    {l.livre}
                  </button>
                  {ouvert === l.livre && (
                    <nav aria-label={`Chapitres de ${l.livre}`} className="mt-2 flex flex-wrap gap-1.5">
                      {Array.from({ length: l.chapitres }, (_, i) => (
                        <Link
                          key={i}
                          to={cheminChapitre({ version, livre: l.livre, chapitre: i + 1 })}
                          className="grid size-10 place-items-center rounded-lg border border-border bg-surface text-sm hover:bg-accent hover:text-primary"
                        >
                          {i + 1}
                        </Link>
                      ))}
                    </nav>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Etat>
      )}
    </div>
  );
}

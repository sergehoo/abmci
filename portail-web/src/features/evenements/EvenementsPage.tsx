import { Search } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";
import { Etat } from "@/components/Etat";
import { EvenementCarte } from "@/components/EvenementCarte";
import { PageTitre } from "@/components/Section";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { usePublic, useTitre } from "@/lib/queries";
import type { EvenementResume, Paginated } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function EvenementsPage() {
  useTitre("Événements");
  const [params, setParams] = useSearchParams();
  const periode = params.get("periode") === "passes" ? "passes" : "a_venir";
  const page = Number(params.get("page") ?? 1) || 1;
  const q = params.get("q") ?? "";
  const [saisie, setSaisie] = useState(q);
  const qs = new URLSearchParams({ periode, page: String(page), ...(q ? { q } : {}) });
  const requete = usePublic<Paginated<EvenementResume>>(["evenements", qs.toString()], `/evenements/?${qs}`);

  const changer = (maj: Record<string, string | null>) => {
    const p = new URLSearchParams(params);
    for (const [k, v] of Object.entries(maj)) {
      if (v) p.set(k, v);
      else p.delete(k);
    }
    setParams(p);
  };

  return (
    <div className="space-y-6">
      <PageTitre titre="Événements" sousTitre="Cultes, conférences et rencontres ouverts à tous dans les assemblées ABMCI." />
      <div className="flex flex-wrap items-center gap-3">
        <div role="tablist" aria-label="Période" className="inline-flex rounded-lg border border-border bg-surface p-1">
          {[
            ["a_venir", "À venir"],
            ["passes", "Passés"],
          ].map(([v, label]) => (
            <button
              key={v}
              role="tab"
              aria-selected={periode === v}
              className={cn("rounded-md px-3 py-1.5 text-sm font-medium", periode === v ? "bg-accent text-primary" : "text-muted")}
              onClick={() => changer({ periode: v === "a_venir" ? null : v, page: null })}
            >
              {label}
            </button>
          ))}
        </div>
        <form
          role="search"
          className="flex flex-1 gap-2 sm:max-w-sm"
          onSubmit={(ev) => {
            ev.preventDefault();
            changer({ q: saisie.trim() || null, page: null });
          }}
        >
          <Input aria-label="Rechercher un événement" placeholder="Titre, lieu, ville…" value={saisie} onChange={(e) => setSaisie(e.target.value)} />
          <Button type="submit" variant="outline" size="icon" aria-label="Rechercher">
            <Search />
          </Button>
        </form>
      </div>
      <Etat requete={requete}>
        {(d) =>
          d.results.length ? (
            <>
              <div className="grid gap-4 md:grid-cols-2">
                {d.results.map((e) => (
                  <EvenementCarte key={e.code} e={e} />
                ))}
              </div>
              {d.pages > 1 && (
                <nav aria-label="Pagination" className="flex items-center justify-center gap-3">
                  <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => changer({ page: String(page - 1) })}>
                    Précédent
                  </Button>
                  <span className="text-sm text-muted">
                    Page {d.page} sur {d.pages}
                  </span>
                  <Button variant="outline" size="sm" disabled={page >= d.pages} onClick={() => changer({ page: String(page + 1) })}>
                    Suivant
                  </Button>
                </nav>
              )}
            </>
          ) : (
            <EmptyState title={q ? "Aucun événement ne correspond à la recherche" : "Aucun événement publié pour cette période"} />
          )
        }
      </Etat>
    </div>
  );
}

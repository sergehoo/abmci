import { FileText, Music, PlayCircle, Rss, Search } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { Etat } from "@/components/Etat";
import { PageTitre } from "@/components/Section";
import { RechercheTranscriptions } from "./Synthese";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useMediatheque, useTitre } from "@/lib/queries";
import type { ContenuMedia, Paginated, SerieMedia } from "@/lib/types";
import { cn, formatDate } from "@/lib/utils";

const TYPES = [
  ["", "Tout"],
  ["video", "Vidéos"],
  ["audio", "Audio"],
  ["document", "Documents"],
] as const;

export function CarteMedia({ m }: { m: ContenuMedia }) {
  const Icone = m.type === "audio" ? Music : m.type === "document" ? FileText : PlayCircle;
  return (
    <Link to={`/mediatheque/${m.slug}`} className="group overflow-hidden rounded-(--radius-card) border border-border bg-surface hover:shadow-md">
      {m.miniature ? (
        <span className="relative block">
          <img src={m.miniature} alt="" loading="lazy" className="aspect-video w-full object-cover" />
          <Icone className="absolute inset-0 m-auto size-11 text-white opacity-90 drop-shadow" aria-hidden />
        </span>
      ) : (
        <span className="grid aspect-video place-items-center bg-accent">
          <Icone className="size-10 text-primary" aria-hidden />
        </span>
      )}
      <span className="block space-y-1 p-3">
        <span className="text-xs font-medium uppercase tracking-wide text-primary">{m.type_label}</span>
        <span className="line-clamp-2 block font-medium text-foreground group-hover:underline">{m.titre}</span>
        <span className="block text-xs text-subtle">{[m.orateur, m.date ? formatDate(m.date) : null].filter(Boolean).join(" · ")}</span>
      </span>
    </Link>
  );
}

export default function MediathequePage() {
  useTitre("Médiathèque");
  const [params, setParams] = useSearchParams();
  const type = params.get("type") ?? "";
  const serie = params.get("serie") ?? "";
  const q = params.get("q") ?? "";
  const page = Number(params.get("page") ?? 1) || 1;
  const [saisie, setSaisie] = useState(q);
  const qs = new URLSearchParams({ page: String(page), ...(type ? { type } : {}), ...(serie ? { serie } : {}), ...(q ? { q } : {}) });
  const liste = useMediatheque<Paginated<ContenuMedia>>(["liste", qs.toString()], `/?${qs}`);
  const series = useMediatheque<SerieMedia[]>(["series"], "/series/");
  const changer = (maj: Record<string, string | null>) => {
    const p = new URLSearchParams(params);
    for (const [k, v] of Object.entries(maj)) {
      if (v) p.set(k, v);
      else p.delete(k);
    }
    p.delete("page");
    if (maj.page) p.set("page", maj.page);
    setParams(p);
  };
  return (
    <div className="space-y-6">
      <PageTitre titre="Médiathèque" sousTitre="Prédications, enseignements, podcasts et documents de l'ABMCI.">
        <div className="flex flex-wrap gap-2 pt-2">
          <Button variant="outline" asChild>
            <Link to="/predications">
              <PlayCircle /> Dernières vidéos de la chaîne
            </Link>
          </Button>
          <Button variant="ghost" asChild>
            <a href="/mediatheque/podcast.xml">
              <Rss /> Podcast
            </a>
          </Button>
        </div>
      </PageTitre>
      <div className="flex flex-wrap items-center gap-3">
        <div role="tablist" aria-label="Type de contenu" className="inline-flex rounded-lg border border-border bg-surface p-1">
          {TYPES.map(([v, l]) => (
            <button key={v} role="tab" aria-selected={type === v} onClick={() => changer({ type: v || null })}
              className={cn("rounded-md px-3 py-1.5 text-sm font-medium", type === v ? "bg-accent text-primary" : "text-muted")}>
              {l}
            </button>
          ))}
        </div>
        <form role="search" className="flex flex-1 gap-2 sm:max-w-sm" onSubmit={(e) => { e.preventDefault(); changer({ q: saisie.trim() || null }); }}>
          <Input aria-label="Rechercher dans la médiathèque" placeholder="Titre, orateur, passage…" value={saisie} onChange={(e) => setSaisie(e.target.value)} />
          <Button type="submit" variant="outline" size="icon" aria-label="Rechercher"><Search /></Button>
        </form>
      </div>
      {series.data && series.data.length > 0 && (
        <nav aria-label="Séries" className="flex flex-wrap gap-2">
          <button type="button" onClick={() => changer({ serie: null })} className={cn("rounded-full border px-3 py-1 text-sm", !serie ? "border-primary bg-accent text-primary" : "border-border text-muted")}>Toutes les séries</button>
          {series.data.map((s) => (
            <button key={s.slug} type="button" onClick={() => changer({ serie: s.slug })}
              className={cn("rounded-full border px-3 py-1 text-sm", serie === s.slug ? "border-primary bg-accent text-primary" : "border-border text-muted")}>
              {s.titre} <span className="text-xs">({s.contenus})</span>
            </button>
          ))}
        </nav>
      )}
      {q && <RechercheTranscriptions q={q} />}
      <Etat requete={liste}>
        {(d) =>
          d.results.length ? (
            <>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {d.results.map((m) => <CarteMedia key={m.slug} m={m} />)}
              </div>
              {d.pages > 1 && (
                <nav aria-label="Pagination" className="flex items-center justify-center gap-3">
                  <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => changer({ page: String(page - 1) })}>Précédent</Button>
                  <span className="text-sm text-muted">Page {d.page} sur {d.pages}</span>
                  <Button variant="outline" size="sm" disabled={page >= d.pages} onClick={() => changer({ page: String(page + 1) })}>Suivant</Button>
                </nav>
              )}
            </>
          ) : (
            <EmptyState title="Aucun contenu publié pour ces critères" />
          )
        }
      </Etat>
    </div>
  );
}

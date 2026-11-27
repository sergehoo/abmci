import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { CalendarDays, ChevronLeft, ChevronRight, List, Plus, Repeat, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router";
import { DataTable, type Page } from "@/components/data/DataTable";
import { preferredPageSize, useListParams } from "@/components/data/useListParams";
import { Button } from "@/components/ui/button";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useSession } from "@/features/auth/session";
import { api } from "@/lib/api";
import { can } from "@/lib/permissions";
import { useReferentiels } from "@/lib/queries";
import type { EvenementLigne, Ref } from "@/lib/types";
import { cn, formatDate, formatHeure, formatNumber } from "@/lib/utils";

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const moisLong = new Intl.DateTimeFormat("fr-FR", { month: "long", year: "numeric" });
const JOURS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."];

export function useTypesEvenement() {
  return useQuery({
    queryKey: ["evenement-types"],
    queryFn: () => api<{ types: Ref[]; regles: { id: string; name: string }[] }>("/console/evenements/types/"),
    staleTime: 10 * 60_000,
  });
}

/** Calendrier mensuel : les événements de la fenêtre affichée (6 semaines). */
function Calendrier({ eglise }: { eglise: string }) {
  const navigate = useNavigate();
  const [mois, setMois] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); });
  const debut = new Date(mois);
  debut.setDate(1 - ((mois.getDay() + 6) % 7)); // lundi précédant le 1er
  const jours = Array.from({ length: 42 }, (_, i) => { const d = new Date(debut); d.setDate(debut.getDate() + i); return d; });
  const params = new URLSearchParams({ periode: "tous", debut: iso(jours[0]), fin: iso(jours[41]) });
  if (eglise) params.set("eglise", eglise);
  const q = useQuery({
    queryKey: ["evenements-calendrier", params.toString()],
    queryFn: () => api<EvenementLigne[]>(`/console/evenements/?${params}`),
    placeholderData: keepPreviousData,
  });
  const parJour = useMemo(() => {
    const m = new Map<string, EvenementLigne[]>();
    for (const e of q.data ?? []) {
      const k = iso(new Date(e.date_debut));
      m.set(k, [...(m.get(k) ?? []), e]);
    }
    return m;
  }, [q.data]);
  const aujourdhui = iso(new Date());

  return (
    <Card className="overflow-hidden">
      <div className="flex items-center justify-between border-b border-border px-4 py-2.5">
        <h2 className="text-sm font-semibold capitalize">{moisLong.format(mois)}</h2>
        <div className="flex items-center gap-1">
          <Button variant="ghost" size="icon" aria-label="Mois précédent" onClick={() => setMois(new Date(mois.getFullYear(), mois.getMonth() - 1, 1))}><ChevronLeft /></Button>
          <Button variant="ghost" size="sm" onClick={() => { const d = new Date(); setMois(new Date(d.getFullYear(), d.getMonth(), 1)); }}>Aujourd'hui</Button>
          <Button variant="ghost" size="icon" aria-label="Mois suivant" onClick={() => setMois(new Date(mois.getFullYear(), mois.getMonth() + 1, 1))}><ChevronRight /></Button>
        </div>
      </div>
      {q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : (
        <div className={cn("grid grid-cols-7", q.isFetching && "opacity-60")}>
          {JOURS.map((j) => <div key={j} className="border-b border-border px-2 py-1.5 text-center text-xs text-subtle">{j}</div>)}
          {jours.map((d) => {
            const k = iso(d);
            const evs = parJour.get(k) ?? [];
            return (
              <div key={k} className={cn("min-h-24 border-b border-r border-border p-1.5 text-xs [&:nth-child(7n)]:border-r-0",
                d.getMonth() !== mois.getMonth() && "bg-surface-muted/50 text-subtle")}>
                <span className={cn("inline-grid size-6 place-items-center rounded-full", k === aujourdhui && "bg-primary text-primary-fg")}>{d.getDate()}</span>
                <ul className="mt-1 space-y-1">
                  {evs.slice(0, 3).map((e) => (
                    <li key={e.id}>
                      <button type="button" onClick={() => navigate(`/evenements/${e.id}`)} title={`${e.titre} — ${e.eglise?.name ?? ""}`}
                        className="block w-full truncate rounded bg-accent px-1.5 py-0.5 text-left text-[11px] text-primary hover:opacity-80">
                        {formatHeure(e.date_debut)} {e.titre}
                      </button>
                    </li>
                  ))}
                  {evs.length > 3 && <li className="px-1.5 text-[11px] text-subtle">+{evs.length - 3} autre(s)</li>}
                </ul>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}

export function EvenementsPage() {
  const { data: session } = useSession();
  const navigate = useNavigate();
  const ref = useReferentiels();
  const types = useTypesEvenement();
  const list = useListParams({ ordering: "date_debut", pageSize: preferredPageSize() });
  const vue = list.get("vue") || "liste";
  const periode = list.get("periode") || "a_venir";
  const query = new URLSearchParams(list.query);
  query.delete("vue");
  if (!query.get("periode")) query.set("periode", periode);
  if (periode === "passes" && !list.get("ordering")) query.set("ordering", "-date_debut");

  const evts = useQuery({
    queryKey: ["evenements", query.toString()],
    queryFn: ({ signal }) => api<Page<EvenementLigne>>(`/console/evenements/?${query}`, { signal }),
    placeholderData: keepPreviousData,
    enabled: vue === "liste",
  });

  const columns = useMemo<ColumnDef<EvenementLigne, unknown>[]>(() => [
    {
      id: "date_debut", header: "Date", meta: { sortKey: "date_debut" },
      cell: ({ row: { original: e } }) => <div className="whitespace-nowrap"><p className="font-medium text-foreground">{formatDate(e.date_debut)}</p><p className="text-xs text-subtle">{formatHeure(e.date_debut)} – {formatHeure(e.date_fin)}</p></div>,
    },
    {
      id: "titre", header: "Événement", meta: { sortKey: "titre" },
      cell: ({ row: { original: e } }) => (
        <div className="min-w-0">
          <p className="flex items-center gap-1.5 truncate font-medium text-foreground">{e.titre}{e.serie && <Repeat className="size-3.5 text-subtle" aria-label="série récurrente" />}</p>
          <p className="truncate text-xs text-subtle">{e.lieu}</p>
        </div>
      ),
    },
    { id: "eglise", header: "Assemblée", meta: { hideBelow: "md" }, cell: ({ row }) => row.original.eglise?.name ?? "—" },
    { id: "type", header: "Type", meta: { hideBelow: "lg" }, cell: ({ row }) => row.original.type ? <Badge>{row.original.type.name}</Badge> : "—" },
    {
      id: "participants", header: "Participants", meta: { sortKey: "participants", align: "right" },
      cell: ({ row: { original: e } }) => <span>{formatNumber(e.participants ?? 0)}<span className="text-xs text-subtle"> · {formatNumber(e.presents ?? 0)} présents</span></span>,
    },
  ], []);

  return (
    <div className="mx-auto max-w-7xl space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Agenda</h1>
          <p className="text-sm text-muted">Événements des assemblées de votre périmètre, inscriptions et présences.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <div role="group" aria-label="Affichage" className="inline-flex rounded-lg border border-border bg-surface p-0.5">
            <button type="button" aria-pressed={vue === "liste"} onClick={() => list.setFilter("vue", null)}
              className={cn("inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm", vue === "liste" ? "bg-accent font-medium text-primary" : "text-muted")}><List className="size-4" /> Liste</button>
            <button type="button" aria-pressed={vue === "calendrier"} onClick={() => list.setFilter("vue", "calendrier")}
              className={cn("inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm", vue === "calendrier" ? "bg-accent font-medium text-primary" : "text-muted")}><CalendarDays className="size-4" /> Calendrier</button>
          </div>
          {can(session ?? undefined, "evenements.create") && <Button asChild><Link to="/evenements/nouveau"><Plus /> Nouvel événement</Link></Button>}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2" role="search">
        {vue === "liste" && (
          <>
            <div className="relative min-w-56 flex-1 sm:max-w-xs">
              <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" aria-hidden />
              <Input value={list.search} onChange={(e) => list.setSearch(e.target.value)} placeholder="Titre ou lieu…" aria-label="Rechercher un événement" className="h-9 pl-9" />
            </div>
            <Select aria-label="Période" value={periode} onChange={(e) => list.setFilter("periode", e.target.value === "a_venir" ? null : e.target.value)}>
              <option value="a_venir">À venir</option>
              <option value="passes">Passés</option>
              <option value="tous">Tous</option>
            </Select>
            <Select aria-label="Type" value={list.get("type")} onChange={(e) => list.setFilter("type", e.target.value)}>
              <option value="">Tous les types</option>
              {types.data?.types.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
          </>
        )}
        {(ref.data?.eglises_perimetre.length ?? 0) > 1 && (
          <Select aria-label="Assemblée" value={list.get("eglise")} onChange={(e) => list.setFilter("eglise", e.target.value)}>
            <option value="">Toutes les assemblées</option>
            {ref.data!.eglises_perimetre.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
          </Select>
        )}
      </div>

      {vue === "calendrier" ? <Calendrier eglise={list.get("eglise")} /> : evts.isError ? (
        <ErrorState message={evts.error.message} onRetry={() => evts.refetch()} />
      ) : !evts.data && evts.isFetching ? <Skeleton className="h-64" /> : (
        <DataTable columns={columns} page={evts.data} loading={evts.isFetching} ordering={query.get("ordering")!} onOrdering={list.setOrdering}
          onPage={list.setPage} pageSize={list.pageSize} onPageSize={list.setPageSize}
          onRowClick={(e) => navigate(`/evenements/${e.id}`)} rowLabel={(e) => `Ouvrir ${e.titre}`}
          empty={<EmptyState title={periode === "a_venir" ? "Aucun événement à venir" : "Aucun événement"} />} />
      )}
    </div>
  );
}

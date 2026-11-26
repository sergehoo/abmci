import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Download, Plus, RotateCcw, Search, Trash2 } from "lucide-react";
import { useMemo } from "react";
import { Link, useNavigate } from "react-router";
import { DataTable, type Page } from "@/components/data/DataTable";
import { preferredPageSize, useListParams } from "@/components/data/useListParams";
import { Button } from "@/components/ui/button";
import { Badge, Input, Select } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useSession } from "@/features/auth/session";
import { api } from "@/lib/api";
import { can } from "@/lib/permissions";
import { useReferentiels } from "@/lib/queries";
import type { FideleLigne } from "@/lib/types";
import { formatDate } from "@/lib/utils";

function Avatar({ f }: { f: FideleLigne }) {
  const initiales = f.nom.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]).join("").toUpperCase();
  return f.photo ? (
    <img src={f.photo} alt="" className="size-8 rounded-full object-cover" loading="lazy" />
  ) : (
    <span className="grid size-8 place-items-center rounded-full bg-accent text-xs font-semibold text-primary">{initiales || "?"}</span>
  );
}

export function FidelesListPage({ corbeille = false }: { corbeille?: boolean }) {
  const { data: session } = useSession();
  const navigate = useNavigate();
  const ref = useReferentiels();
  const list = useListParams({ ordering: "nom", pageSize: preferredPageSize() });

  const query = new URLSearchParams(list.query);
  if (corbeille) query.set("corbeille", "1");
  const fideles = useQuery({
    queryKey: ["fideles", query.toString()],
    queryFn: ({ signal }) => api<Page<FideleLigne>>(`/console/fideles/?${query}`, { signal }),
    placeholderData: keepPreviousData,
  });

  const columns = useMemo<ColumnDef<FideleLigne, unknown>[]>(
    () => [
      {
        id: "nom",
        header: "Nom",
        meta: { sortKey: "nom" },
        cell: ({ row: { original: f } }) => (
          <div className="flex items-center gap-3">
            <Avatar f={f} />
            <div className="min-w-0">
              <p className="truncate font-medium text-foreground">{f.nom}</p>
              <p className="truncate text-xs text-subtle">{f.email}</p>
            </div>
          </div>
        ),
      },
      { id: "eglise", header: "Assemblée", meta: { sortKey: "eglise", hideBelow: "md" }, cell: ({ row }) => row.original.eglise?.name ?? "—" },
      { id: "departement", header: "Département", meta: { hideBelow: "lg" }, cell: ({ row }) => row.original.departement?.name ?? "—" },
      { id: "statut", header: "Statut", cell: ({ row }) => <Badge>{row.original.statut}</Badge> },
      { id: "phone", header: "Téléphone", meta: { hideBelow: "lg" }, cell: ({ row }) => row.original.phone ?? "—" },
      {
        id: "created_at",
        header: "Inscrit le",
        meta: { sortKey: "created_at", hideBelow: "md" },
        cell: ({ row }) => formatDate(row.original.created_at),
      },
    ],
    [],
  );

  const exportHref = `/api/v2/console/fideles/export/?${(() => {
    const q = new URLSearchParams(query);
    q.delete("page");
    q.delete("page_size");
    return q.toString();
  })()}`;
  const filtres = !!(list.get("q") || list.get("eglise") || list.get("departement") || list.get("statut") || list.get("sexe"));

  return (
    <div className="mx-auto max-w-7xl space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">{corbeille ? "Corbeille des fidèles" : "Fidèles"}</h1>
          <p className="text-sm text-muted">
            {corbeille ? "Fiches retirées du référentiel : elles peuvent être restaurées." : "Référentiel des fidèles de votre périmètre."}
          </p>
        </div>
        <div className="flex gap-2">
          {!corbeille && can(session ?? undefined, "fideles.export") && (
            <Button variant="outline" asChild>
              <a href={exportHref} download>
                <Download /> Exporter (CSV)
              </a>
            </Button>
          )}
          {!corbeille && can(session ?? undefined, "fideles.create") && (
            <Button asChild>
              <Link to="/fideles/nouveau">
                <Plus /> Ajouter
              </Link>
            </Button>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2" role="search">
        <div className="relative min-w-56 flex-1 sm:max-w-sm">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" aria-hidden />
          <Input
            value={list.search}
            onChange={(e) => list.setSearch(e.target.value)}
            placeholder="Nom, e-mail, téléphone…"
            aria-label="Rechercher un fidèle"
            className="h-9 pl-9"
          />
        </div>
        {(ref.data?.eglises_perimetre.length ?? 0) > 1 && (
          <Select aria-label="Assemblée" value={list.get("eglise")} onChange={(e) => list.setFilter("eglise", e.target.value)}>
            <option value="">Toutes les assemblées</option>
            {ref.data!.eglises_perimetre.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
          </Select>
        )}
        <Select aria-label="Département" value={list.get("departement")} onChange={(e) => list.setFilter("departement", e.target.value)}>
          <option value="">Tous les départements</option>
          {ref.data?.departements.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </Select>
        <Select aria-label="Statut" value={list.get("statut")} onChange={(e) => list.setFilter("statut", e.target.value)}>
          <option value="">Tous les statuts</option>
          {ref.data?.statuts.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select>
        <Select aria-label="Sexe" value={list.get("sexe")} onChange={(e) => list.setFilter("sexe", e.target.value)}>
          <option value="">Hommes et femmes</option>
          {ref.data?.sexes.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select>
        {filtres && (
          <Button variant="ghost" size="sm" onClick={() => { list.setSearch(""); list.reset(); }}>
            <RotateCcw /> Réinitialiser
          </Button>
        )}
      </div>

      {fideles.isError ? (
        <ErrorState message={fideles.error.message} onRetry={() => fideles.refetch()} />
      ) : (
        <DataTable
          columns={columns}
          page={fideles.data}
          loading={fideles.isFetching}
          ordering={list.ordering}
          onOrdering={list.setOrdering}
          onPage={list.setPage}
          pageSize={list.pageSize}
          onPageSize={list.setPageSize}
          onRowClick={(f) => navigate(`/fideles/${f.id}`)}
          rowLabel={(f) => `Ouvrir la fiche de ${f.nom}`}
          empty={
            corbeille ? (
              <EmptyState title="La corbeille est vide" />
            ) : (
              <EmptyState title={filtres ? "Aucun fidèle ne correspond" : "Aucun fidèle dans votre périmètre"}>
                {filtres ? "Modifiez la recherche ou les filtres." : undefined}
              </EmptyState>
            )
          }
        />
      )}
      {corbeille && (
        <p className="flex items-center gap-1.5 text-xs text-subtle">
          <Trash2 className="size-3.5" /> Ouvrez une fiche pour la restaurer.
        </p>
      )}
    </div>
  );
}

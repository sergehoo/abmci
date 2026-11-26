import { flexRender, getCoreRowModel, useReactTable, type ColumnDef } from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { cn, formatNumber } from "@/lib/utils";

export type Page<T> = { count: number; page: number; pages: number; page_size: number; results: T[] };

/** Métadonnées de colonne : clé de tri côté serveur, alignement, masquage sur petit écran. */
type Meta = { sortKey?: string; align?: "right"; hideBelow?: "md" | "lg" };

/** Tableau à pagination, tri et filtrage côté serveur (ADM-01 à ADM-04, ADM-10). */
export function DataTable<T>({
  columns,
  page,
  loading,
  ordering,
  onOrdering,
  onPage,
  pageSize,
  onPageSize,
  onRowClick,
  empty,
  rowLabel,
}: {
  columns: ColumnDef<T, unknown>[];
  page?: Page<T>;
  loading: boolean;
  ordering: string;
  onOrdering: (o: string) => void;
  onPage: (p: number) => void;
  pageSize: number;
  onPageSize: (s: number) => void;
  onRowClick?: (row: T) => void;
  empty: ReactNode;
  rowLabel?: (row: T) => string;
}) {
  const table = useReactTable({
    data: page?.results ?? [],
    columns,
    getCoreRowModel: getCoreRowModel(),
    manualPagination: true,
    manualSorting: true,
  });
  const desc = ordering.startsWith("-");
  const key = ordering.replace(/^-/, "");
  const hide = (m?: Meta) => (m?.hideBelow === "md" ? "hidden md:table-cell" : m?.hideBelow === "lg" ? "hidden lg:table-cell" : "");

  return (
    <div className="overflow-hidden rounded-(--radius-card) border border-border bg-surface">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-border bg-surface-muted/60 text-left text-xs text-subtle">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((h) => {
                  const meta = h.column.columnDef.meta as Meta | undefined;
                  const active = meta?.sortKey && meta.sortKey === key;
                  return (
                    <th
                      key={h.id}
                      scope="col"
                      aria-sort={active ? (desc ? "descending" : "ascending") : undefined}
                      className={cn("px-4 py-2.5 font-medium", meta?.align === "right" && "text-right", hide(meta))}
                    >
                      {meta?.sortKey ? (
                        <button
                          type="button"
                          className="inline-flex items-center gap-1 hover:text-foreground"
                          onClick={() => onOrdering(active && !desc ? `-${meta.sortKey}` : meta.sortKey!)}
                        >
                          {flexRender(h.column.columnDef.header, h.getContext())}
                          {active ? (desc ? <ArrowDown className="size-3.5" /> : <ArrowUp className="size-3.5" />) : (
                            <ArrowUpDown className="size-3.5 opacity-40" />
                          )}
                        </button>
                      ) : (
                        flexRender(h.column.columnDef.header, h.getContext())
                      )}
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody className={cn(loading && page && "opacity-60")}>
            {loading && !page
              ? Array.from({ length: 6 }, (_, i) => (
                  <tr key={i} className="border-b border-border last:border-0">
                    {columns.map((_c, j) => (
                      <td key={j} className="px-4 py-3">
                        <Skeleton className="h-4 w-full max-w-40" />
                      </td>
                    ))}
                  </tr>
                ))
              : table.getRowModel().rows.map((row) => (
                  <tr
                    key={row.id}
                    onClick={onRowClick ? () => onRowClick(row.original) : undefined}
                    onKeyDown={onRowClick ? (e) => e.key === "Enter" && onRowClick(row.original) : undefined}
                    tabIndex={onRowClick ? 0 : undefined}
                    aria-label={rowLabel?.(row.original)}
                    className={cn("border-b border-border last:border-0", onRowClick && "cursor-pointer hover:bg-surface-muted")}
                  >
                    {row.getVisibleCells().map((cell) => {
                      const meta = cell.column.columnDef.meta as Meta | undefined;
                      return (
                        <td key={cell.id} className={cn("px-4 py-2.5", meta?.align === "right" && "text-right tabular-nums", hide(meta))}>
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </td>
                      );
                    })}
                  </tr>
                ))}
          </tbody>
        </table>
      </div>
      {page && page.count === 0 && <div className="border-t border-border">{empty}</div>}
      {page && page.count > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-4 py-2.5 text-sm text-muted">
          <span>
            {formatNumber(page.count)} résultat{page.count > 1 ? "s" : ""}
          </span>
          <div className="flex items-center gap-2">
            <Select aria-label="Lignes par page" value={pageSize} onChange={(e) => onPageSize(Number(e.target.value))}>
              {[10, 25, 50, 100].map((n) => (
                <option key={n} value={n}>
                  {n} / page
                </option>
              ))}
            </Select>
            <Button variant="outline" size="icon" aria-label="Page précédente" disabled={page.page <= 1} onClick={() => onPage(page.page - 1)}>
              <ChevronLeft />
            </Button>
            <span className="tabular-nums">
              {page.page} / {page.pages}
            </span>
            <Button variant="outline" size="icon" aria-label="Page suivante" disabled={page.page >= page.pages} onClick={() => onPage(page.page + 1)}>
              <ChevronRight />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

export { EmptyState };

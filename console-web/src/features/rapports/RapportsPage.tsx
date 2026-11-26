import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, Input, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useSession } from "@/features/auth/session";
import { api } from "@/lib/api";
import { can } from "@/lib/permissions";
import type { Rapport } from "@/lib/types";
import { cn, formatDate, formatNumber } from "@/lib/utils";

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

function preset(nom: "mois" | "precedent" | "trimestre" | "annee") {
  const t = new Date();
  if (nom === "mois") return [iso(new Date(t.getFullYear(), t.getMonth(), 1)), iso(t)];
  if (nom === "precedent") return [iso(new Date(t.getFullYear(), t.getMonth() - 1, 1)), iso(new Date(t.getFullYear(), t.getMonth(), 0))];
  if (nom === "trimestre") { const m = Math.floor(t.getMonth() / 3) * 3; return [iso(new Date(t.getFullYear(), m, 1)), iso(t)]; }
  return [iso(new Date(t.getFullYear(), 0, 1)), iso(t)];
}
const PRESETS = [["mois", "Ce mois"], ["precedent", "Mois précédent"], ["trimestre", "Ce trimestre"], ["annee", "Cette année"]] as const;

/** Rapport périodique par assemblée : colonnes limitées aux modules autorisés, export CSV selon les droits. */
export function RapportsPage() {
  const { data: session } = useSession();
  const [[debut, fin], setPeriode] = useState(() => preset("mois"));
  const params = new URLSearchParams({ debut, fin });
  const q = useQuery({
    queryKey: ["rapport-assemblees", params.toString()],
    queryFn: () => api<Rapport>(`/console/rapports/assemblees/?${params}`),
    placeholderData: keepPreviousData,
    enabled: !!debut && !!fin,
  });
  const r = q.data;

  return (
    <div className="mx-auto max-w-7xl space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Rapport d'activité par assemblée</h1>
          <p className="text-sm text-muted">Chiffres réels de la période ; les colonnes dépendent de vos droits.</p>
        </div>
        {can(session ?? undefined, "rapports.export") && r && (
          <Button variant="outline" asChild><a href={`/api/v2/console/rapports/assemblees/?${params}&export=csv`} download><Download /> Exporter (CSV)</a></Button>
        )}
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <div role="group" aria-label="Périodes prédéfinies" className="inline-flex flex-wrap rounded-lg border border-border bg-surface p-0.5">
          {PRESETS.map(([k, l]) => {
            const [d, f] = preset(k);
            const actif = d === debut && f === fin;
            return <button key={k} type="button" aria-pressed={actif} onClick={() => setPeriode([d, f])} className={cn("rounded-md px-3 py-1.5 text-sm", actif ? "bg-accent font-medium text-primary" : "text-muted")}>{l}</button>;
          })}
        </div>
        <label className="text-sm text-muted">Du <Input type="date" value={debut} max={fin} onChange={(e) => setPeriode([e.target.value, fin])} className="inline-block h-9 w-auto" /></label>
        <label className="text-sm text-muted">au <Input type="date" value={fin} min={debut} onChange={(e) => setPeriode([debut, e.target.value])} className="inline-block h-9 w-auto" /></label>
      </div>
      {q.isPending ? <Skeleton className="h-64" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : r && (
        <Card className={cn("overflow-hidden", q.isFetching && "opacity-60")}>
          {r.lignes.length === 0 ? <EmptyState title="Aucune assemblée dans votre périmètre" /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <caption className="sr-only">Activité par assemblée du {formatDate(r.debut)} au {formatDate(r.fin)}</caption>
                <thead className="border-b border-border bg-surface-muted/60 text-xs text-subtle">
                  <tr>
                    <th scope="col" className="px-4 py-2.5 text-left font-medium">Assemblée</th>
                    {r.colonnes.map((c) => <th key={c.code} scope="col" className="px-4 py-2.5 text-right font-medium">{c.label}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {r.lignes.map((l) => (
                    <tr key={l.eglise.id} className="border-b border-border">
                      <th scope="row" className="px-4 py-2 text-left font-medium">{l.eglise.name}</th>
                      {r.colonnes.map((c) => {
                        const v = l[c.code] as number | null;
                        return <td key={c.code} className="px-4 py-2 text-right tabular-nums">{v === null ? <span className="text-subtle" title="Non autorisé pour cette assemblée">—</span> : formatNumber(v)}</td>;
                      })}
                    </tr>
                  ))}
                </tbody>
                <tfoot className="bg-surface-muted/60 font-semibold">
                  <tr>
                    <th scope="row" className="px-4 py-2.5 text-left">Total</th>
                    {r.colonnes.map((c) => <td key={c.code} className="px-4 py-2.5 text-right tabular-nums">{formatNumber(r.totaux[c.code] ?? 0)}</td>)}
                  </tr>
                </tfoot>
              </table>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}

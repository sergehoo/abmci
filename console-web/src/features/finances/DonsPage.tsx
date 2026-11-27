import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { AlertTriangle, Download, HandCoins, Search } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import { cn, formatDateTime, formatMoney } from "@/lib/utils";

type Don = {
  id: number; reference: string; donateur: string; anonyme: boolean; categorie: string; campagne: string | null; eglise: string | null;
  montant: number; devise: string; recurrence: string; statut: string; statut_label: string; cree_le: string; paye_le: string | null; a_verifier: boolean;
};
type Reponse = {
  count: number; page: number; pages: number; results: Don[]; a_verifier: number; peut_exporter: boolean;
  totaux: Record<string, { nombre: number; montant: number }>;
  categories: { id: number; name: string }[]; statuts: { code: string; label: string }[];
};

const COULEURS: Record<string, string> = {
  success: "bg-success/15 text-success", pending: "bg-warning/15 text-warning", failed: "bg-danger/10 text-danger", abandoned: "bg-surface-muted text-subtle",
};

/** Dons et offrandes : filtres, totaux par statut, contrôle des paiements en attente (rapprochement) et export CSV. */
export function DonsPage() {
  const [f, setF] = useState({ statut: "", categorie: "", du: "", au: "", q: "", a_verifier: "" });
  const [page, setPage] = useState(1);
  const params = new URLSearchParams({ ...Object.fromEntries(Object.entries(f).filter(([, v]) => v)), page: String(page) });
  const q = useQuery({ queryKey: ["dons", params.toString()], queryFn: () => api<Reponse>(`/console/finances/dons/?${params}`), placeholderData: keepPreviousData });
  const maj = (k: keyof typeof f, v: string) => { setF({ ...f, [k]: v }); setPage(1); };
  const export_ = new URLSearchParams({ ...Object.fromEntries(Object.entries(f).filter(([, v]) => v)), export: "csv" });
  const d = q.data;
  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><HandCoins className="size-5 text-primary" /> Dons et offrandes</h1>
          <p className="text-sm text-muted">Dîmes, offrandes et dons aux projets payés par Paystack. Les dons anonymes ne montrent jamais le nom du donateur.</p>
        </div>
        {d?.peut_exporter && <Button variant="outline" asChild><a href={`/api/v2/console/finances/dons/?${export_}`} download><Download /> Exporter (CSV)</a></Button>}
      </div>

      {d && (
        <div className="grid gap-3 sm:grid-cols-4">
          {(["success", "pending", "failed", "abandoned"] as const).map((s) => (
            <Card key={s} className="p-4">
              <span className="block text-xs text-subtle">{d.statuts.find((x) => x.code === s)?.label}</span>
              <strong className="text-xl">{formatMoney(d.totaux[s]?.montant ?? 0, "XOF")}</strong>
              <span className="block text-xs text-muted">{d.totaux[s]?.nombre ?? 0} don(s)</span>
            </Card>
          ))}
        </div>
      )}
      {d && d.a_verifier > 0 && (
        <button type="button" onClick={() => maj("a_verifier", f.a_verifier ? "" : "1")}
          className="flex w-full items-center gap-2 rounded-lg bg-warning/10 p-3 text-left text-sm">
          <AlertTriangle className="size-4 text-warning" />
          <span><strong>{d.a_verifier}</strong> paiement(s) en attente depuis plus de 24 h : à rapprocher dans Paystack (paiement abandonné ou confirmation non reçue). {f.a_verifier ? "Afficher tout" : "Les afficher"}</span>
        </button>
      )}

      <Card className="flex flex-wrap items-end gap-3 p-4">
        <label className="min-w-56 flex-1 text-sm">Recherche
          <div className="relative"><Search className="absolute left-2.5 top-2.5 size-4 text-subtle" />
            <Input className="pl-8" placeholder="Référence ou nom du donateur" value={f.q} onChange={(e) => maj("q", e.target.value)} /></div>
        </label>
        <label className="text-sm">Statut
          <Select className="h-10" value={f.statut} onChange={(e) => maj("statut", e.target.value)}>
            <option value="">Tous</option>{d?.statuts.map((s) => <option key={s.code} value={s.code}>{s.label}</option>)}
          </Select>
        </label>
        <label className="text-sm">Nature
          <Select className="h-10" value={f.categorie} onChange={(e) => maj("categorie", e.target.value)}>
            <option value="">Toutes</option>{d?.categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </label>
        <label className="text-sm">Du<Input type="date" value={f.du} onChange={(e) => maj("du", e.target.value)} /></label>
        <label className="text-sm">Au<Input type="date" value={f.au} onChange={(e) => maj("au", e.target.value)} /></label>
      </Card>

      <Card>
        {q.isPending ? <Skeleton className="m-4 h-40" /> : q.isError ? <ErrorState message={q.error.message} /> : !d!.results.length ? (
          <EmptyState title="Aucun don pour ces critères" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-subtle"><tr><th className="px-5 py-2">Date</th><th>Donateur</th><th>Nature</th><th className="text-right">Montant</th><th>Statut</th><th className="pr-5">Référence</th></tr></thead>
              <tbody className="divide-y divide-border">
                {d!.results.map((x) => (
                  <tr key={x.id} className={cn(x.a_verifier && "bg-warning/5")}>
                    <td className="px-5 py-2 whitespace-nowrap">{formatDateTime(x.paye_le ?? x.cree_le)}</td>
                    <td>{x.donateur}{x.eglise && <span className="block text-xs text-subtle">{x.eglise}</span>}</td>
                    <td>{x.categorie}{x.campagne && <span className="block text-xs text-subtle">{x.campagne}</span>}</td>
                    <td className="text-right font-medium whitespace-nowrap">{formatMoney(x.montant, x.devise)}</td>
                    <td><Badge className={COULEURS[x.statut]}>{x.statut_label}</Badge>{x.a_verifier && <span className="ml-1 text-xs text-warning">à vérifier</span>}</td>
                    <td className="pr-5 font-mono text-xs">{x.reference}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {d && d.pages > 1 && (
          <div className="flex items-center justify-between border-t border-border px-5 py-3 text-sm">
            <span className="text-muted">{d.count} don(s) · page {d.page} / {d.pages}</span>
            <div className="flex gap-2">
              <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Précédent</Button>
              <Button variant="outline" size="sm" disabled={page >= d.pages} onClick={() => setPage(page + 1)}>Suivant</Button>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}

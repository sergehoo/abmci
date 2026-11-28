import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookCheck } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Card, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { JourneeLecture, statutBadge } from "@/features/mediatheque/PlansPage";
import { api } from "@/lib/api";
import type { PlanLecture } from "@/lib/types";

/** Validation pastorale des enseignements des plans de lecture (méditations, prières, questions, applications). */
function Relecture({ id, onClose }: { id: number; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["plan-pastoral", id], queryFn: () => api<PlanLecture>(`/console/spiritualite/plans/${id}/pastoral/`) });
  const p = q.data;
  const agir = async (action: "valider" | "renvoyer") => {
    try {
      await api(`/console/spiritualite/plans/${id}/pastoral/`, { method: "POST", body: { action } });
      toast.success(action === "valider" ? "Enseignements validés : ils sont désormais visibles des fidèles." : "Renvoyé à l'équipe de rédaction.");
      qc.invalidateQueries({ queryKey: ["plans-validation"] });
      onClose();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const rediges = (p?.programme ?? []).filter((j) => j.meditation || j.priere || j.question || j.application);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-3xl" title={p?.titre ?? "Relecture"}
      description={p ? `Soumis par ${p.soumis_par ?? "—"} · ${rediges.length} journée(s) avec enseignements` : undefined}
      footer={p?.droits.valider ? <><Button variant="outline" onClick={() => agir("renvoyer")}>Renvoyer en rédaction</Button><Button onClick={() => agir("valider")}>Valider</Button></> : undefined}>
      {q.isPending ? <Skeleton className="h-40" /> : q.isError ? <ErrorState message={q.error.message} /> : (
        <ol className="space-y-3">{rediges.map((j) => <JourneeLecture key={j.numero} j={j} editable={false} />)}</ol>
      )}
    </Dialog>
  );
}

export function PlansValidationPage() {
  const q = useQuery({ queryKey: ["plans-validation"], queryFn: () => api<PlanLecture[]>("/console/spiritualite/plans/validation/") });
  const [ouvert, setOuvert] = useState<number | null>(null);
  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><BookCheck className="size-5 text-primary" /> Validation des plans de lecture</h1>
        <p className="text-sm text-muted">Les méditations, prières, questions et applications ne sont publiées qu'après votre validation (l'auteur ne peut pas valider ses propres textes).</p>
      </div>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-24" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.length ? (
          <ul className="divide-y divide-border">
            {q.data.map((p) => (
              <li key={p.id} className="flex items-center gap-3 px-5 py-3 text-sm">
                <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setOuvert(p.id)}>
                  <span className="block font-medium">{p.titre}</span>
                  <span className="block text-xs text-subtle">{p.jours} jours · soumis par {p.soumis_par ?? "—"} · {p.eglise?.name ?? "National"}</span>
                </button>
                {statutBadge(p)}
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucun plan à valider">Les plans soumis par l'équipe de rédaction apparaîtront ici.</EmptyState>}
      </Card>
      {ouvert !== null && <Relecture id={ouvert} onClose={() => setOuvert(null)} />}
    </div>
  );
}

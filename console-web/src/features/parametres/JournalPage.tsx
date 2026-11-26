import { useQuery } from "@tanstack/react-query";
import { Card, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import type { JournalEntree } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

/** Journal d'audit des paramètres (ADM-07) : rôles, attributions et fonctionnalités. */
export function JournalPage() {
  const q = useQuery({ queryKey: ["journal"], queryFn: () => api<JournalEntree[]>("/console/parametres/journal/") });
  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Journal d'audit</h1>
        <p className="text-sm text-muted">Les 150 dernières modifications des rôles, attributions et fonctionnalités.</p>
      </div>
      {q.isPending ? <Skeleton className="h-64" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : (
        <Card>
          {q.data.length === 0 ? <EmptyState title="Aucune modification enregistrée" /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="border-b border-border text-left text-xs text-subtle">
                  <tr>
                    <th scope="col" className="px-4 py-2.5 font-medium">Date</th>
                    <th scope="col" className="px-4 py-2.5 font-medium">Objet</th>
                    <th scope="col" className="px-4 py-2.5 font-medium">Action</th>
                    <th scope="col" className="px-4 py-2.5 font-medium">Détail</th>
                    <th scope="col" className="px-4 py-2.5 font-medium">Par</th>
                  </tr>
                </thead>
                <tbody>
                  {q.data.map((e, i) => (
                    <tr key={i} className="border-b border-border last:border-0">
                      <td className="px-4 py-2 whitespace-nowrap text-muted">{formatDateTime(e.date)}</td>
                      <td className="px-4 py-2">{e.objet}</td>
                      <td className="px-4 py-2">{e.action}</td>
                      <td className="px-4 py-2">{e.detail}</td>
                      <td className="px-4 py-2 text-muted">{e.par ?? "Système"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}

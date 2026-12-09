import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Card, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { api, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import { cn } from "@/lib/utils";
import { ActionsPratiques, CarteInvitation, type Invitation, REPONSES } from "@/features/invitations/commun";

/** « Mes invitations » de l'espace membre : réponse, modification, agenda, itinéraire, pass. */
export default function InvitationsPage() {
  useTitre("Mes invitations");
  const qc = useQueryClient();
  const [periode, setPeriode] = useState<"a_venir" | "passees">("a_venir");
  const q = useQuery({ queryKey: ["mes-invitations", periode], queryFn: () => api<Invitation[]>(`/invitations/?periode=${periode}`) });
  const repondre = useMutation({
    mutationFn: async ({ id, statut }: { id: number; statut: string }) => { await ensureCsrf(); return api<Invitation>(`/invitations/${id}/reponse/`, { method: "POST", body: { statut } }); },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["mes-invitations"] }); },
  });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold">Mes invitations</h1>
        <div role="tablist" className="flex gap-1">
          {([["a_venir", "À venir"], ["passees", "Passées"]] as const).map(([v, l]) => (
            <button key={v} type="button" role="tab" aria-selected={periode === v} onClick={() => setPeriode(v)} className={cn("rounded-md px-3 py-1.5 text-sm", periode === v ? "bg-primary text-white" : "text-muted hover:bg-surface-muted")}>{l}</button>
          ))}
        </div>
      </div>
      {q.isPending ? <Skeleton className="h-64" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.length === 0 ? (
        <EmptyState title="Aucune invitation">Les invitations de votre église apparaîtront ici.</EmptyState>
      ) : q.data.map((inv) => (
        <div key={inv.id} className="space-y-3">
          <CarteInvitation inv={inv} />
          {inv.peut_repondre && (
            <Card className="flex flex-wrap items-center gap-2 p-4">
              <span className="text-sm font-medium">{inv.statut === "en_attente" ? "Votre réponse :" : "Modifier :"}</span>
              {REPONSES.map((r) => (
                <button key={r.v} type="button" aria-pressed={inv.statut === r.v} disabled={repondre.isPending || inv.statut === r.v}
                  onClick={() => repondre.mutate({ id: inv.id, statut: r.v })}
                  className={cn("inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-semibold", r.classe, inv.statut === r.v && "ring-2 ring-primary ring-offset-2")}>
                  <r.icone className="size-4" /> {r.l}
                </button>
              ))}
              {inv.inscrit && !inv.present && <span className="text-xs text-subtle">Inscrit(e) · la présence se confirme sur place (QR code)</span>}
              {inv.present && <span className="text-xs font-semibold text-success">Présence confirmée</span>}
            </Card>
          )}
          <ActionsPratiques inv={inv} ics={`/api/v2/invitations/${inv.id}/calendrier.ics`} pass={inv.statut === "acceptee" && !inv.termine ? `/api/v2/invitations/${inv.id}/pass.pdf` : undefined} />
        </div>
      ))}
      {repondre.isError && <p role="alert" className="text-sm text-danger">{(repondre.error as Error).message}</p>}
    </div>
  );
}

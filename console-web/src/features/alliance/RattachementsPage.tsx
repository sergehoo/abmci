import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import type { Page } from "@/components/data/DataTable";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/field";
import { Badge, Card, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import type { Rattachement } from "@/lib/types";
import { cn, formatDateTime } from "@/lib/utils";

const ONGLETS = [["en_attente", "En attente"], ["acceptee", "Acceptées"], ["refusee", "Refusées"]] as const;

/** Demandes de rattachement à une assemblée (Alliance ID) : décision par les responsables de l'assemblée. */
export function RattachementsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const [statut, setStatut] = useState<string>("en_attente");
  const [accepter, setAccepter] = useState<Rattachement | null>(null);
  const [refuser, setRefuser] = useState<Rattachement | null>(null);
  const [motif, setMotif] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["rattachements", statut],
    queryFn: () => api<Page<Rattachement>>(`/console/rattachements/?statut=${statut}&page_size=50`),
    placeholderData: keepPreviousData,
  });
  const rafraichir = () => { qc.invalidateQueries({ queryKey: ["rattachements"] }); qc.invalidateQueries({ queryKey: ["fideles"] }); };

  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Demandes de rattachement</h1>
        <p className="text-sm text-muted">Un fidèle demande à rejoindre une assemblée depuis l'application ; son compte et son Alliance ID sont conservés.</p>
      </div>
      <div role="tablist" className="flex gap-1 border-b border-border">
        {ONGLETS.map(([k, l]) => (
          <button key={k} role="tab" type="button" aria-selected={statut === k} onClick={() => setStatut(k)}
            className={cn("-mb-px border-b-2 px-3 py-2 text-sm", statut === k ? "border-primary font-medium text-primary" : "border-transparent text-muted")}>{l}</button>
        ))}
      </div>
      {q.isPending ? <Skeleton className="h-48" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.results.length === 0 ? (
        <Card><EmptyState title={statut === "en_attente" ? "Aucune demande en attente" : "Aucune demande"} /></Card>
      ) : (
        <ul className="space-y-3">
          {q.data.results.map((d) => (
            <li key={d.id}>
              <Card className="flex flex-wrap items-start gap-4 p-4">
                <div className="min-w-0 flex-1">
                  <p className="font-medium">
                    {d.demandeur.fidele ? <Link to={`/fideles/${d.demandeur.fidele}`} className="hover:underline">{d.demandeur.name}</Link> : d.demandeur.name}
                    <span className="ml-2 text-xs font-normal text-subtle">{d.demandeur.email}</span>
                  </p>
                  <p className="mt-1 text-sm text-muted">
                    {d.demandeur.eglise_actuelle ? `${d.demandeur.eglise_actuelle} → ` : "Sans assemblée → "}<strong>{d.eglise.name}</strong> · {formatDateTime(d.created_at)}
                  </p>
                  {d.message && <p className="mt-2 rounded-lg bg-surface-muted px-3 py-2 text-sm">« {d.message} »</p>}
                  {d.statut !== "en_attente" && (
                    <p className="mt-2 text-xs text-subtle">{d.statut_label}{d.traite_par ? ` par ${d.traite_par}` : ""}{d.traite_le ? ` le ${formatDateTime(d.traite_le)}` : ""}{d.motif_refus ? ` — ${d.motif_refus}` : ""}</p>
                  )}
                </div>
                {d.decidable ? (
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" variant="outline" onClick={() => { setMotif(""); setErreur(null); setRefuser(d); }}><X /> Refuser</Button>
                    <Button size="sm" onClick={() => setAccepter(d)}><Check /> Accepter</Button>
                  </div>
                ) : <Badge>{d.statut_label}</Badge>}
              </Card>
            </li>
          ))}
        </ul>
      )}
      <ConfirmDialog open={!!accepter} onOpenChange={(o) => !o && setAccepter(null)} title="Accepter ce rattachement ?"
        message={accepter && <><strong>{accepter.demandeur.name}</strong> sera rattaché(e) à {accepter.eglise.name}{accepter.demandeur.eglise_actuelle ? " (transfert historisé depuis son assemblée actuelle)" : ""}. Le fidèle est prévenu dans l'application.</>}
        confirmLabel="Accepter"
        onConfirm={async () => { await api(`/console/rattachements/${accepter!.id}/accepter/`, { method: "POST" }); rafraichir(); toast.success("Rattachement accepté."); }} />
      <Dialog open={!!refuser} onOpenChange={(o) => !o && setRefuser(null)} title="Refuser la demande"
        description="Le motif est communiqué au demandeur."
        footer={<><Button variant="outline" onClick={() => setRefuser(null)}>Annuler</Button><Button className="bg-danger text-white" onClick={async () => {
          try { await api(`/console/rattachements/${refuser!.id}/refuser/`, { method: "POST", body: { motif } }); rafraichir(); toast.success("Demande refusée."); setRefuser(null); }
          catch (e) { setErreur(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message); }
        }}>Refuser</Button></>}>
        <Field label="Motif" required error={erreur ?? undefined}>{(p) => <Textarea {...p} value={motif} onChange={(e) => setMotif(e.target.value)} />}</Field>
      </Dialog>
    </div>
  );
}

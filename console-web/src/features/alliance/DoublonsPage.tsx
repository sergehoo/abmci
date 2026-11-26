import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link2, Undo2, UserCheck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Badge, Card, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import type { CandidatDoublon, DecisionDoublon, FicheDoublon } from "@/lib/types";
import { cn, formatDate, formatDateTime } from "@/lib/utils";

function Fiche({ f, choisie, onChoisir }: { f: FicheDoublon; choisie?: boolean; onChoisir?: () => void }) {
  const contenu = (
    <>
      <p className="font-medium"><Link to={`/fideles/${f.fidele}`} className="hover:underline">{f.nom}</Link></p>
      <dl className="mt-1 space-y-0.5 text-xs text-muted">
        <div>{f.numero} · {f.eglise ?? "Sans assemblée"}</div>
        <div>{f.email}</div>
        <div>{f.telephone ?? "Pas de téléphone"} · {f.naissance ? `né(e) le ${formatDate(f.naissance)}` : "naissance inconnue"}</div>
        <div>Inscrit le {formatDate(f.inscrit_le)} · {f.derniere_connexion ? `vu le ${formatDate(f.derniere_connexion)}` : "jamais connecté"}</div>
      </dl>
    </>
  );
  return onChoisir ? (
    <button type="button" aria-pressed={choisie} onClick={onChoisir}
      className={cn("w-full rounded-lg border p-3 text-left", choisie ? "border-primary bg-accent" : "border-border hover:border-ring")}>
      {contenu}
      {choisie && <Badge className="mt-2">Compte conservé</Badge>}
    </button>
  ) : <div className="rounded-lg border border-border p-3">{contenu}</div>;
}

/** Comptes suspectés en double (Alliance ID) : décision non destructive et annulable. */
export function DoublonsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["doublons"], queryFn: () => api<CandidatDoublon[]>("/console/alliance-id/doublons/") });
  const decisions = useQuery({ queryKey: ["doublons-decisions"], queryFn: () => api<DecisionDoublon[]>("/console/alliance-id/doublons/decisions/") });
  const [rapprocher, setRapprocher] = useState<CandidatDoublon | null>(null);
  const [principal, setPrincipal] = useState<number | null>(null);
  const [annuler, setAnnuler] = useState<DecisionDoublon | null>(null);
  const rafraichir = () => { qc.invalidateQueries({ queryKey: ["doublons"] }); qc.invalidateQueries({ queryKey: ["doublons-decisions"] }); };
  const decider = async (c: CandidatDoublon, decision: "distincts" | "rapproches", p?: number) => {
    await api("/console/alliance-id/doublons/decision/", { method: "POST", body: { a: c.a.user, b: c.b.user, decision, principal: p } });
    rafraichir();
    toast.success(decision === "distincts" ? "Marqués comme personnes distinctes." : "Comptes rapprochés : le doublon est désactivé.");
  };

  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Doublons Alliance ID</h1>
        <p className="text-sm text-muted">Comptes qui semblent appartenir à la même personne. « Rapprocher » désactive le compte en double et suspend sa carte, sans rien supprimer ; la décision est annulable.</p>
      </div>
      {q.isPending ? <Skeleton className="h-48" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.length === 0 ? (
        <Card><EmptyState title="Aucun doublon suspecté dans votre périmètre" /></Card>
      ) : (
        <ul className="space-y-3">
          {q.data.map((c) => (
            <li key={`${c.a.user}-${c.b.user}`}>
              <Card className="space-y-3 p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge className={c.score >= 80 ? "bg-danger/10 text-danger" : "bg-warning/15 text-warning"}>Indice {c.score}</Badge>
                  {c.raisons.map((r) => <span key={r} className="text-xs text-muted">· {r}</span>)}
                </div>
                <div className="grid gap-3 md:grid-cols-2"><Fiche f={c.a} /><Fiche f={c.b} /></div>
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="outline" onClick={() => decider(c, "distincts").catch((e) => toast.error(e.message))}><UserCheck /> Personnes distinctes</Button>
                  <Button size="sm" onClick={() => { setPrincipal(null); setRapprocher(c); }}><Link2 /> Même personne…</Button>
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}

      <h2 className="pt-4 text-sm font-semibold">Décisions récentes</h2>
      {decisions.data && decisions.data.length > 0 ? (
        <Card className="divide-y divide-border">
          {decisions.data.map((d) => (
            <div key={d.id} className="flex flex-wrap items-center gap-2 px-4 py-2.5 text-sm">
              <span className="flex-1">{d.a} / {d.b} — <span className="text-muted">{d.decision_label}{d.principal ? ` (conservé : ${d.principal})` : ""}</span></span>
              <span className="text-xs text-subtle">{d.par} · {formatDateTime(d.le)}</span>
              <Button size="sm" variant="ghost" onClick={() => setAnnuler(d)}><Undo2 /> Annuler</Button>
            </div>
          ))}
        </Card>
      ) : <p className="text-sm text-muted">Aucune décision.</p>}

      <Dialog open={!!rapprocher} onOpenChange={(o) => !o && setRapprocher(null)} className="max-w-2xl" title="Quel compte conserver ?"
        description="L'autre compte ne pourra plus se connecter et sa carte Alliance ID sera suspendue. Ses données restent intactes."
        footer={<><Button variant="outline" onClick={() => setRapprocher(null)}>Annuler</Button><Button disabled={!principal} onClick={async () => {
          try { await decider(rapprocher!, "rapproches", principal!); setRapprocher(null); } catch (e) { toast.error((e as Error).message); }
        }}>Rapprocher</Button></>}>
        {rapprocher && (
          <div className="grid gap-3 md:grid-cols-2">
            <Fiche f={rapprocher.a} choisie={principal === rapprocher.a.user} onChoisir={() => setPrincipal(rapprocher.a.user)} />
            <Fiche f={rapprocher.b} choisie={principal === rapprocher.b.user} onChoisir={() => setPrincipal(rapprocher.b.user)} />
          </div>
        )}
      </Dialog>
      <ConfirmDialog open={!!annuler} onOpenChange={(o) => !o && setAnnuler(null)} title="Annuler cette décision ?"
        message="Un rapprochement annulé réactive le compte désactivé et sa carte. La paire réapparaîtra dans les suggestions."
        confirmLabel="Annuler la décision"
        onConfirm={async () => { await api(`/console/alliance-id/doublons/decisions/${annuler!.id}/`, { method: "DELETE" }); rafraichir(); toast.success("Décision annulée."); }} />
    </div>
  );
}

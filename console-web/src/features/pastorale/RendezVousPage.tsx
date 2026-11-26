import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Phone, Video } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import type { RendezVousDetail, RendezVousLigne } from "@/lib/types";
import { cn, depuisSaisieLocale, formatDateTime } from "@/lib/utils";

const VUES = [
  ["demandes", "Demandes"],
  ["a_venir", "À venir"],
  ["historique", "Historique"],
] as const;
const TEINTES: Record<string, string> = {
  demande: "bg-warning/15 text-warning",
  confirme: "",
  honore: "bg-success/15 text-success",
  refuse: "bg-surface-muted text-muted",
  annule: "bg-surface-muted text-muted",
  absent: "bg-danger/10 text-danger",
};

type Liste = { count: number; page: number; pages: number; results: RendezVousLigne[]; demandes: number };

function Fiche({ id, onClose }: { id: number; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["rendez-vous", id], queryFn: () => api<RendezVousDetail>(`/console/pastorale/rendez-vous/${id}/`) });
  const [debut, setDebut] = useState("");
  const [duree, setDuree] = useState("45");
  const [mode, setMode] = useState("");
  const [lien, setLien] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  const agir = async (action: string, extra: Record<string, unknown> = {}) => {
    setEnvoi(true);
    setErreur(null);
    try {
      const r = await api<RendezVousDetail>(`/console/pastorale/rendez-vous/${id}/`, { method: "POST", body: { action, note, ...extra } });
      qc.setQueryData(["rendez-vous", id], r);
      qc.invalidateQueries({ queryKey: ["rendez-vous-liste"] });
      toast.success(`Rendez-vous : ${r.statut_label.toLowerCase()}.`);
      setNote("");
    } catch (e) {
      setErreur(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message);
    } finally {
      setEnvoi(false);
    }
  };

  const r = q.data;
  const passe = r?.debut ? new Date(r.debut) <= new Date() : false;
  const lienSaisi = lien ?? r?.lien_visio ?? "";
  const confirmer = () => {
    if (!debut) return setErreur("Choisissez la date et l'heure.");
    const d = depuisSaisieLocale(debut)!;
    const f = new Date(new Date(d).getTime() + Number(duree) * 60_000).toISOString();
    agir("confirmer", { debut: d, fin: f, mode: mode || r!.mode, ...(lienSaisi ? { lien_visio: lienSaisi } : {}) });
  };

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-xl" title={r ? `Rendez-vous de ${r.demandeur}` : "Rendez-vous"}
      description="Contenu confidentiel : chaque consultation est tracée.">
      {q.isPending ? <Skeleton className="h-40" /> : q.isError ? <ErrorState message={q.error.message} /> : r && (
        <div className="space-y-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <Badge className={TEINTES[r.statut]}>{r.statut_label}</Badge>
            <Badge className="bg-surface-muted text-muted">{r.motif_label}</Badge>
            <span className="flex items-center gap-1 text-muted">
              {r.mode === "visio" ? <Video className="size-4" /> : r.mode === "telephone" ? <Phone className="size-4" /> : <CalendarClock className="size-4" />}
              {r.mode_label} · {r.quand}{r.lieu ? ` · ${r.lieu}` : ""}
            </span>
          </div>
          {r.message ? <p className="whitespace-pre-line rounded-lg bg-surface-muted px-3 py-2">{r.message}</p> : <p className="text-muted">Aucune précision donnée.</p>}
          {r.telephone && <p>Téléphone : <a className="font-medium text-primary" href={`tel:${r.telephone}`}>{r.telephone}</a></p>}
          {r.note_pasteur && <p className="text-muted">Message envoyé : {r.note_pasteur}</p>}
          {r.droits.update && (
            <div className="space-y-3 border-t border-border pt-3">
              {r.statut === "demande" && (
                <div className="grid gap-3 sm:grid-cols-3">
                  <Field label="Date et heure" className="sm:col-span-2">{(p) => <Input {...p} type="datetime-local" value={debut} onChange={(e) => setDebut(e.target.value)} />}</Field>
                  <Field label="Durée">{(p) => <Select {...p} className="h-10 w-full" value={duree} onChange={(e) => setDuree(e.target.value)}>{["30", "45", "60", "90"].map((d) => <option key={d} value={d}>{d} min</option>)}</Select>}</Field>
                  <Field label="Mode">{(p) => <Select {...p} className="h-10 w-full" value={mode || r.mode} onChange={(e) => setMode(e.target.value)}><option value="sur_place">Sur place</option><option value="telephone">Téléphone</option><option value="visio">Visio</option></Select>}</Field>
                </div>
              )}
              {((mode || r.mode) === "visio") && ["demande", "confirme"].includes(r.statut) && (
                <Field label="Lien de visio (https)">{(p) => <Input {...p} type="url" placeholder="https://meet…" value={lienSaisi} onChange={(e) => setLien(e.target.value)} />}</Field>
              )}
              {["demande", "confirme"].includes(r.statut) && (
                <Field label="Message au demandeur (facultatif)">{(p) => <Textarea {...p} rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />}</Field>
              )}
              {erreur && <p role="alert" className="text-danger">{erreur}</p>}
              <div className="flex flex-wrap gap-2">
                {r.statut === "demande" && <Button onClick={confirmer} disabled={envoi}>Confirmer</Button>}
                {r.statut === "demande" && <Button variant="outline" onClick={() => agir("refuser")} disabled={envoi}>Décliner</Button>}
                {r.statut === "confirme" && r.mode === "visio" && <Button variant="outline" onClick={() => agir("lien", { lien_visio: lienSaisi })} disabled={envoi}>Enregistrer le lien</Button>}
                {r.statut === "confirme" && !passe && <Button variant="ghost" className="text-danger" onClick={() => agir("annuler")} disabled={envoi}>Annuler le rendez-vous</Button>}
                {r.statut === "confirme" && passe && <Button onClick={() => agir("honorer")} disabled={envoi}>Rendez-vous honoré</Button>}
                {r.statut === "confirme" && passe && <Button variant="outline" onClick={() => agir("absent")} disabled={envoi}>Absence</Button>}
              </div>
            </div>
          )}
        </div>
      )}
    </Dialog>
  );
}

export function RendezVousPage() {
  const [vue, setVue] = useState<(typeof VUES)[number][0]>("demandes");
  const [mes, setMes] = useState(false);
  const [page, setPage] = useState(1);
  const [ouvert, setOuvert] = useState<number | null>(null);
  const q = useQuery({
    queryKey: ["rendez-vous-liste", vue, mes, page],
    queryFn: () => api<Liste>(`/console/pastorale/rendez-vous/?vue=${vue}&page=${page}${mes ? "&mes=1" : ""}`),
  });
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><CalendarClock className="size-5 text-primary" /> Rendez-vous pastoraux</h1>
        <p className="text-sm text-muted">Demandes des fidèles et rendez-vous réservés sur vos disponibilités. Les précisions données restent confidentielles.</p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <div role="tablist" className="inline-flex rounded-lg border border-border bg-surface p-1">
          {VUES.map(([v, l]) => (
            <button key={v} role="tab" aria-selected={vue === v} onClick={() => { setVue(v); setPage(1); }}
              className={cn("rounded-md px-3 py-1.5 text-sm font-medium", vue === v ? "bg-accent text-primary" : "text-muted")}>
              {l}{v === "demandes" && q.data?.demandes ? <span className="ml-1.5 rounded-full bg-warning/20 px-1.5 text-xs">{q.data.demandes}</span> : null}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-(--primary)" checked={mes} onChange={(e) => setMes(e.target.checked)} /> Mes rendez-vous seulement</label>
      </div>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-32" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.results.length ? (
          <ul className="divide-y divide-border">
            {q.data.results.map((r) => (
              <li key={r.id}>
                <button type="button" onClick={() => setOuvert(r.id)} className="flex w-full flex-wrap items-center gap-3 px-5 py-3 text-left hover:bg-surface-muted">
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium text-foreground">{r.demandeur}</span>
                    <span className="block text-xs text-subtle">{r.motif_label} · {r.mode_label} · {r.debut ? r.quand : `demandé le ${formatDateTime(r.created_at)}`}{r.pasteur ? ` · ${r.pasteur}` : ""}</span>
                  </span>
                  <span className="text-xs text-muted">{r.eglise.name}</span>
                  <Badge className={TEINTES[r.statut]}>{r.statut_label}</Badge>
                </button>
              </li>
            ))}
          </ul>
        ) : <EmptyState title={vue === "demandes" ? "Aucune demande en attente" : "Aucun rendez-vous"} />}
      </Card>
      {q.data && q.data.pages > 1 && (
        <div className="flex items-center justify-end gap-2 text-sm">
          <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Précédent</Button>
          <span>Page {q.data.page} / {q.data.pages}</span>
          <Button variant="outline" size="sm" disabled={page >= q.data.pages} onClick={() => setPage(page + 1)}>Suivant</Button>
        </div>
      )}
      {ouvert !== null && <Fiche id={ouvert} onClose={() => setOuvert(null)} />}
    </div>
  );
}

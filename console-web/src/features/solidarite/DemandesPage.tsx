import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Download, HandHeart } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/features/auth/session";
import { api, ApiError } from "@/lib/api";
import { can } from "@/lib/permissions";
import type { DemandeAideDetail, DemandeAideLigne, StatsSolidarite } from "@/lib/types";
import { cn, formatDate, formatDateTime, formatNumber } from "@/lib/utils";

const TEINTES: Record<string, string> = {
  deposee: "bg-warning/15 text-warning", instruction: "", validee: "bg-success/15 text-success",
  attribuee: "bg-success/15 text-success", refusee: "bg-surface-muted text-muted", cloturee: "bg-surface-muted text-muted",
};
type Liste = { count: number; page: number; pages: number; results: DemandeAideLigne[]; a_instruire: number };

function Fiche({ id, onClose }: { id: number; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["demande-aide", id], queryFn: () => api<DemandeAideDetail>(`/console/solidarite/demandes/${id}/`) });
  const [f, setF] = useState({ texte: "", aide: "", montant: "", date: "", visible: false });
  const [erreur, setErreur] = useState<string | null>(null);
  const agir = async (action: string) => {
    setErreur(null);
    try {
      const r = await api<DemandeAideDetail>(`/console/solidarite/demandes/${id}/`, {
        method: "POST",
        body: { action, texte: f.texte, aide_accordee: f.aide, montant: f.montant ? Number(f.montant) : null, visible: f.visible, ...(f.date ? { date: f.date } : {}) },
      });
      qc.setQueryData(["demande-aide", id], r);
      qc.invalidateQueries({ queryKey: ["demandes-aide"] });
      setF({ texte: "", aide: "", montant: "", date: "", visible: false });
      toast.success(`Dossier ${r.numero} : ${r.statut_label.toLowerCase()}.`);
    } catch (e) {
      setErreur(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message);
    }
  };
  const d = q.data;
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-3xl" title={d ? `Dossier ${d.numero}` : "Dossier"}
      description="Confidentiel : chaque consultation est tracée ; le bénéficiaire ne voit que les messages qui lui sont destinés.">
      {q.isPending ? <Skeleton className="h-40" /> : q.isError ? <ErrorState message={q.error.message} /> : d && (
        <div className="space-y-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold">{d.beneficiaire.nom}</span>
            {d.telephone && <a href={`tel:${d.telephone}`} className="text-primary">{d.telephone}</a>}
            <Badge className={TEINTES[d.statut]}>{d.statut_label}</Badge>
            <Badge className="bg-surface-muted text-muted">{d.type_label}</Badge>
            {d.urgence && <Badge className="bg-danger/10 text-danger">Urgent</Badge>}
          </div>
          <p className="whitespace-pre-line rounded-lg bg-surface-muted px-3 py-2">{d.situation}</p>
          <p className="text-muted">{[d.personnes_foyer && `${d.personnes_foyer} personne(s) au foyer`, d.montant_demande && `montant demandé : ${formatNumber(d.montant_demande)}`, d.consentement_temoignage && "accepte un témoignage anonymisé"].filter(Boolean).join(" · ")}</p>
          {d.avis && <p><span className="font-medium">Avis d'instruction : </span>{d.avis}</p>}
          {d.aide_accordee && <p><span className="font-medium">Aide accordée : </span>{d.aide_accordee}{d.montant_accorde ? ` (${formatNumber(d.montant_accorde)})` : ""} — remis : {formatNumber(d.total_remis)}</p>}
          {d.attributions.length > 0 && (
            <ul className="list-disc pl-5 text-muted">{d.attributions.map((a) => <li key={a.id}>{formatDate(a.date)} — {a.nature}{a.montant ? ` (${formatNumber(a.montant)})` : ""}{a.remis_par ? `, par ${a.remis_par}` : ""}</li>)}</ul>
          )}
          <details>
            <summary className="cursor-pointer font-medium">Journal du dossier ({d.etapes.length})</summary>
            <ol className="mt-2 space-y-1 text-muted">{d.etapes.map((e, i) => <li key={i}>{formatDateTime(e.date)} — {e.texte}{e.auteur ? ` (${e.auteur})` : ""}{e.visible ? " · visible du bénéficiaire" : ""}</li>)}</ol>
          </details>
          {d.droits.update && d.statut !== "cloturee" && (
            <div className="space-y-3 border-t border-border pt-3">
              {["validee", "attribuee"].includes(d.statut) || (d.droits.manage && ["deposee", "instruction"].includes(d.statut)) ? (
                <div className="grid gap-2 sm:grid-cols-3">
                  <Input aria-label="Aide (nature)" placeholder={d.aide_accordee || "Nature de l'aide (ex. vivres pour 1 mois)"} value={f.aide} onChange={(e) => setF({ ...f, aide: e.target.value })} className="sm:col-span-2" />
                  <Input aria-label="Montant" type="number" min={0} placeholder="Montant" value={f.montant} onChange={(e) => setF({ ...f, montant: e.target.value })} />
                  {["validee", "attribuee"].includes(d.statut) && <Input aria-label="Date de remise" type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} />}
                </div>
              ) : null}
              <Field label="Texte (avis, message au bénéficiaire, note)">{(p) => <Textarea {...p} rows={2} value={f.texte} onChange={(e) => setF({ ...f, texte: e.target.value })} />}</Field>
              <label className="flex items-center gap-2"><input type="checkbox" className="size-4 accent-(--primary)" checked={f.visible} onChange={(e) => setF({ ...f, visible: e.target.checked })} /> Note visible du bénéficiaire</label>
              {erreur && <p role="alert" className="text-danger">{erreur}</p>}
              <div className="flex flex-wrap gap-2">
                {["deposee", "instruction"].includes(d.statut) && d.statut === "deposee" && <Button onClick={() => agir("prendre")}>Prendre en charge</Button>}
                {["deposee", "instruction"].includes(d.statut) && <Button variant="outline" onClick={() => agir("avis")} disabled={!f.texte.trim()}>Enregistrer l'avis</Button>}
                {d.droits.manage && ["deposee", "instruction"].includes(d.statut) && <Button onClick={() => agir("valider")} disabled={!f.aide.trim()}>Accorder</Button>}
                {d.droits.manage && ["deposee", "instruction"].includes(d.statut) && <Button variant="outline" onClick={() => agir("refuser")}>Ne pas retenir</Button>}
                {["validee", "attribuee"].includes(d.statut) && <Button onClick={() => agir("attribuer")}>Enregistrer une remise</Button>}
                <Button variant="ghost" onClick={() => agir("note")} disabled={!f.texte.trim()}>Ajouter une note</Button>
                {["attribuee", "refusee", "validee"].includes(d.statut) && <Button variant="ghost" onClick={() => agir("cloturer")}>Clôturer</Button>}
              </div>
            </div>
          )}
        </div>
      )}
    </Dialog>
  );
}

export function DemandesPage() {
  const session = useSession().data ?? undefined;
  const [vue, setVue] = useState("en_cours");
  const [type, setType] = useState("");
  const [page, setPage] = useState(1);
  const [ouvert, setOuvert] = useState<number | null>(null);
  const params = new URLSearchParams({ page: String(page), ...(vue === "a_instruire" ? { statut: "deposee" } : vue === "en_cours" ? { vue: "en_cours" } : {}), ...(type ? { type } : {}) });
  const q = useQuery({ queryKey: ["demandes-aide", params.toString()], queryFn: () => api<Liste>(`/console/solidarite/demandes/?${params}`) });
  const stats = useQuery({ queryKey: ["solidarite-stats"], queryFn: () => api<StatsSolidarite>("/console/solidarite/statistiques/") });
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><HandHeart className="size-5 text-primary" /> Demandes d'aide</h1>
          <p className="text-sm text-muted">Instruction, décision, remise et suivi des aides (alimentaire, scolaire, santé…). Identité des bénéficiaires protégée.</p>
        </div>
        {can(session, "solidarite.export") && <Button variant="outline" asChild><a href="/api/v2/console/solidarite/demandes/?export=csv" download><Download /> Export anonymisé</a></Button>}
      </div>
      {stats.data && (
        <div className="grid gap-3 sm:grid-cols-4">
          {[["À instruire", stats.data.par_statut.deposee ?? 0], ["Aides remises", stats.data.remises], ["Montant remis", formatNumber(stats.data.montant_remis)], ["Foyers aidés", stats.data.foyers_aides]].map(([l, v]) => (
            <Card key={String(l)} className="px-4 py-3"><p className="text-xs text-subtle">{l}</p><p className="text-lg font-semibold">{v}</p></Card>
          ))}
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        <div role="tablist" className="inline-flex rounded-lg border border-border bg-surface p-1">
          {[["a_instruire", `À instruire${q.data ? ` (${q.data.a_instruire})` : ""}`], ["en_cours", "En cours"], ["toutes", "Toutes"]].map(([v, l]) => (
            <button key={v} role="tab" aria-selected={vue === v} onClick={() => { setVue(v); setPage(1); }} className={cn("rounded-md px-3 py-1.5 text-sm font-medium", vue === v ? "bg-accent text-primary" : "text-muted")}>{l}</button>
          ))}
        </div>
        <Select aria-label="Type d'aide" value={type} onChange={(e) => { setType(e.target.value); setPage(1); }}>
          <option value="">Tous types</option>
          {[["alimentaire", "Aide alimentaire"], ["scolaire", "Aide scolaire"], ["sante", "Santé"], ["logement", "Logement"], ["famille", "Soutien familial"], ["emploi", "Insertion professionnelle"], ["autre", "Autre"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </Select>
      </div>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-24" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.results.length ? (
          <ul className="divide-y divide-border">
            {q.data.results.map((d) => (
              <li key={d.id}>
                <button type="button" onClick={() => setOuvert(d.id)} className="flex w-full flex-wrap items-center gap-3 px-5 py-3 text-left text-sm hover:bg-surface-muted">
                  {d.urgence && <AlertTriangle className="size-4 text-danger" aria-label="Urgent" />}
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium text-foreground">{d.numero} — {d.beneficiaire.nom}</span>
                    <span className="block text-xs text-subtle">{d.type_label} · {formatDate(d.created_at)}{d.instructeur ? ` · suivi par ${d.instructeur}` : ""} · {d.eglise.name}</span>
                  </span>
                  <Badge className={TEINTES[d.statut]}>{d.statut_label}</Badge>
                </button>
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucune demande" />}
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

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Pencil, Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/field";
import { Badge, Card, CardHeader, CardTitle, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import type { DroitsFormation, FormationLigne, SessionLigne } from "@/lib/types";
import { formatDate } from "@/lib/utils";
import { FormationDialog } from "./FormationsPage";

type FormationDetail = FormationLigne & { formateur: string | null; droits: DroitsFormation; sessions: SessionLigne[] };
const STATUTS = [["planifiee", "Planifiée"], ["en_cours", "En cours"], ["terminee", "Terminée"], ["annulee", "Annulée"]] as const;

export function SessionDialog({ formationId, session, open, onOpenChange }: { formationId: number; session: SessionLigne | null; open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [s, setS] = useState({ nom: "", date_debut: "", date_fin: "", lieu: "", capacite_max: "20", statut: "planifiee", notes: "" });
  const [erreur, setErreur] = useState<string | null>(null);
  useEffect(() => {
    if (open) {
      setErreur(null);
      setS({ nom: session?.nom ?? "", date_debut: session?.date_debut ?? "", date_fin: session?.date_fin ?? "", lieu: session?.lieu ?? "",
        capacite_max: String(session?.capacite_max ?? 20), statut: session?.statut ?? "planifiee", notes: session?.notes ?? "" });
    }
  }, [open, session]);
  const envoyer = async () => {
    if (!s.nom.trim() || !s.date_debut) return setErreur("Nom et date de début obligatoires.");
    try {
      await api(session ? `/console/sessions/${session.id}/` : `/console/formations/${formationId}/sessions/`, {
        method: session ? "PATCH" : "POST", body: { ...s, date_fin: s.date_fin || null, capacite_max: Number(s.capacite_max) || 0 },
      });
      qc.invalidateQueries({ queryKey: ["formation", formationId] });
      qc.invalidateQueries({ queryKey: ["session"] });
      toast.success(session ? "Session enregistrée." : "Session créée.");
      onOpenChange(false);
    } catch (e) { setErreur(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message); }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={session ? `Session — ${session.nom}` : "Nouvelle session"}
      footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button onClick={envoyer}>Enregistrer</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Nom" required hint="Ex. Promo septembre 2026" className="sm:col-span-2">{(p) => <Input {...p} value={s.nom} onChange={(e) => setS({ ...s, nom: e.target.value })} />}</Field>
        <Field label="Début" required>{(p) => <Input {...p} type="date" value={s.date_debut} onChange={(e) => setS({ ...s, date_debut: e.target.value })} />}</Field>
        <Field label="Fin">{(p) => <Input {...p} type="date" value={s.date_fin} onChange={(e) => setS({ ...s, date_fin: e.target.value })} />}</Field>
        <Field label="Lieu">{(p) => <Input {...p} value={s.lieu} onChange={(e) => setS({ ...s, lieu: e.target.value })} />}</Field>
        <Field label="Capacité">{(p) => <Input {...p} type="number" min={0} value={s.capacite_max} onChange={(e) => setS({ ...s, capacite_max: e.target.value })} />}</Field>
        <Field label="Statut">{(p) => <Select {...p} className="h-10 w-full" value={s.statut} onChange={(e) => setS({ ...s, statut: e.target.value })}>{STATUTS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>}</Field>
        <Field label="Notes" className="sm:col-span-2">{(p) => <Textarea {...p} rows={2} value={s.notes} onChange={(e) => setS({ ...s, notes: e.target.value })} />}</Field>
        {erreur && <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger sm:col-span-2">{erreur}</p>}
      </div>
    </Dialog>
  );
}

export function FormationPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const [edition, setEdition] = useState(false);
  const [session, setSession] = useState(false);
  const q = useQuery({ queryKey: ["formation", id], queryFn: () => api<FormationDetail>(`/console/formations/${id}/`) });
  const themes = useQuery({ queryKey: ["formations", ""], queryFn: () => api<{ themes: { id: string; name: string }[] }>("/console/formations/") });

  if (q.isPending) return <Skeleton className="mx-auto h-64 max-w-5xl" />;
  if (q.isError) return <div className="mx-auto max-w-lg py-10"><ErrorState message={q.error.message} onRetry={() => q.refetch()} /></div>;
  const f = q.data;

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <Link to="/formations" className="inline-flex items-center gap-1 text-sm text-muted hover:text-foreground"><ArrowLeft className="size-4" /> Formations</Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">{f.nom}</h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted">
            <Badge>{f.theme_label}</Badge>
            {f.duree_mois > 0 && <span>{f.duree_mois} mois</span>}
            {f.format && <span>· {f.format}</span>}
            {!f.actif && <Badge className="bg-surface-muted text-subtle">Non proposé</Badge>}
          </div>
          {f.description && <p className="mt-3 max-w-2xl text-sm whitespace-pre-line text-muted">{f.description}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          {f.droits.catalogue && <Button variant="outline" onClick={() => setEdition(true)}><Pencil /> Modifier</Button>}
          {f.droits.creer && <Button onClick={() => setSession(true)}><Plus /> Nouvelle session</Button>}
        </div>
      </div>
      <Card>
        <CardHeader><CardTitle>Sessions</CardTitle></CardHeader>
        {f.sessions.length === 0 ? <EmptyState title="Aucune session programmée" /> : (
          <ul className="divide-y divide-border">
            {f.sessions.map((s) => (
              <li key={s.id}>
                <button type="button" onClick={() => navigate(`/formations/sessions/${s.id}`)} className="flex w-full flex-wrap items-center gap-x-4 gap-y-1 px-5 py-3 text-left hover:bg-surface-muted">
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">{s.nom}</span>
                    <span className="block text-xs text-subtle">{formatDate(s.date_debut)}{s.date_fin ? ` → ${formatDate(s.date_fin)}` : ""}{s.lieu ? ` · ${s.lieu}` : ""}</span>
                  </span>
                  <Badge>{s.statut_label}</Badge>
                  <span className="text-sm text-muted">{s.inscrits ?? 0} inscrit(s) · {s.places_restantes} place(s)</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>
      {themes.data && <FormationDialog open={edition} onOpenChange={setEdition} formation={f} themes={themes.data.themes} />}
      <SessionDialog open={session} onOpenChange={setSession} formationId={f.id} session={null} />
    </div>
  );
}

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Megaphone, Plus, Users } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Switch, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/features/auth/session";
import { api, ApiError } from "@/lib/api";
import { can } from "@/lib/permissions";
import type { MissionConsole } from "@/lib/types";
import { cn, depuisSaisieLocale, formatDateTime } from "@/lib/utils";

const TYPES = [["accueil", "Accueil"], ["visite", "Visites"], ["don_sang", "Don de sang"], ["logistique", "Logistique"], ["enseignement", "Enseignement"], ["solidarite", "Distribution solidaire"], ["technique", "Son, image, numérique"], ["autre", "Autre"]] as const;
type Liste = { count: number; results: MissionConsole[]; droits: { create: boolean; national: boolean } };

function Creation({ national, onClose }: { national: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const session = useSession().data ?? undefined;
  const eglises = (session?.eglises ?? []).filter((e) => can(session, "solidarite.create", e.id));
  const [f, setF] = useState({ titre: "", type: "accueil", description: "", competences: "", eglise: national ? "" : String(eglises[0]?.id ?? ""), lieu: "", debut: "", fin: "", places: "5", publiee: true });
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const creer = async () => {
    setErreurs({});
    try {
      await api("/console/benevolat/missions/", { method: "POST", body: { ...f, eglise: f.eglise ? Number(f.eglise) : null, places: Number(f.places), debut: depuisSaisieLocale(f.debut), fin: depuisSaisieLocale(f.fin) } });
      qc.invalidateQueries({ queryKey: ["missions"] });
      toast.success("Mission créée.");
      onClose();
    } catch (e) {
      setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message });
    }
  };
  const t = (k: keyof typeof f) => ({ value: f[k] as string, onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value }) });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-2xl" title="Nouvelle mission bénévole"
      footer={<><Button variant="outline" onClick={onClose}>Annuler</Button><Button onClick={creer} disabled={!f.titre.trim() || !f.debut || !f.fin}>Créer</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Titre" required error={erreurs.titre} className="sm:col-span-2">{(p) => <Input {...p} maxLength={160} {...t("titre")} />}</Field>
        <Field label="Type">{(p) => <Select {...p} className="h-10 w-full" {...t("type")}>{TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select>}</Field>
        <Field label="Assemblée">{(p) => <Select {...p} className="h-10 w-full" {...t("eglise")}>{national && <option value="">Toutes (national)</option>}{eglises.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</Select>}</Field>
        <Field label="Début" required error={erreurs.debut}>{(p) => <Input {...p} type="datetime-local" {...t("debut")} />}</Field>
        <Field label="Fin" required error={erreurs.fin}>{(p) => <Input {...p} type="datetime-local" {...t("fin")} />}</Field>
        <Field label="Lieu">{(p) => <Input {...p} maxLength={200} {...t("lieu")} />}</Field>
        <Field label="Places">{(p) => <Input {...p} type="number" min={1} {...t("places")} />}</Field>
        <Field label="Compétences souhaitées" className="sm:col-span-2" hint="Sert aussi à cibler la mobilisation (ex. infirmier, son, cuisine)">{(p) => <Input {...p} maxLength={300} {...t("competences")} />}</Field>
        <Field label="Description" className="sm:col-span-2">{(p) => <Textarea {...p} rows={3} {...t("description")} />}</Field>
        <span className="flex items-center gap-2 text-sm"><Switch checked={f.publiee} onChange={(v) => setF({ ...f, publiee: v })} label="Publiée" /> Publiée</span>
        {erreurs.detail && <p role="alert" className="text-sm text-danger sm:col-span-2">{erreurs.detail}</p>}
      </div>
    </Dialog>
  );
}

function Detail({ id, onClose }: { id: number; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["mission", id], queryFn: () => api<MissionConsole>(`/console/benevolat/missions/${id}/`) });
  const [competence, setCompetence] = useState("");
  const m = q.data;
  const statut = async (engagement: number, s: string) => {
    try {
      await api(`/console/benevolat/missions/${id}/benevoles/${engagement}/`, { method: "PATCH", body: { statut: s } });
      qc.invalidateQueries({ queryKey: ["mission", id] });
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const mobiliser = async () => {
    try {
      const r = await api<{ sollicites: number }>(`/console/benevolat/missions/${id}/mobiliser/`, { method: "POST", body: { competence } });
      toast.success(`${r.sollicites} bénévole(s) sollicité(s).`);
      qc.invalidateQueries({ queryKey: ["mission", id] });
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const annuler = async () => {
    await api(`/console/benevolat/missions/${id}/`, { method: "PATCH", body: { annulee: true } });
    qc.invalidateQueries({ queryKey: ["mission", id] });
    qc.invalidateQueries({ queryKey: ["missions"] });
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-3xl" title={m?.titre ?? "Mission"}
      description={m ? `${formatDateTime(m.debut)} · ${m.engages}/${m.places} engagé(s)${m.lieu ? ` · ${m.lieu}` : ""}` : undefined}>
      {q.isPending ? <Skeleton className="h-40" /> : q.isError ? <ErrorState message={q.error.message} /> : m && (
        <div className="space-y-4 text-sm">
          {m.droits.update && !m.annulee && (
            <div className="flex flex-wrap items-end gap-2 rounded-lg bg-surface-muted p-3">
              <Field label="Mobiliser les bénévoles disponibles" hint={m.derniere_mobilisation ? `Dernière sollicitation : ${formatDateTime(m.derniere_mobilisation)}` : "Une sollicitation par 24 h"}>
                {(p) => <Input {...p} placeholder="Compétence (facultatif)" value={competence} onChange={(e) => setCompetence(e.target.value)} />}
              </Field>
              <Button onClick={mobiliser}><Megaphone /> Solliciter</Button>
              <Button variant="ghost" className="ml-auto text-danger" onClick={annuler}>Annuler la mission</Button>
            </div>
          )}
          {m.annulee && <Badge className="bg-danger/10 text-danger">Mission annulée</Badge>}
          {m.benevoles?.length ? (
            <ul className="divide-y divide-border">
              {m.benevoles.map((b) => (
                <li key={b.id} className="flex flex-wrap items-center gap-3 py-2">
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">{b.nom}</span>
                    <span className="block text-xs text-subtle">{b.telephone}{b.message ? ` · « ${b.message} »` : ""}</span>
                  </span>
                  <Badge className={cn(b.statut === "annule" && "bg-surface-muted text-muted")}>{b.statut_label}</Badge>
                  {m.droits.update && b.statut !== "annule" && (
                    <Select aria-label={`Statut de ${b.nom}`} value="" onChange={(e) => e.target.value && statut(b.id, e.target.value)}>
                      <option value="">Changer…</option><option value="confirme">Confirmer</option><option value="present">Présent</option><option value="absent">Absent</option>
                    </Select>
                  )}
                </li>
              ))}
            </ul>
          ) : <EmptyState title="Aucun bénévole engagé pour l'instant" />}
        </div>
      )}
    </Dialog>
  );
}

export function BenevolatPage() {
  const q = useQuery({ queryKey: ["missions"], queryFn: () => api<Liste>("/console/benevolat/missions/?page_size=100") });
  const [creation, setCreation] = useState(false);
  const [ouvert, setOuvert] = useState<number | null>(null);
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><Users className="size-5 text-primary" /> Bénévolat</h1>
          <p className="text-sm text-muted">Missions, engagements, présences et mobilisation des bénévoles (profils acceptant d'être sollicités).</p>
        </div>
        {q.data?.droits.create && <Button onClick={() => setCreation(true)}><Plus /> Nouvelle mission</Button>}
      </div>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-24" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.results.length ? (
          <ul className="divide-y divide-border">
            {q.data.results.map((m) => (
              <li key={m.id}>
                <button type="button" onClick={() => setOuvert(m.id)} className="flex w-full flex-wrap items-center gap-3 px-5 py-3 text-left text-sm hover:bg-surface-muted">
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium text-foreground">{m.titre}</span>
                    <span className="block text-xs text-subtle">{m.type_label} · {formatDateTime(m.debut)} · {m.eglise?.name ?? "National"}</span>
                  </span>
                  <Badge className={cn(m.engages >= m.places && "bg-success/15 text-success")}>{m.engages}/{m.places}</Badge>
                  {!m.publiee && <Badge className="bg-surface-muted text-muted">Brouillon</Badge>}
                  {m.annulee && <Badge className="bg-danger/10 text-danger">Annulée</Badge>}
                </button>
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucune mission à venir" />}
      </Card>
      {creation && q.data && <Creation national={q.data.droits.national} onClose={() => setCreation(false)} />}
      {ouvert !== null && <Detail id={ouvert} onClose={() => setOuvert(null)} />}
    </div>
  );
}

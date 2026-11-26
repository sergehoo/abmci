import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useSession } from "@/features/auth/session";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Field, Switch, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import { can } from "@/lib/permissions";
import type { PlanLecture } from "@/lib/types";
import { cn } from "@/lib/utils";

type Liste = { count: number; results: PlanLecture[]; droits: { national: boolean; create: boolean } };
type Bible = { versions: string[]; version: string; livres: { livre: string; chapitres: number }[] };

function Creation({ national, onClose }: { national: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const session = useSession().data ?? undefined;
  const eglises = (session?.eglises ?? []).filter((e) => can(session, "mediatheque.create", e.id));
  const [version, setVersion] = useState("");
  const bible = useQuery({ queryKey: ["bible-livres", version], queryFn: () => api<Bible>(`/console/spiritualite/bible/${version ? `?version=${version}` : ""}`) });
  const [f, setF] = useState({ titre: "", description: "", eglise: national ? "" : String(eglises[0]?.id ?? ""), chapitres: "1", publie: false });
  const [livres, setLivres] = useState<string[]>([]);
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const [envoi, setEnvoi] = useState(false);
  const total = (bible.data?.livres ?? []).filter((l) => livres.includes(l.livre)).reduce((n, l) => n + Math.ceil(l.chapitres / Number(f.chapitres)), 0);
  const creer = async () => {
    setEnvoi(true);
    setErreurs({});
    try {
      await api("/console/spiritualite/plans/", {
        method: "POST",
        body: { titre: f.titre, description: f.description, eglise: f.eglise ? Number(f.eglise) : null, version: bible.data?.version, livres, chapitres_par_jour: Number(f.chapitres), publie: f.publie },
      });
      qc.invalidateQueries({ queryKey: ["plans"] });
      toast.success(`Plan créé : ${total} jours.`);
      onClose();
    } catch (e) {
      setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message });
    } finally {
      setEnvoi(false);
    }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-3xl" title="Nouveau plan de lecture"
      description="Les journées sont générées à partir des livres de la Bible enregistrée ; ajoutez ensuite une méditation par jour si vous le souhaitez."
      footer={<><Button variant="outline" onClick={onClose}>Annuler</Button><Button onClick={creer} disabled={envoi || !f.titre.trim() || !livres.length}>Créer ({total} jours)</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Titre" required error={erreurs.titre}>{(p) => <Input {...p} maxLength={160} value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} />}</Field>
        <Field label="Assemblée" hint={national ? "Vide : plan national" : undefined}>{(p) => <Select {...p} className="h-10 w-full" value={f.eglise} onChange={(e) => setF({ ...f, eglise: e.target.value })}>{national && <option value="">Toutes (national)</option>}{eglises.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</Select>}</Field>
        <Field label="Description" className="sm:col-span-2">{(p) => <Textarea {...p} rows={2} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />}</Field>
        <Field label="Version">{(p) => <Select {...p} className="h-10 w-full" value={bible.data?.version ?? ""} onChange={(e) => { setVersion(e.target.value); setLivres([]); }}>{(bible.data?.versions ?? []).map((v) => <option key={v}>{v}</option>)}</Select>}</Field>
        <Field label="Chapitres par jour">{(p) => <Select {...p} className="h-10 w-full" value={f.chapitres} onChange={(e) => setF({ ...f, chapitres: e.target.value })}>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}</Select>}</Field>
        <fieldset className="space-y-2 sm:col-span-2">
          <legend className="text-sm font-medium">Livres ({livres.length} choisis)</legend>
          {bible.isPending ? <Skeleton className="h-24" /> : bible.data?.livres.length ? (
            <div className="grid max-h-56 grid-cols-2 gap-1 overflow-y-auto rounded-lg border border-border p-2 sm:grid-cols-4">
              {bible.data.livres.map((l) => (
                <label key={l.livre} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" className="size-4 accent-(--primary)" checked={livres.includes(l.livre)}
                    onChange={(e) => setLivres(e.target.checked ? [...livres, l.livre] : livres.filter((x) => x !== l.livre))} />
                  {l.livre} <span className="text-xs text-subtle">({l.chapitres})</span>
                </label>
              ))}
            </div>
          ) : <p className="text-sm text-muted">Aucune Bible enregistrée sur le serveur.</p>}
          {erreurs.livres && <p className="text-xs text-danger">{erreurs.livres}</p>}
        </fieldset>
        <span className="flex items-center gap-2 text-sm"><Switch checked={f.publie} onChange={(v) => setF({ ...f, publie: v })} label="Publier" /> Publier tout de suite</span>
        {erreurs.detail && <p role="alert" className="text-sm text-danger sm:col-span-2">{erreurs.detail}</p>}
      </div>
    </Dialog>
  );
}

function Detail({ id, onClose }: { id: number; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["plan", id], queryFn: () => api<PlanLecture>(`/console/spiritualite/plans/${id}/`) });
  const [meditations, setMeditations] = useState<Record<number, string>>({});
  const p = q.data;
  const enregistrer = async (numero: number) => {
    try {
      await api(`/console/spiritualite/plans/${id}/jours/${numero}/`, { method: "PATCH", body: { meditation: meditations[numero] } });
      toast.success(`Méditation du jour ${numero} enregistrée.`);
      qc.invalidateQueries({ queryKey: ["plan", id] });
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const publier = async (v: boolean) => {
    await api(`/console/spiritualite/plans/${id}/`, { method: "PATCH", body: { publie: v } });
    qc.invalidateQueries({ queryKey: ["plan", id] });
    qc.invalidateQueries({ queryKey: ["plans"] });
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-3xl" title={p?.titre ?? "Plan de lecture"}
      description={p ? `${p.jours} jours · ${p.inscrits} inscrit(s) · ${p.version}${p.eglise ? ` · ${p.eglise.name}` : " · national"}` : undefined}>
      {q.isPending ? <Skeleton className="h-40" /> : q.isError ? <ErrorState message={q.error.message} /> : p && (
        <div className="space-y-4">
          {p.droits.update && <span className="flex items-center gap-2 text-sm"><Switch checked={p.publie} onChange={publier} label="Publié" /> Publié</span>}
          <ol className="space-y-3">
            {(p.programme ?? []).map((j) => (
              <li key={j.numero} className="rounded-lg border border-border p-3">
                <p className="text-sm font-medium">Jour {j.numero} — {j.libelle}</p>
                {p.droits.update ? (
                  <div className="mt-2 flex gap-2">
                    <Textarea rows={2} aria-label={`Méditation du jour ${j.numero}`} placeholder="Méditation (facultatif)"
                      value={meditations[j.numero] ?? j.meditation} onChange={(e) => setMeditations({ ...meditations, [j.numero]: e.target.value })} />
                    {meditations[j.numero] !== undefined && meditations[j.numero] !== j.meditation && <Button size="sm" onClick={() => enregistrer(j.numero)}>Enregistrer</Button>}
                  </div>
                ) : j.meditation && <p className="mt-1 whitespace-pre-line text-sm text-muted">{j.meditation}</p>}
              </li>
            ))}
          </ol>
        </div>
      )}
    </Dialog>
  );
}

export function PlansPage() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["plans"], queryFn: () => api<Liste>("/console/spiritualite/plans/?page_size=100") });
  const [creation, setCreation] = useState(false);
  const [ouvert, setOuvert] = useState<number | null>(null);
  const [suppression, setSuppression] = useState<PlanLecture | null>(null);
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><BookOpen className="size-5 text-primary" /> Plans de lecture</h1>
          <p className="text-sm text-muted">Parcours de lecture biblique proposés aux fidèles (rappel quotidien, suivi personnel privé : seul le nombre d'inscrits est visible ici).</p>
        </div>
        {q.data?.droits.create && <Button onClick={() => setCreation(true)}><Plus /> Nouveau plan</Button>}
      </div>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-24" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.results.length ? (
          <ul className="divide-y divide-border">
            {q.data.results.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setOuvert(p.id)}>
                  <span className="block font-medium text-foreground">{p.titre}</span>
                  <span className="block text-xs text-subtle">{p.jours} jours · {p.inscrits} inscrit(s) · {p.eglise?.name ?? "National"}</span>
                </button>
                <Badge className={cn(!p.publie && "bg-surface-muted text-muted")}>{p.publie ? "Publié" : "Brouillon"}</Badge>
                {p.droits.delete && <Button variant="ghost" size="icon" aria-label={`Supprimer ${p.titre}`} onClick={() => setSuppression(p)}><Trash2 /></Button>}
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucun plan de lecture">Créez un plan à partir des livres de la Bible (ex. les Évangiles en 30 jours).</EmptyState>}
      </Card>
      {creation && q.data && <Creation national={q.data.droits.national} onClose={() => setCreation(false)} />}
      {ouvert !== null && <Detail id={ouvert} onClose={() => setOuvert(null)} />}
      <ConfirmDialog open={!!suppression} onOpenChange={(o) => !o && setSuppression(null)} title="Supprimer ce plan ?" danger confirmLabel="Supprimer"
        message={`« ${suppression?.titre} » et la progression de ses ${suppression?.inscrits ?? 0} inscrit(s) seront supprimés.`}
        onConfirm={async () => { await api(`/console/spiritualite/plans/${suppression!.id}/`, { method: "DELETE" }); await qc.invalidateQueries({ queryKey: ["plans"] }); }} />
    </div>
  );
}

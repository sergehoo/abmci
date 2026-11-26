import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, ExternalLink, Plus, Target } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Switch, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/features/auth/session";
import { apiForm, api, ApiError } from "@/lib/api";
import { can } from "@/lib/permissions";
import type { CampagneConsole } from "@/lib/types";
import { cn, formatDate, formatMoney } from "@/lib/utils";

type Liste = { count: number; results: CampagneConsole[]; droits: { create: boolean; national: boolean } };

function Progression({ c }: { c: CampagneConsole }) {
  const pct = c.objectif ? Math.min(100, Math.round((c.collecte * 100) / c.objectif)) : 0;
  return (
    <div className="space-y-1">
      <div className="h-2 overflow-hidden rounded-full bg-surface-muted" role="progressbar" aria-label={`Collecte de ${c.titre}`} aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
        <div className="h-full bg-primary" style={{ width: `${pct}%` }} />
      </div>
      <p className="text-xs text-subtle">{formatMoney(c.collecte, c.devise)} sur {formatMoney(c.objectif, c.devise)} · {c.dons} don(s) · {pct} %</p>
    </div>
  );
}

function Creation({ national, onClose }: { national: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const session = useSession().data ?? undefined;
  const eglises = (session?.eglises ?? []).filter((e) => can(session, "finances.create", e.id));
  const [f, setF] = useState({ titre: "", resume: "", description: "", objectif: "", debut: new Date().toISOString().slice(0, 10), fin: "", eglise: national ? "" : String(eglises[0]?.id ?? ""), publiee: false });
  const [image, setImage] = useState<File | null>(null);
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const creer = async () => {
    const form = new FormData();
    for (const [k, v] of Object.entries(f)) form.append(k, String(v));
    if (image) form.append("image", image);
    try {
      await apiForm("/console/financement/campagnes/", form);
      qc.invalidateQueries({ queryKey: ["campagnes"] });
      toast.success("Campagne créée.");
      onClose();
    } catch (e) {
      setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message });
    }
  };
  const t = (k: keyof typeof f) => ({ value: f[k] as string, onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value }) });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-2xl" title="Nouvelle campagne"
      footer={<><Button variant="outline" onClick={onClose}>Annuler</Button><Button onClick={creer} disabled={!f.titre.trim() || !f.objectif}>Créer</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Titre" required error={erreurs.titre} className="sm:col-span-2">{(p) => <Input {...p} maxLength={160} {...t("titre")} />}</Field>
        <Field label="Résumé" className="sm:col-span-2" hint="Affiché dans les listes et au partage">{(p) => <Input {...p} maxLength={300} {...t("resume")} />}</Field>
        <Field label="Objectif (XOF)" required error={erreurs.objectif}>{(p) => <Input {...p} type="number" min={1} {...t("objectif")} />}</Field>
        <Field label="Assemblée">{(p) => <Select {...p} className="h-10 w-full" {...t("eglise")}>{national && <option value="">Toutes (national)</option>}{eglises.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</Select>}</Field>
        <Field label="Début" error={erreurs.debut}>{(p) => <Input {...p} type="date" {...t("debut")} />}</Field>
        <Field label="Fin (facultatif)" error={erreurs.fin}>{(p) => <Input {...p} type="date" {...t("fin")} />}</Field>
        <Field label="Description" className="sm:col-span-2">{(p) => <Textarea {...p} rows={4} {...t("description")} />}</Field>
        <Field label="Image" error={erreurs.image}>{(p) => <input {...p} type="file" accept="image/*" onChange={(e) => setImage(e.target.files?.[0] ?? null)} className="text-sm" />}</Field>
        <span className="flex items-center gap-2 text-sm"><Switch checked={f.publiee} onChange={(v) => setF({ ...f, publiee: v })} label="Publier" /> Publier</span>
        {erreurs.detail && <p role="alert" className="text-sm text-danger sm:col-span-2">{erreurs.detail}</p>}
      </div>
    </Dialog>
  );
}

function Detail({ id, onClose }: { id: number; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["campagne", id], queryFn: () => api<CampagneConsole>(`/console/financement/campagnes/${id}/`) });
  const [j, setJ] = useState({ titre: "", texte: "", montant_utilise: "" });
  const [fichier, setFichier] = useState<File | null>(null);
  const c = q.data;
  const basculer = async (champ: "publiee" | "cloturee", v: boolean) => {
    await api(`/console/financement/campagnes/${id}/`, { method: "PATCH", body: { [champ]: v } });
    qc.invalidateQueries({ queryKey: ["campagne", id] });
    qc.invalidateQueries({ queryKey: ["campagnes"] });
  };
  const ajouter = async () => {
    const form = new FormData();
    for (const [k, v] of Object.entries(j)) form.append(k, v);
    if (fichier) form.append("fichier", fichier);
    try {
      await apiForm(`/console/financement/campagnes/${id}/justificatifs/`, form);
      setJ({ titre: "", texte: "", montant_utilise: "" });
      setFichier(null);
      qc.invalidateQueries({ queryKey: ["campagne", id] });
      toast.success("Justificatif publié.");
    } catch (e) {
      toast.error(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message);
    }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-3xl" title={c?.titre ?? "Campagne"}>
      {q.isPending ? <Skeleton className="h-40" /> : q.isError ? <ErrorState message={q.error.message} /> : c && (
        <div className="space-y-4 text-sm">
          <Progression c={c} />
          {c.en_attente ? <p className="text-xs text-subtle">{c.en_attente} paiement(s) en attente de confirmation (non comptés).</p> : null}
          <div className="flex flex-wrap items-center gap-4">
            {c.droits.update && <span className="flex items-center gap-2"><Switch checked={c.publiee} onChange={(v) => basculer("publiee", v)} label="Publiée" /> Publiée</span>}
            {c.droits.update && <span className="flex items-center gap-2"><Switch checked={c.cloturee} onChange={(v) => basculer("cloturee", v)} label="Clôturée" /> Clôturée</span>}
            <Button variant="ghost" size="sm" asChild><a href={`/portail/campagnes/${c.slug}`} target="_blank" rel="noopener noreferrer"><ExternalLink /> Page publique</a></Button>
            {c.droits.export && <Button variant="outline" size="sm" asChild><a href={`/api/v2/console/financement/campagnes/${id}/dons/`} download><Download /> Dons (CSV)</a></Button>}
          </div>
          {c.par_mois && c.par_mois.length > 0 && (
            <table className="w-full text-left"><thead><tr className="text-xs text-subtle"><th>Mois</th><th>Collecté</th><th>Dons</th></tr></thead>
              <tbody>{c.par_mois.map((m) => <tr key={m.mois ?? "?"}><td>{m.mois}</td><td>{formatMoney(m.total, c.devise)}</td><td>{m.dons}</td></tr>)}</tbody></table>
          )}
          <div className="space-y-2">
            <h3 className="font-semibold">Justificatifs et nouvelles ({c.justificatifs?.length ?? 0})</h3>
            <ul className="space-y-1 text-muted">{c.justificatifs?.map((x) => <li key={x.id}>{formatDate(x.date)} — {x.titre}{x.montant_utilise ? ` (${formatMoney(x.montant_utilise, c.devise)})` : ""}{x.fichier && <> · <a className="text-primary" href={x.fichier} target="_blank" rel="noopener noreferrer">pièce</a></>}</li>)}</ul>
            {c.droits.update && (
              <div className="grid gap-2 rounded-lg bg-surface-muted p-3 sm:grid-cols-3">
                <Input aria-label="Titre du justificatif" placeholder="Titre (ex. Achat des tôles)" value={j.titre} onChange={(e) => setJ({ ...j, titre: e.target.value })} className="sm:col-span-2" />
                <Input aria-label="Montant utilisé" type="number" min={0} placeholder="Montant utilisé" value={j.montant_utilise} onChange={(e) => setJ({ ...j, montant_utilise: e.target.value })} />
                <Textarea aria-label="Texte" rows={2} placeholder="Nouvelles pour les donateurs" value={j.texte} onChange={(e) => setJ({ ...j, texte: e.target.value })} className="sm:col-span-3" />
                <input aria-label="Pièce jointe" type="file" accept=".pdf,image/*" onChange={(e) => setFichier(e.target.files?.[0] ?? null)} className="text-sm sm:col-span-2" />
                <Button onClick={ajouter} disabled={!j.titre.trim()}>Publier</Button>
              </div>
            )}
          </div>
        </div>
      )}
    </Dialog>
  );
}

export function CampagnesPage() {
  const q = useQuery({ queryKey: ["campagnes"], queryFn: () => api<Liste>("/console/financement/campagnes/?page_size=100") });
  const [creation, setCreation] = useState(false);
  const [ouvert, setOuvert] = useState<number | null>(null);
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><Target className="size-5 text-primary" /> Campagnes de financement</h1>
          <p className="text-sm text-muted">Projets financés par les dons (Paystack) : objectif, progression, justificatifs publiés. Aucun classement public des donateurs.</p>
        </div>
        {q.data?.droits.create && <Button onClick={() => setCreation(true)}><Plus /> Nouvelle campagne</Button>}
      </div>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-24" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.results.length ? (
          <ul className="divide-y divide-border">
            {q.data.results.map((c) => (
              <li key={c.id}>
                <button type="button" onClick={() => setOuvert(c.id)} className="block w-full space-y-2 px-5 py-3 text-left text-sm hover:bg-surface-muted">
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-foreground">{c.titre}</span>
                    <Badge className={cn(!c.publiee && "bg-surface-muted text-muted")}>{c.cloturee ? "Clôturée" : c.publiee ? "Publiée" : "Brouillon"}</Badge>
                    <span className="ml-auto text-xs text-subtle">{c.eglise?.name ?? "National"}</span>
                  </span>
                  <Progression c={c} />
                </button>
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucune campagne" />}
      </Card>
      {creation && q.data && <Creation national={q.data.droits.national} onClose={() => setCreation(false)} />}
      {ouvert !== null && <Detail id={ouvert} onClose={() => setOuvert(null)} />}
    </div>
  );
}

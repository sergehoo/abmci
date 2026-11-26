import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Mic, Plus, Trash2, X } from "lucide-react";
import { useState } from "react";
import { useSession } from "@/features/auth/session";
import { FidelePicker } from "@/components/data/FidelePicker";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import { can } from "@/lib/permissions";
import type { Ref, SalonPriere } from "@/lib/types";
import { depuisSaisieLocale, formatDateTime } from "@/lib/utils";

type Liste = { count: number; results: SalonPriere[] };

function Creation({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const session = useSession().data ?? undefined;
  const national = session?.permissions["evenements.create"] === "all";
  const eglises = (session?.eglises ?? []).filter((e) => can(session, "evenements.create", e.id));
  const [f, setF] = useState({ titre: "", sujets: "", eglise: national ? "" : String(eglises[0]?.id ?? ""), visibilite: "tous", debut: "", duree: "60", lien: "", repetition: "0" });
  const [moderateurs, setModerateurs] = useState<Ref[]>([]);
  const [choix, setChoix] = useState<Ref | null>(null);
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const creer = async () => {
    setErreurs({});
    try {
      const r = await api<{ crees: number }>("/console/spiritualite/salons/", {
        method: "POST",
        body: {
          titre: f.titre, sujets: f.sujets, eglise: f.eglise ? Number(f.eglise) : null, visibilite: f.visibilite,
          debut: depuisSaisieLocale(f.debut), duree_minutes: Number(f.duree), lien_audio: f.lien,
          moderateurs_fideles: moderateurs.map((m) => m.id), repetition_semaines: Number(f.repetition),
        },
      });
      toast.success(`${r.crees} salon(s) programmé(s).`);
      qc.invalidateQueries({ queryKey: ["salons"] });
      onClose();
    } catch (e) {
      setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message });
    }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-2xl" title="Programmer un salon de prière"
      description="Le lien du salon audio n'est communiqué qu'aux inscrits, 15 minutes avant le début (rappel automatique)."
      footer={<><Button variant="outline" onClick={onClose}>Annuler</Button><Button onClick={creer} disabled={!f.titre.trim() || !f.debut || !f.lien}>Programmer</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Titre" required error={erreurs.titre} className="sm:col-span-2">{(p) => <Input {...p} maxLength={160} value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} />}</Field>
        <Field label="Sujets d'intercession" className="sm:col-span-2">{(p) => <Textarea {...p} rows={3} value={f.sujets} onChange={(e) => setF({ ...f, sujets: e.target.value })} />}</Field>
        <Field label="Début" required error={erreurs.debut}>{(p) => <Input {...p} type="datetime-local" value={f.debut} onChange={(e) => setF({ ...f, debut: e.target.value })} />}</Field>
        <Field label="Durée">{(p) => <Select {...p} className="h-10 w-full" value={f.duree} onChange={(e) => setF({ ...f, duree: e.target.value })}>{["30", "45", "60", "90", "120", "180"].map((d) => <option key={d} value={d}>{d} min</option>)}</Select>}</Field>
        <Field label="Lien du salon audio (https)" required error={erreurs.lien_audio} hint="Jitsi, Google Meet, Zoom, appel WhatsApp…" className="sm:col-span-2">{(p) => <Input {...p} type="url" placeholder="https://meet.jit.si/…" value={f.lien} onChange={(e) => setF({ ...f, lien: e.target.value })} />}</Field>
        <Field label="Assemblée" error={erreurs.eglise}>{(p) => <Select {...p} className="h-10 w-full" value={f.eglise} onChange={(e) => setF({ ...f, eglise: e.target.value })}>{national && <option value="">Toutes (national)</option>}{eglises.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</Select>}</Field>
        <Field label="Ouvert à">{(p) => <Select {...p} className="h-10 w-full" value={f.visibilite} onChange={(e) => setF({ ...f, visibilite: e.target.value })}><option value="tous">Toute la communauté</option><option value="assemblee">L'assemblée seulement</option></Select>}</Field>
        <Field label="Répéter chaque semaine">{(p) => <Select {...p} className="h-10 w-full" value={f.repetition} onChange={(e) => setF({ ...f, repetition: e.target.value })}>{Array.from({ length: 13 }, (_, i) => <option key={i} value={i}>{i === 0 ? "Non" : `${i} semaine${i > 1 ? "s" : ""}`}</option>)}</Select>}</Field>
        <div className="space-y-2 sm:col-span-2">
          <FidelePicker label="Ajouter un modérateur" value={choix} onChange={(r) => { if (r && !moderateurs.some((m) => m.id === r.id)) setModerateurs([...moderateurs, r]); setChoix(null); }} />
          <div className="flex flex-wrap gap-2">{moderateurs.map((m) => <Badge key={m.id} className="gap-1">{m.name}<button type="button" aria-label={`Retirer ${m.name}`} onClick={() => setModerateurs(moderateurs.filter((x) => x.id !== m.id))}><X className="size-3" /></button></Badge>)}</div>
        </div>
        {erreurs.detail && <p role="alert" className="text-sm text-danger sm:col-span-2">{erreurs.detail}</p>}
      </div>
    </Dialog>
  );
}

export function SalonsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const session = useSession().data ?? undefined;
  const q = useQuery({ queryKey: ["salons"], queryFn: () => api<Liste>("/console/spiritualite/salons/?page_size=100") });
  const [creation, setCreation] = useState(false);
  const [suppression, setSuppression] = useState<SalonPriere | null>(null);
  const annuler = async (s: SalonPriere) => {
    try {
      await api(`/console/spiritualite/salons/${s.id}/`, { method: "PATCH", body: { annule: !s.annule } });
      qc.invalidateQueries({ queryKey: ["salons"] });
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><Mic className="size-5 text-primary" /> Salons de prière</h1>
          <p className="text-sm text-muted">Rencontres d'intercession programmées, dans un salon audio externe ; les fidèles s'inscrivent et sont rappelés avant le début.</p>
        </div>
        {can(session, "evenements.create") && <Button onClick={() => setCreation(true)}><Plus /> Programmer</Button>}
      </div>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-24" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.results.length ? (
          <ul className="divide-y divide-border">
            {q.data.results.map((s) => (
              <li key={s.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                <span className="min-w-0 flex-1">
                  <span className="block font-medium text-foreground">{s.titre}</span>
                  <span className="block text-xs text-subtle">{formatDateTime(s.debut)} · {s.duree_minutes} min · {s.inscrits} inscrit(s){s.moderateurs.length ? ` · modération : ${s.moderateurs.map((m) => m.nom).join(", ")}` : ""} · {s.eglise?.name ?? "National"}</span>
                </span>
                {s.annule && <Badge className="bg-danger/10 text-danger">Annulé</Badge>}
                {s.droits.update && <Button variant="ghost" size="sm" onClick={() => annuler(s)}>{s.annule ? "Rétablir" : "Annuler"}</Button>}
                {s.droits.delete && <Button variant="ghost" size="icon" aria-label={`Supprimer ${s.titre}`} onClick={() => setSuppression(s)}><Trash2 /></Button>}
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucun salon programmé" />}
      </Card>
      {creation && <Creation onClose={() => setCreation(false)} />}
      <ConfirmDialog open={!!suppression} onOpenChange={(o) => !o && setSuppression(null)} title="Supprimer ce salon ?" danger confirmLabel="Supprimer"
        message={`« ${suppression?.titre} » et ses ${suppression?.inscrits ?? 0} inscription(s) seront supprimés. Pour prévenir les inscrits, préférez « Annuler ».`}
        onConfirm={async () => { await api(`/console/spiritualite/salons/${suppression!.id}/`, { method: "DELETE" }); await qc.invalidateQueries({ queryKey: ["salons"] }); }} />
    </div>
  );
}

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { History, Mic, Plus, Square, Trash2, X } from "lucide-react";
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
import type { Ref, SalonPriere, StatsSalons } from "@/lib/types";
import { depuisSaisieLocale, formatDateTime } from "@/lib/utils";

type Liste = { count: number; results: SalonPriere[] };

function Creation({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const session = useSession().data ?? undefined;
  const national = session?.permissions["evenements.create"] === "all";
  const eglises = (session?.eglises ?? []).filter((e) => can(session, "evenements.create", e.id));
  const [f, setF] = useState({ titre: "", sujets: "", eglise: national ? "" : String(eglises[0]?.id ?? ""), visibilite: "tous", debut: "", duree: "60", lien: "", repetition: "0", mode: "integre", video: false, annonce: false });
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
          debut: depuisSaisieLocale(f.debut), duree_minutes: Number(f.duree), lien_audio: f.mode === "externe" ? f.lien : "",
          moderateurs_fideles: moderateurs.map((m) => m.id), repetition_semaines: Number(f.repetition),
          mode: f.mode, video: f.video, annonce: f.annonce,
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
      description="Salle intégrée (audio d'abord, vidéo facultative, aucun enregistrement) ou lien externe communiqué aux inscrits 15 minutes avant ; rappels automatiques (veille, 1 h, 15 min, 5 min, début)."
      footer={<><Button variant="outline" onClick={onClose}>Annuler</Button><Button onClick={creer} disabled={!f.titre.trim() || !f.debut || (f.mode === "externe" && !f.lien)}>Programmer</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Titre" required error={erreurs.titre} className="sm:col-span-2">{(p) => <Input {...p} maxLength={160} value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} />}</Field>
        <Field label="Sujets d'intercession" className="sm:col-span-2">{(p) => <Textarea {...p} rows={3} value={f.sujets} onChange={(e) => setF({ ...f, sujets: e.target.value })} />}</Field>
        <Field label="Début" required error={erreurs.debut}>{(p) => <Input {...p} type="datetime-local" value={f.debut} onChange={(e) => setF({ ...f, debut: e.target.value })} />}</Field>
        <Field label="Durée">{(p) => <Select {...p} className="h-10 w-full" value={f.duree} onChange={(e) => setF({ ...f, duree: e.target.value })}>{["30", "45", "60", "90", "120", "180"].map((d) => <option key={d} value={d}>{d} min</option>)}</Select>}</Field>
        <Field label="Salle">{(p) => <Select {...p} className="h-10 w-full" value={f.mode} onChange={(e) => setF({ ...f, mode: e.target.value })}><option value="integre">Salle intégrée (Alliance Connect)</option><option value="externe">Lien externe</option></Select>}</Field>
        {f.mode === "integre" ? (
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.video} onChange={(e) => setF({ ...f, video: e.target.checked })} /> Vidéo autorisée</label>
        ) : (
          <Field label="Lien du salon audio (https)" required error={erreurs.lien_audio} hint="Jitsi, Google Meet, Zoom, appel WhatsApp…" className="sm:col-span-2">{(p) => <Input {...p} type="url" placeholder="https://meet.jit.si/…" value={f.lien} onChange={(e) => setF({ ...f, lien: e.target.value })} />}</Field>
        )}
        <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" checked={f.annonce} onChange={(e) => setF({ ...f, annonce: e.target.checked })} /> Annoncer à toute la portée du salon (notification)</label>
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

function Journal({ salon, onClose }: { salon: SalonPriere; onClose: () => void }) {
  const q = useQuery({ queryKey: ["salon-journal", salon.id], queryFn: () => api<{ type: string; acteur: string | null; cible: string | null; date: string }[]>(`/console/spiritualite/salons/${salon.id}/journal/`) });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-2xl" title={`Journal — ${salon.titre}`} description="Modération, délégations de lecture de la Bible, démarrage et fin de séance.">
      {q.isPending ? <Skeleton className="h-24" /> : (
        <ul className="max-h-96 divide-y divide-border overflow-y-auto text-sm">
          {(q.data ?? []).map((e, i) => <li key={i} className="py-1.5"><span className="font-mono text-xs text-subtle">{formatDateTime(e.date)}</span> · {e.type.replaceAll("_", " ")}{e.acteur ? ` · ${e.acteur}` : ""}{e.cible ? ` → ${e.cible}` : ""}</li>)}
        </ul>
      )}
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
  const [journal, setJournal] = useState<SalonPriere | null>(null);
  const [fin, setFin] = useState<SalonPriere | null>(null);
  const stats = useQuery({ queryKey: ["salons-stats"], queryFn: () => api<StatsSalons>("/console/spiritualite/salons/statistiques/") });
  const terminer = async (s: SalonPriere) => {
    try {
      await api(`/console/spiritualite/salons/${s.id}/`, { method: "PATCH", body: { terminer: true } });
      toast.success("Séance terminée : les participants ont été déconnectés.");
      qc.invalidateQueries({ queryKey: ["salons"] });
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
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
          <p className="text-sm text-muted">Rencontres d'intercession en salle intégrée (ou lien externe) ; tout membre peut aussi organiser ses salons. Aucun enregistrement.</p>
        </div>
        {can(session, "evenements.create") && <Button onClick={() => setCreation(true)}><Plus /> Programmer</Button>}
      </div>
      {stats.data && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4" aria-label="Statistiques des 30 derniers jours">
          {([["Salons (30 j)", stats.data.salons], ["En direct", stats.data.en_direct], ["Participants", stats.data.participants_uniques], ["Heures de prière", stats.data.heures_de_priere]] as const).map(([l, n]) => (
            <Card key={l} className="p-3"><p className="text-xs text-subtle">{l}</p><p className="text-xl font-semibold">{n}</p></Card>
          ))}
          {!stats.data.salle_integree_configuree && <p className="col-span-full text-xs text-warning">Salle intégrée non configurée sur ce serveur (LIVEKIT_URL) : seuls les liens externes fonctionnent.</p>}
        </div>
      )}
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-24" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.results.length ? (
          <ul className="divide-y divide-border">
            {q.data.results.map((s) => (
              <li key={s.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                <span className="min-w-0 flex-1">
                  <span className="block font-medium text-foreground">{s.titre}</span>
                  <span className="block text-xs text-subtle">{formatDateTime(s.debut)} · {s.duree_minutes} min · {s.inscrits} inscrit(s){s.connectes ? ` · ${s.connectes} connecté(s)` : ""}{s.organisateur ? ` · organisé par ${s.organisateur}` : ""}{s.moderateurs.length ? ` · modération : ${s.moderateurs.map((m) => m.nom).join(", ")}` : ""} · {s.eglise?.name ?? "National"}{s.mode === "integre" ? " · salle intégrée" : ""}</span>
                </span>
                {s.statut === "en_direct" && (
                  <span className="flex items-center gap-1 rounded-full bg-red-600 px-2 py-0.5 text-[10px] font-bold tracking-wide text-white">
                    <span className="size-1.5 animate-pulse rounded-full bg-white" />EN DIRECT{s.connectes ? ` · ${s.connectes}` : ""}
                  </span>
                )}
                {s.statut === "termine" && <Badge className="bg-surface-muted text-muted">Terminé</Badge>}
                {s.annule && <Badge className="bg-danger/10 text-danger">Annulé</Badge>}
                {/* commandes organisateur : mêmes libellés que dans la salle (portail et application) */}
                <span className="flex flex-wrap items-center gap-1">
                  <Button variant="ghost" size="sm" aria-label={`Journal de ${s.titre}`} onClick={() => setJournal(s)}><History /> Journal</Button>
                  {s.droits.update && s.mode === "integre" && s.statut === "en_direct" && <Button variant="outline" size="sm" className="text-danger" onClick={() => setFin(s)}><Square /> Terminer pour tous</Button>}
                  {s.droits.update && <Button variant="ghost" size="sm" onClick={() => annuler(s)}>{s.annule ? "Rétablir" : "Annuler"}</Button>}
                  {s.droits.delete && <Button variant="ghost" size="icon" aria-label={`Supprimer ${s.titre}`} onClick={() => setSuppression(s)}><Trash2 /></Button>}
                </span>
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucun salon programmé" />}
      </Card>
      {creation && <Creation onClose={() => setCreation(false)} />}
      {journal && <Journal salon={journal} onClose={() => setJournal(null)} />}
      <ConfirmDialog open={!!fin} onOpenChange={(o) => !o && setFin(null)} title="Terminer la séance pour tous ?" danger confirmLabel="Terminer"
        message={`Les ${fin?.connectes ?? 0} participant(s) connecté(s) à « ${fin?.titre} » seront déconnectés. Aucun enregistrement n'est conservé.`}
        onConfirm={async () => { await terminer(fin!); setFin(null); }} />
      <ConfirmDialog open={!!suppression} onOpenChange={(o) => !o && setSuppression(null)} title="Supprimer ce salon ?" danger confirmLabel="Supprimer"
        message={`« ${suppression?.titre} » et ses ${suppression?.inscrits ?? 0} inscription(s) seront supprimés. Pour prévenir les inscrits, préférez « Annuler ».`}
        onConfirm={async () => { await api(`/console/spiritualite/salons/${suppression!.id}/`, { method: "DELETE" }); await qc.invalidateQueries({ queryKey: ["salons"] }); }} />
    </div>
  );
}

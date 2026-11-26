import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileText, Library, MonitorPlay, Music, Plus, Trash2, Video } from "lucide-react";
import { useState } from "react";
import { useSession } from "@/features/auth/session";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Field, Switch, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, apiForm, ApiError } from "@/lib/api";
import { can } from "@/lib/permissions";
import type { MediaLigne, MediasPage } from "@/lib/types";
import { cn, formatDate } from "@/lib/utils";

const ICONES = { video: Video, audio: Music, document: FileText } as const;
type Brouillon = {
  id?: number;
  type: MediaLigne["type"];
  titre: string;
  orateur: string;
  date: string;
  serie: string;
  description: string;
  references: string;
  youtube_id: string;
  telechargeable: boolean;
  eglise: string;
  publie: boolean;
};
const VIDE: Brouillon = { type: "video", titre: "", orateur: "", date: "", serie: "", description: "", references: "", youtube_id: "", telechargeable: false, eglise: "", publie: false };

function Editeur({ initial, series, national, onClose }: { initial: Brouillon; series: MediasPage["series"]; national: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const session = useSession().data ?? undefined;
  const eglises = (session?.eglises ?? []).filter((e) => can(session, "mediatheque.create", e.id));
  const [f, setF] = useState<Brouillon>({ ...initial, eglise: initial.eglise || (!national && eglises[0] ? String(eglises[0].id) : "") });
  const [fichier, setFichier] = useState<File | null>(null);
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const [envoi, setEnvoi] = useState(false);
  const enregistrer = async () => {
    setEnvoi(true);
    setErreurs({});
    const form = new FormData();
    const champs: Record<string, string> = {
      type: f.type, titre: f.titre, orateur: f.orateur, date: f.date, serie: f.serie, description: f.description,
      references: f.references, youtube_id: f.type === "video" ? f.youtube_id : "", telechargeable: String(f.telechargeable),
      eglise: f.eglise, publie: String(f.publie),
    };
    for (const [k, v] of Object.entries(champs)) form.append(k, v);
    if (fichier) form.append("fichier", fichier);
    try {
      await apiForm(f.id ? `/console/mediatheque/${f.id}/` : "/console/mediatheque/", form, f.id ? "PATCH" : "POST");
      qc.invalidateQueries({ queryKey: ["medias"] });
      toast.success(f.publie ? "Contenu publié." : "Contenu enregistré (brouillon).");
      onClose();
    } catch (e) {
      setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message });
    } finally {
      setEnvoi(false);
    }
  };
  const t = (k: keyof Brouillon) => ({ value: f[k] as string, onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value }) });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-2xl" title={f.id ? "Modifier le contenu" : "Nouveau contenu"}
      footer={<><Button variant="outline" onClick={onClose}>Annuler</Button><Button onClick={enregistrer} disabled={envoi || !f.titre.trim()}>Enregistrer</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Type">{(p) => <Select {...p} className="h-10 w-full" {...t("type")} disabled={Boolean(f.id)}><option value="video">Vidéo (YouTube)</option><option value="audio">Audio / podcast</option><option value="document">Document PDF</option></Select>}</Field>
        <Field label="Titre" required error={erreurs.titre}>{(p) => <Input {...p} maxLength={200} {...t("titre")} />}</Field>
        <Field label="Orateur">{(p) => <Input {...p} maxLength={120} {...t("orateur")} />}</Field>
        <Field label="Date">{(p) => <Input {...p} type="date" {...t("date")} />}</Field>
        {f.type === "video" ? (
          <Field label="Vidéo YouTube" required error={erreurs.youtube_id} hint="Adresse de la vidéo ou identifiant" className="sm:col-span-2">{(p) => <Input {...p} placeholder="https://www.youtube.com/watch?v=…" {...t("youtube_id")} />}</Field>
        ) : (
          <Field label={f.type === "audio" ? "Fichier audio (MP3, M4A, AAC, OGG — 150 Mo)" : "Document PDF (25 Mo)"} error={erreurs.fichier} className="sm:col-span-2" hint={initial.id ? "Laisser vide pour conserver le fichier actuel" : undefined}>
            {(p) => <input {...p} type="file" accept={f.type === "audio" ? ".mp3,.m4a,.aac,.ogg,audio/*" : ".pdf,application/pdf"} onChange={(e) => setFichier(e.target.files?.[0] ?? null)} className="text-sm" />}
          </Field>
        )}
        <Field label="Série">{(p) => <Select {...p} className="h-10 w-full" {...t("serie")}><option value="">Aucune</option>{series.map((s) => <option key={s.id} value={s.id}>{s.titre}</option>)}</Select>}</Field>
        <Field label="Assemblée" hint={national ? "Vide : contenu national" : undefined}>{(p) => <Select {...p} className="h-10 w-full" {...t("eglise")}>{national && <option value="">Toutes (national)</option>}{eglises.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</Select>}</Field>
        <Field label="Références bibliques" className="sm:col-span-2" hint="ex. Jean 3:16 ; Romains 8:28">{(p) => <Input {...p} maxLength={300} {...t("references")} />}</Field>
        <Field label="Description" className="sm:col-span-2">{(p) => <Textarea {...p} rows={4} {...t("description")} />}</Field>
        <div className="flex flex-wrap items-center gap-6 sm:col-span-2 text-sm">
          <span className="flex items-center gap-2"><Switch checked={f.publie} onChange={(v) => setF({ ...f, publie: v })} label="Publier" /> Publié</span>
          {f.type !== "video" && <span className="flex items-center gap-2"><Switch checked={f.telechargeable} onChange={(v) => setF({ ...f, telechargeable: v })} label="Téléchargement autorisé" /> Téléchargement autorisé</span>}
        </div>
        {(erreurs.detail || erreurs.non_field_errors) && <p role="alert" className="text-sm text-danger sm:col-span-2">{erreurs.detail || erreurs.non_field_errors}</p>}
      </div>
    </Dialog>
  );
}

export function MediathequePage() {
  const qc = useQueryClient();
  const toast = useToast();
  const [type, setType] = useState("");
  const [statut, setStatut] = useState("");
  const [page, setPage] = useState(1);
  const [edition, setEdition] = useState<Brouillon | null>(null);
  const [suppression, setSuppression] = useState<MediaLigne | null>(null);
  const [importEnCours, setImport] = useState(false);
  const q = useQuery({
    queryKey: ["medias", type, statut, page],
    queryFn: () => api<MediasPage>(`/console/mediatheque/?page=${page}${type ? `&type=${type}` : ""}${statut ? `&statut=${statut}` : ""}`),
  });
  const importer = async () => {
    setImport(true);
    try {
      const r = await api<{ crees: number; deja: number }>("/console/mediatheque/import-youtube/", { method: "POST" });
      toast.success(r.crees ? `${r.crees} vidéo(s) importée(s) en brouillon : relisez-les puis publiez.` : "Aucune nouvelle vidéo sur la chaîne.");
      qc.invalidateQueries({ queryKey: ["medias"] });
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setImport(false);
    }
  };
  const ouvrir = (m: MediaLigne) =>
    setEdition({ id: m.id, type: m.type, titre: m.titre, orateur: m.orateur, date: m.date ?? "", serie: m.serie ? String(m.serie.id) : "", description: m.description ?? "", references: m.references, youtube_id: m.youtube_id, telechargeable: m.telechargeable, eglise: m.eglise ? String(m.eglise.id) : "", publie: m.publie });

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><Library className="size-5 text-primary" /> Médiathèque</h1>
          <p className="text-sm text-muted">Prédications, enseignements, podcasts et documents diffusés dans l'application et sur le portail.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {q.data?.droits.national && <Button variant="outline" onClick={importer} disabled={importEnCours}><MonitorPlay /> Importer depuis YouTube</Button>}
          {q.data?.droits.create && <Button onClick={() => setEdition(VIDE)}><Plus /> Nouveau contenu</Button>}
          <Button variant="ghost" asChild><a href="/mediatheque/podcast.xml" target="_blank" rel="noopener noreferrer"><Download /> Flux podcast</a></Button>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        <Select aria-label="Type" value={type} onChange={(e) => { setType(e.target.value); setPage(1); }}><option value="">Tous les types</option><option value="video">Vidéos</option><option value="audio">Audio</option><option value="document">Documents</option></Select>
        <Select aria-label="Statut" value={statut} onChange={(e) => { setStatut(e.target.value); setPage(1); }}><option value="">Tous</option><option value="publie">Publiés</option><option value="brouillon">Brouillons</option></Select>
      </div>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-32" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.results.length ? (
          <ul className="divide-y divide-border">
            {q.data.results.map((m) => {
              const Icone = ICONES[m.type];
              return (
                <li key={m.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                  {m.youtube_id ? <img src={`https://i.ytimg.com/vi/${m.youtube_id}/default.jpg`} alt="" className="h-10 w-16 rounded object-cover" /> : <span className="grid h-10 w-16 place-items-center rounded bg-surface-muted"><Icone className="size-5 text-muted" /></span>}
                  <button type="button" className="min-w-0 flex-1 text-left" onClick={() => ouvrir(m)} disabled={!m.droits.update}>
                    <span className="block truncate font-medium text-foreground">{m.titre}</span>
                    <span className="block text-xs text-subtle">{[m.type_label, m.orateur, m.date ? formatDate(m.date) : null, m.serie?.titre, m.eglise?.name ?? "National"].filter(Boolean).join(" · ")}</span>
                  </button>
                  <Badge className={cn(!m.publie && "bg-surface-muted text-muted")}>{m.publie ? "Publié" : "Brouillon"}</Badge>
                  {m.droits.delete && <Button variant="ghost" size="icon" aria-label={`Supprimer ${m.titre}`} onClick={() => setSuppression(m)}><Trash2 /></Button>}
                </li>
              );
            })}
          </ul>
        ) : <EmptyState title="Aucun contenu">Ajoutez une prédication ou importez les vidéos de la chaîne YouTube.</EmptyState>}
      </Card>
      {q.data && q.data.pages > 1 && (
        <div className="flex items-center justify-end gap-2 text-sm">
          <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Précédent</Button>
          <span>Page {q.data.page} / {q.data.pages}</span>
          <Button variant="outline" size="sm" disabled={page >= q.data.pages} onClick={() => setPage(page + 1)}>Suivant</Button>
        </div>
      )}
      {edition && q.data && <Editeur initial={edition} series={q.data.series} national={q.data.droits.national} onClose={() => setEdition(null)} />}
      <ConfirmDialog open={!!suppression} onOpenChange={(o) => !o && setSuppression(null)} title="Supprimer ce contenu ?"
        message={`« ${suppression?.titre} » et son fichier éventuel seront supprimés. Pour le retirer temporairement, repassez-le en brouillon.`}
        confirmLabel="Supprimer" danger onConfirm={async () => { await api(`/console/mediatheque/${suppression!.id}/`, { method: "DELETE" }); await qc.invalidateQueries({ queryKey: ["medias"] }); }} />
    </div>
  );
}

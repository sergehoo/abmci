import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Baby, Check, Plus, X } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, apiForm, ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";

type ContenuKids = {
  id: number; titre: string; type: string; type_label: string; tranches: string[]; resume: string; texte: string; youtube_id: string; audio: string | null;
  image: string | null; jeu: string; reference: string; statut: string; statut_label: string; auteur: string | null; valide_par: string | null; vues: number | null;
};
type Liste = { count: number; results: ContenuKids[]; compteurs: Record<string, number>; types: { code: string; label: string }[]; tranches: { code: string; label: string }[]; livres: string[]; droits: { update: boolean; manage: boolean } };
type Stats = { profils: number; familles: number; par_tranche: Record<string, number>; activites: { type: string; activites: number; minutes: number }[] };

function Edition({ liste, onClose }: { liste: Liste; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState({ titre: "", type: "histoire", tranches: [] as string[], resume: "", texte: "", youtube: "", jeu: "", livre: "", chapitre: "", verset_debut: "", duree_minutes: "5" });
  const [audio, setAudio] = useState<File | null>(null);
  const [image, setImage] = useState<File | null>(null);
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const enregistrer = async () => {
    setErreurs({});
    const form = new FormData();
    Object.entries(f).forEach(([k, v]) => { if (k === "tranches") (v as string[]).forEach((t) => form.append("tranches", t)); else if (v !== "") form.append(k, String(v)); });
    if (audio) form.append("fichier", audio);
    if (image) form.append("image", image);
    try {
      await apiForm("/console/kids/contenus/", form);
      qc.invalidateQueries({ queryKey: ["kids"] });
      toast.success("Contenu proposé : il sera visible des enfants après validation.");
      onClose();
    } catch (e) {
      setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message });
    }
  };
  const t = (k: keyof typeof f) => ({ value: String(f[k]), onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value }) });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-2xl" title="Nouveau contenu Kids"
      footer={<><Button variant="outline" onClick={onClose}>Annuler</Button><Button onClick={enregistrer} disabled={!f.titre.trim()}>Proposer</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Titre" error={erreurs.titre} className="sm:col-span-2">{(p) => <Input {...p} maxLength={160} {...t("titre")} />}</Field>
        <Field label="Type">{(p) => <Select {...p} className="h-10 w-full" {...t("type")}>{liste.types.map((x) => <option key={x.code} value={x.code}>{x.label}</option>)}</Select>}</Field>
        <fieldset className="text-sm"><legend className="text-xs text-subtle">Âges (aucun : tous)</legend>
          <div className="flex flex-wrap gap-3">{liste.tranches.map((x) => <label key={x.code} className="flex items-center gap-1"><input type="checkbox" checked={f.tranches.includes(x.code)} onChange={() => setF({ ...f, tranches: f.tranches.includes(x.code) ? f.tranches.filter((y) => y !== x.code) : [...f.tranches, x.code] })} /> {x.label}</label>)}</div>
        </fieldset>
        <Field label="Résumé" className="sm:col-span-2">{(p) => <Input {...p} maxLength={300} {...t("resume")} />}</Field>
        {f.type === "jeu" && <Field label="Jeu" error={erreurs.jeu}>{(p) => <Select {...p} className="h-10 w-full" {...t("jeu")}><option value="">Choisir…</option><option value="quiz">Quiz junior (questions « Enfants » validées)</option><option value="verset">Verset à remettre dans l'ordre</option></Select>}</Field>}
        {(f.type !== "jeu" || f.jeu === "verset") && f.type !== "video" && (
          <Field label={f.type === "chant" ? "Paroles" : f.jeu === "verset" ? "Texte du verset" : "Histoire"} error={erreurs.texte} className="sm:col-span-2">{(p) => <textarea {...p} rows={6} className="w-full rounded-lg border border-border bg-surface p-2 text-sm" {...t("texte")} />}</Field>
        )}
        {(f.type === "video" || f.type === "chant") && <Field label="Vidéo YouTube (lecture sans cookie)" error={erreurs.youtube} className="sm:col-span-2">{(p) => <Input {...p} placeholder="https://youtu.be/…" {...t("youtube")} />}</Field>}
        {f.type === "chant" && <Field label="Audio (MP3, M4A, OGG)" error={erreurs.fichier}>{(p) => <input {...p} type="file" accept="audio/*" onChange={(e) => setAudio(e.target.files?.[0] ?? null)} className="text-sm" />}</Field>}
        <Field label="Illustration" error={erreurs.image}>{(p) => <input {...p} type="file" accept="image/*" onChange={(e) => setImage(e.target.files?.[0] ?? null)} className="text-sm" />}</Field>
        <Field label="Livre (référence)">{(p) => <Select {...p} className="h-10 w-full" {...t("livre")}><option value="">—</option>{liste.livres.map((l) => <option key={l}>{l}</option>)}</Select>}</Field>
        <div className="grid grid-cols-2 gap-2"><Field label="Chapitre">{(p) => <Input {...p} type="number" min={1} {...t("chapitre")} />}</Field><Field label="Verset">{(p) => <Input {...p} type="number" min={1} {...t("verset_debut")} />}</Field></div>
        {erreurs.detail && <p role="alert" className="text-sm text-danger sm:col-span-2">{erreurs.detail}</p>}
      </div>
    </Dialog>
  );
}

export function KidsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const [statut, setStatut] = useState("propose");
  const [creation, setCreation] = useState(false);
  const q = useQuery({ queryKey: ["kids", statut], queryFn: () => api<Liste>(`/console/kids/contenus/?statut=${statut}&page_size=100`) });
  const stats = useQuery({ queryKey: ["kids", "stats"], queryFn: () => api<Stats>("/console/kids/statistiques/") });
  const agir = async (c: ContenuKids, action: string) => {
    try {
      await api(`/console/kids/contenus/${c.id}/`, { method: "POST", body: { action } });
      qc.invalidateQueries({ queryKey: ["kids"] });
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><Baby className="size-5 text-primary" /> Alliance Kids</h1>
          <p className="text-sm text-muted">Histoires bibliques, chants, vidéos et jeux par tranche d'âge, relus et validés avant d'être proposés aux enfants. Ni messagerie, ni publicité, ni profil public : les profils enfants restent dans le compte de leurs parents.</p>
        </div>
        {q.data?.droits.update && <Button onClick={() => setCreation(true)}><Plus /> Contenu</Button>}
      </div>
      {stats.data && (
        <div className="grid gap-3 sm:grid-cols-4">
          <Card className="p-4"><span className="block text-xs text-subtle">Familles</span><strong className="text-xl">{stats.data.familles}</strong></Card>
          <Card className="p-4"><span className="block text-xs text-subtle">Profils enfants</span><strong className="text-xl">{stats.data.profils}</strong></Card>
          {stats.data.activites.slice(0, 2).map((a) => <Card key={a.type} className="p-4"><span className="block text-xs text-subtle">{a.type} (30 j)</span><strong className="text-xl">{a.minutes} min</strong></Card>)}
        </div>
      )}
      <div role="tablist" className="flex gap-1">
        {[["propose", "À valider"], ["valide", "Validés"], ["retire", "Retirés"]].map(([v, l]) => (
          <button key={v} type="button" role="tab" aria-selected={statut === v} onClick={() => setStatut(v)} className={cn("rounded-md px-3 py-1.5 text-sm", statut === v ? "bg-primary text-white" : "text-muted hover:bg-surface-muted")}>{l} {q.data?.compteurs[v] ? `(${q.data.compteurs[v]})` : ""}</button>
        ))}
      </div>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-24" /> : q.isError ? <ErrorState message={q.error.message} /> : q.data.results.length ? (
          <ul className="divide-y divide-border">{q.data.results.map((c) => (
            <li key={c.id} className="space-y-1 px-5 py-3 text-sm">
              <div className="flex flex-wrap items-center gap-2"><span className="flex-1 font-medium">{c.titre}</span><Badge>{c.type_label}</Badge>
                {(c.tranches.length ? c.tranches : ["tous âges"]).map((t) => <Badge key={t} className="bg-surface-muted text-muted">{t}</Badge>)}{c.reference && <span className="text-xs text-primary">{c.reference}</span>}</div>
              {c.resume && <p className="text-muted">{c.resume}</p>}
              {c.texte && <p className="line-clamp-3 whitespace-pre-line text-xs text-subtle">{c.texte}</p>}
              <div className="flex flex-wrap gap-2">
                {q.data.droits.manage && c.statut !== "valide" && <Button size="sm" onClick={() => agir(c, "valider")}><Check /> Valider</Button>}
                {q.data.droits.manage && c.statut !== "retire" && <Button size="sm" variant="ghost" onClick={() => agir(c, "retirer")}><X /> Retirer</Button>}
                {c.vues !== null && <span className="self-center text-xs text-subtle">{c.vues} utilisation(s){c.auteur ? ` · proposé par ${c.auteur}` : ""}</span>}
              </div>
            </li>
          ))}</ul>
        ) : <EmptyState title="Aucun contenu dans cette file" />}
      </Card>
      {creation && q.data && <Edition liste={q.data} onClose={() => setCreation(false)} />}
    </div>
  );
}

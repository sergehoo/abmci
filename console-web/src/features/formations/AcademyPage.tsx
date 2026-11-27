import { useQuery, useQueryClient } from "@tanstack/react-query";
import { GraduationCap, Plus, X } from "lucide-react";
import { useState } from "react";
import { FidelePicker } from "@/components/data/FidelePicker";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Switch } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/features/auth/session";
import { api, ApiError } from "@/lib/api";
import { can } from "@/lib/permissions";
import type { Ref } from "@/lib/types";
import { cn } from "@/lib/utils";
import { EditeurCours, SuiviApprenants } from "./EditeurCours";

type CoursConsole = {
  id: number; formation: { id: number; nom: string; slug: string; theme: string }; resume: string; niveau: string; niveau_label: string;
  publie: boolean; ouvert_a_tous: boolean; seuil_reussite: number; eglise: { id: number; name: string } | null;
  formateurs: { id: number; name: string; fidele: number | null }[]; inscrits: number; certifies: number; chapitres: number; ressources: number;
  droits: { update: boolean };
};
type Liste = { cours: CoursConsole[]; formations_disponibles: { id: number; nom: string }[]; droits: { create: boolean; national: boolean } };

function Activation({ liste, onClose }: { liste: Liste; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const session = useSession().data ?? undefined;
  const eglises = (session?.eglises ?? []).filter((e) => can(session, "formation.create", e.id));
  const [f, setF] = useState({ formation: String(liste.formations_disponibles[0]?.id ?? ""), resume: "", niveau: "debutant", eglise: liste.droits.national ? "" : String(eglises[0]?.id ?? ""), ouvert_a_tous: true });
  const [formateurs, setFormateurs] = useState<Ref[]>([]);
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const creer = async () => {
    try {
      await api("/console/academy/cours/", { method: "POST", body: { ...f, formation: Number(f.formation), eglise: f.eglise ? Number(f.eglise) : null, formateurs: formateurs.map((x) => x.id) } });
      qc.invalidateQueries({ queryKey: ["academy"] });
      toast.success("Cours en ligne créé : ajoutez son contenu puis publiez-le.");
      onClose();
    } catch (e) {
      setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message });
    }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-2xl" title="Mettre un parcours en ligne"
      footer={<><Button variant="outline" onClick={onClose}>Annuler</Button><Button onClick={creer} disabled={!f.formation}>Créer</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Parcours du catalogue" error={erreurs.formation} className="sm:col-span-2">{(p) => <Select {...p} className="h-10 w-full" value={f.formation} onChange={(e) => setF({ ...f, formation: e.target.value })}>{liste.formations_disponibles.map((x) => <option key={x.id} value={x.id}>{x.nom}</option>)}</Select>}</Field>
        <Field label="Résumé" className="sm:col-span-2">{(p) => <Input {...p} maxLength={300} value={f.resume} onChange={(e) => setF({ ...f, resume: e.target.value })} />}</Field>
        <Field label="Niveau">{(p) => <Select {...p} className="h-10 w-full" value={f.niveau} onChange={(e) => setF({ ...f, niveau: e.target.value })}><option value="debutant">Débutant</option><option value="intermediaire">Intermédiaire</option><option value="avance">Avancé</option></Select>}</Field>
        <Field label="Responsable">{(p) => <Select {...p} className="h-10 w-full" value={f.eglise} onChange={(e) => setF({ ...f, eglise: e.target.value })}>{liste.droits.national && <option value="">National</option>}{eglises.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</Select>}</Field>
        <div className="sm:col-span-2 space-y-2">
          <FidelePicker label="Ajouter un formateur" value={null} onChange={(r) => r && !formateurs.some((x) => x.id === r.id) && setFormateurs([...formateurs, r])} />
          <p className="flex flex-wrap gap-1">{formateurs.map((x) => <Badge key={x.id}>{x.name} <button type="button" aria-label={`Retirer ${x.name}`} onClick={() => setFormateurs(formateurs.filter((y) => y.id !== x.id))}><X className="size-3" /></button></Badge>)}</p>
        </div>
        <span className="flex items-center gap-2 text-sm"><Switch checked={f.ouvert_a_tous} onChange={(v) => setF({ ...f, ouvert_a_tous: v })} label="Ouvert aux non-fidèles" /> Ouvert aux non-fidèles</span>
        {erreurs.detail && <p role="alert" className="text-sm text-danger sm:col-span-2">{erreurs.detail}</p>}
      </div>
    </Dialog>
  );
}

export function AcademyPage() {
  const toast = useToast();
  const q = useQuery({ queryKey: ["academy"], queryFn: () => api<Liste>("/console/academy/cours/") });
  const [creation, setCreation] = useState(false);
  const [ouvert, setOuvert] = useState<{ id: number; onglet: "contenu" | "apprenants" } | null>(null);
  const cours = q.data?.cours.find((c) => c.id === ouvert?.id);
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><GraduationCap className="size-5 text-primary" /> Alliance Academy</h1>
          <p className="text-sm text-muted">Les parcours du catalogue en version en ligne : chapitres, vidéos, audios, PDF, évaluations et certificats. Les formateurs désignés gèrent aussi le contenu depuis leur espace du portail.</p>
        </div>
        {q.data?.droits.create && q.data.formations_disponibles.length > 0 && <Button onClick={() => setCreation(true)}><Plus /> Mettre un parcours en ligne</Button>}
      </div>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-24" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.cours.length ? (
          <ul className="divide-y divide-border">{q.data.cours.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
              <span className="min-w-0 flex-1"><span className="block font-medium text-foreground">{c.formation.nom}</span>
                <span className="block text-xs text-subtle">{c.formation.theme} · {c.niveau_label} · {c.chapitres} chapitre(s), {c.ressources} ressource(s) · {c.eglise?.name ?? "National"}{c.formateurs.length ? ` · ${c.formateurs.map((x) => x.name).join(", ")}` : ""}</span></span>
              <Badge>{c.inscrits} inscrit(s) · {c.certifies} certifié(s)</Badge>
              <Badge className={cn(c.publie ? "bg-success/15 text-success" : "bg-surface-muted text-muted")}>{c.publie ? "Publié" : "Brouillon"}</Badge>
              {c.droits.update && <Button size="sm" variant="outline" onClick={() => setOuvert({ id: c.id, onglet: "contenu" })}>Contenu</Button>}
              <Button size="sm" variant="ghost" onClick={() => setOuvert({ id: c.id, onglet: "apprenants" })}>Apprenants</Button>
            </li>
          ))}</ul>
        ) : <EmptyState title="Aucun cours en ligne">Mettez en ligne un parcours du catalogue (baptême, discipulat, mariage…).</EmptyState>}
      </Card>
      {creation && q.data && <Activation liste={q.data} onClose={() => setCreation(false)} />}
      {ouvert && (
        <Dialog open onOpenChange={(o) => !o && setOuvert(null)} className="max-w-4xl" title={cours?.formation.nom ?? "Cours"}>
          {ouvert.onglet === "contenu" ? <EditeurCours id={ouvert.id} notifier={(m, erreur) => (erreur ? toast.error(m) : toast.success(m))} /> : <SuiviApprenants id={ouvert.id} />}
        </Dialog>
      )}
    </div>
  );
}

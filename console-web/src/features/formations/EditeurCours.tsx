/* Éditeur de contenu d'un cours Alliance Academy — fichier identique dans la console et dans l'espace formateur
   du portail (API commune /academy/gestion/…, autorisations vérifiées par le serveur). */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, ListChecks, Music, Plus, Trash2, Type, Video } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle, Input, Select, Skeleton } from "@/components/ui/primitives";
import { api, apiForm, ensureCsrf } from "@/lib/api";

type Question = { id: number; texte: string; choix: string[]; bonnes: number[]; explication: string };
type Evaluation = { id: number; titre: string; consigne: string; tentatives_max: number; chapitre: number | null; questions: Question[] };
type Ressource = { id: number; type: string; type_label: string; titre: string; contenu: string; youtube_id: string; fichier: string | null; duree_minutes: number };
type Chapitre = { id: number; ordre: number; titre: string; resume: string; ressources: Ressource[]; evaluations: Evaluation[] };
export type CoursGestion = { id: number; titre: string; resume: string; publie: boolean; seuil_reussite: number; chapitres: Chapitre[]; evaluation_finale: Evaluation[]; droits: { publier: boolean } };
type Apprenant = { id: number; nom: string; statut: string; progression: number; derniere_activite: string | null; scores: Record<string, number | null>; certificat: string | null };
type Suivi = { apprenants: Apprenant[]; evaluations: string[]; statistiques: { inscrits: number; certifies: number; progression_moyenne: number; score_moyen: number | null } };

const ICONES = { texte: Type, video: Video, audio: Music, pdf: FileText } as const;
const zone = "w-full rounded-lg border border-border bg-surface p-2 text-sm";

function useAction(id: number, notifier: (m: string, erreur?: boolean) => void) {
  const qc = useQueryClient();
  return async (fn: () => Promise<unknown>, succes?: string) => {
    try {
      await ensureCsrf();
      await fn();
      if (succes) notifier(succes);
      qc.invalidateQueries({ queryKey: ["academy-gestion", id] });
      return true;
    } catch (e) {
      notifier((e as Error).message, true);
      return false;
    }
  };
}

function NouvelleRessource({ chapitre, agir }: { chapitre: number; agir: ReturnType<typeof useAction> }) {
  const vide = { type: "texte", titre: "", contenu: "", youtube: "", duree_minutes: "5" };
  const [f, setF] = useState(vide);
  const [fichier, setFichier] = useState<File | null>(null);
  const envoyer = async () => {
    const ok = await agir(() => {
      if (f.type === "audio" || f.type === "pdf") {
        const form = new FormData();
        Object.entries(f).forEach(([k, v]) => form.append(k, v));
        if (fichier) form.append("fichier", fichier);
        return apiForm(`/academy/gestion/chapitres/${chapitre}/ressources/`, form);
      }
      return api(`/academy/gestion/chapitres/${chapitre}/ressources/`, { method: "POST", body: { ...f, duree_minutes: Number(f.duree_minutes) } });
    }, "Ressource ajoutée");
    if (ok) { setF(vide); setFichier(null); }
  };
  return (
    <div className="grid gap-2 rounded-lg bg-surface-muted p-3 sm:grid-cols-4">
      <Select aria-label="Type de ressource" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>
        <option value="texte">Texte</option><option value="video">Vidéo YouTube</option><option value="audio">Audio</option><option value="pdf">PDF</option>
      </Select>
      <Input aria-label="Titre de la ressource" placeholder="Titre" value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} className="sm:col-span-2" />
      <Input aria-label="Durée (minutes)" type="number" min={1} value={f.duree_minutes} onChange={(e) => setF({ ...f, duree_minutes: e.target.value })} />
      {f.type === "texte" && <textarea aria-label="Contenu" rows={4} className={`${zone} sm:col-span-4`} value={f.contenu} onChange={(e) => setF({ ...f, contenu: e.target.value })} />}
      {f.type === "video" && <Input aria-label="Adresse YouTube" placeholder="https://youtu.be/…" value={f.youtube} onChange={(e) => setF({ ...f, youtube: e.target.value })} className="sm:col-span-4" />}
      {(f.type === "audio" || f.type === "pdf") && <input aria-label="Fichier" type="file" accept={f.type === "pdf" ? "application/pdf" : "audio/*"} onChange={(e) => setFichier(e.target.files?.[0] ?? null)} className="text-sm sm:col-span-4" />}
      <Button size="sm" className="sm:col-start-4" disabled={!f.titre.trim()} onClick={envoyer}><Plus /> Ajouter</Button>
    </div>
  );
}

function EditeurEvaluation({ e, agir }: { e: Evaluation; agir: ReturnType<typeof useAction> }) {
  const vide = { texte: "", choix: "", bonnes: [] as number[], explication: "" };
  const [q, setQ] = useState(vide);
  const choix = q.choix.split("\n").map((s) => s.trim()).filter(Boolean);
  return (
    <div className="space-y-2 rounded-lg border border-border p-3">
      <div className="flex items-center gap-2"><ListChecks className="size-4 text-primary" /><strong className="flex-1">{e.titre}</strong>
        <Badge>{e.questions.length} question(s) · {e.tentatives_max} tentative(s)</Badge>
        <Button variant="ghost" size="sm" aria-label={`Supprimer l'évaluation ${e.titre}`} onClick={() => agir(() => api(`/academy/gestion/evaluations/${e.id}/`, { method: "DELETE" }))}><Trash2 /></Button></div>
      <ol className="list-decimal space-y-1 pl-6 text-sm">
        {e.questions.map((x) => (
          <li key={x.id}><span className="font-medium">{x.texte}</span> — {x.choix.map((c, i) => <span key={i} className={x.bonnes.includes(i) ? "font-semibold text-success" : "text-muted"}>{i ? " · " : ""}{c}</span>)}
            <button type="button" className="ml-2 text-xs text-danger" onClick={() => agir(() => api(`/academy/gestion/questions/${x.id}/`, { method: "DELETE" }))}>retirer</button></li>
        ))}
      </ol>
      <div className="grid gap-2 sm:grid-cols-2">
        <Input aria-label="Nouvelle question" placeholder="Question" value={q.texte} onChange={(ev) => setQ({ ...q, texte: ev.target.value })} className="sm:col-span-2" />
        <textarea aria-label="Propositions (une par ligne)" rows={3} placeholder="Une proposition par ligne" className={zone} value={q.choix} onChange={(ev) => setQ({ ...q, choix: ev.target.value, bonnes: [] })} />
        <fieldset className="space-y-1 text-sm"><legend className="text-xs text-subtle">Bonne(s) réponse(s)</legend>
          {choix.map((c, i) => <label key={i} className="flex items-center gap-2"><input type="checkbox" checked={q.bonnes.includes(i)} onChange={() => setQ({ ...q, bonnes: q.bonnes.includes(i) ? q.bonnes.filter((b) => b !== i) : [...q.bonnes, i] })} /> {c}</label>)}
        </fieldset>
        <Input aria-label="Explication" placeholder="Explication (montrée après correction)" value={q.explication} onChange={(ev) => setQ({ ...q, explication: ev.target.value })} className="sm:col-span-2" />
        <Button size="sm" className="sm:col-start-2" disabled={!q.texte.trim() || choix.length < 2 || !q.bonnes.length}
          onClick={async () => { if (await agir(() => api(`/academy/gestion/evaluations/${e.id}/`, { method: "POST", body: { texte: q.texte, choix, bonnes: q.bonnes, explication: q.explication } }), "Question ajoutée")) setQ(vide); }}>
          <Plus /> Ajouter la question</Button>
      </div>
    </div>
  );
}

function NouvelleEvaluation({ cours, chapitre, agir }: { cours: number; chapitre: number | null; agir: ReturnType<typeof useAction> }) {
  const [titre, setTitre] = useState("");
  return (
    <div className="flex flex-wrap gap-2">
      <Input aria-label={chapitre ? "Nouvelle évaluation du chapitre" : "Nouvelle évaluation finale"} placeholder={chapitre ? "Évaluation du chapitre" : "Évaluation finale"} value={titre} onChange={(e) => setTitre(e.target.value)} />
      <Button size="sm" variant="outline" disabled={!titre.trim()} onClick={async () => { if (await agir(() => api(`/academy/gestion/cours/${cours}/evaluations/`, { method: "POST", body: { titre, chapitre } }), "Évaluation créée")) setTitre(""); }}><Plus /> Évaluation</Button>
    </div>
  );
}

export function SuiviApprenants({ id }: { id: number }) {
  const q = useQuery({ queryKey: ["academy-gestion", id, "apprenants"], queryFn: () => api<Suivi>(`/academy/gestion/cours/${id}/apprenants/`) });
  if (q.isPending) return <Skeleton className="h-24" />;
  if (q.isError) return <p className="text-sm text-danger">{q.error.message}</p>;
  const s = q.data;
  return (
    <div className="space-y-3 text-sm">
      <p className="flex flex-wrap gap-2"><Badge>{s.statistiques.inscrits} inscrit(s)</Badge><Badge>{s.statistiques.certifies} certifié(s)</Badge>
        <Badge>Progression moyenne {s.statistiques.progression_moyenne} %</Badge>{s.statistiques.score_moyen !== null && <Badge>Score moyen {s.statistiques.score_moyen} %</Badge>}</p>
      {s.apprenants.length ? (
        <div className="overflow-x-auto"><table className="w-full">
          <thead className="text-left text-xs text-subtle"><tr><th className="py-1">Apprenant</th><th>Progression</th>{s.evaluations.map((e) => <th key={e}>{e}</th>)}<th>Certificat</th></tr></thead>
          <tbody className="divide-y divide-border">{s.apprenants.map((a) => (
            <tr key={a.id}><td className="py-1.5">{a.nom}</td><td>{a.progression} %</td>{s.evaluations.map((e) => <td key={e}>{a.scores[e] ?? "—"}{a.scores[e] !== null ? " %" : ""}</td>)}<td>{a.certificat ? "✔" : "—"}</td></tr>
          ))}</tbody>
        </table></div>
      ) : <p className="text-muted">Aucun inscrit pour l'instant.</p>}
    </div>
  );
}

export function EditeurCours({ id, notifier }: { id: number; notifier: (m: string, erreur?: boolean) => void }) {
  const q = useQuery({ queryKey: ["academy-gestion", id], queryFn: () => api<CoursGestion>(`/academy/gestion/cours/${id}/`) });
  const agir = useAction(id, notifier);
  const [chapitre, setChapitre] = useState("");
  if (q.isPending) return <Skeleton className="h-48" />;
  if (q.isError) return <p className="text-sm text-danger">{q.error.message}</p>;
  const c = q.data;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge>{c.publie ? "Publié" : "Brouillon"}</Badge><span className="text-muted">Seuil de réussite : {c.seuil_reussite} %</span>
        {c.droits.publier && <Button size="sm" variant="outline" className="ml-auto" onClick={() => agir(() => api(`/academy/gestion/cours/${id}/`, { method: "PATCH", body: { publie: !c.publie } }), c.publie ? "Cours dépublié" : "Cours publié")}>{c.publie ? "Dépublier" : "Publier"}</Button>}
      </div>
      {c.chapitres.map((ch) => (
        <Card key={ch.id}>
          <CardHeader><CardTitle>{ch.ordre}. {ch.titre}</CardTitle>
            <Button variant="ghost" size="sm" aria-label={`Supprimer le chapitre ${ch.titre}`} onClick={() => window.confirm("Supprimer ce chapitre et son contenu ?") && agir(() => api(`/academy/gestion/chapitres/${ch.id}/`, { method: "DELETE" }), "Chapitre supprimé")}><Trash2 /></Button></CardHeader>
          <div className="space-y-3 px-5 pb-5 text-sm">
            <ul className="divide-y divide-border">{ch.ressources.map((r) => {
              const Icone = ICONES[r.type as keyof typeof ICONES] ?? Type;
              return <li key={r.id} className="flex items-center gap-2 py-1.5"><Icone className="size-4 text-primary" /><span className="flex-1">{r.titre}</span><span className="text-xs text-subtle">{r.type_label} · {r.duree_minutes} min</span>
                <Button variant="ghost" size="sm" aria-label={`Supprimer ${r.titre}`} onClick={() => agir(() => api(`/academy/gestion/ressources/${r.id}/`, { method: "DELETE" }))}><Trash2 /></Button></li>;
            })}</ul>
            <NouvelleRessource chapitre={ch.id} agir={agir} />
            {ch.evaluations.map((e) => <EditeurEvaluation key={e.id} e={e} agir={agir} />)}
            <NouvelleEvaluation cours={id} chapitre={ch.id} agir={agir} />
          </div>
        </Card>
      ))}
      <div className="flex flex-wrap gap-2">
        <Input aria-label="Nouveau chapitre" placeholder="Titre du nouveau chapitre" value={chapitre} onChange={(e) => setChapitre(e.target.value)} />
        <Button onClick={async () => { if (await agir(() => api(`/academy/gestion/cours/${id}/chapitres/`, { method: "POST", body: { titre: chapitre, ordre: c.chapitres.length + 1 } }), "Chapitre ajouté")) setChapitre(""); }} disabled={!chapitre.trim()}><Plus /> Chapitre</Button>
      </div>
      <Card><CardHeader><CardTitle>Évaluation finale</CardTitle></CardHeader>
        <div className="space-y-3 px-5 pb-5">{c.evaluation_finale.map((e) => <EditeurEvaluation key={e.id} e={e} agir={agir} />)}<NouvelleEvaluation cours={id} chapitre={null} agir={agir} /></div>
      </Card>
    </div>
  );
}

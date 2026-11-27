import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileAudio, Languages, Sparkles, Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Badge, Card, Input, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, apiForm } from "@/lib/api";
import { cn, formatDate } from "@/lib/utils";

type Fiche = { titre?: string; verset_cle?: string; questions?: string[]; application?: string; priere?: string };
type Traduction = { id: number; langue: string; label: string; statut: string; statut_label: string; erreur: string; resume: string; fiche: Fiche; nb_sous_titres: number };
type Analyse = {
  id: number; statut: string; statut_label: string; erreur: string; source: string; transcription: string; nb_segments: number; resume: string;
  chapitres: { debut_secondes: number | null; titre: string; resume: string }[]; versets: { reference: string; texte: string }[]; fiche: Fiche; mots_cles: string[];
  valide_par: string | null; traductions: Traduction[];
};
type Detail = { media: { id: number; titre: string; orateur: string; slug: string; publie: boolean }; analyse: Analyse | null; configure: boolean; droits: { update: boolean; manage: boolean } };
type Liste = { configure: boolean; langues: { code: string; label: string }[]; medias: { id: number; titre: string; orateur: string; date: string | null; publie: boolean; statut: string | null; statut_label: string }[] };
const COULEURS: Record<string, string> = { a_valider: "bg-warning/15 text-warning", publiee: "bg-success/15 text-success", erreur: "bg-danger/10 text-danger", en_cours: "bg-primary/10 text-primary" };
const zone = "w-full rounded-lg border border-border bg-surface p-2 text-sm";

function Releture({ d, onSave }: { d: Detail; onSave: (corps: object) => Promise<void> }) {
  const a = d.analyse!;
  const [resume, setResume] = useState(a.resume);
  const [fiche, setFiche] = useState<Fiche>(a.fiche);
  const [chapitres, setChapitres] = useState(a.chapitres);
  useEffect(() => { setResume(a.resume); setFiche(a.fiche); setChapitres(a.chapitres); }, [a.resume, a.fiche, a.chapitres]);
  return (
    <div className="space-y-3 text-sm">
      <Field label="Résumé">{(p) => <textarea {...p} rows={5} className={zone} value={resume} onChange={(e) => setResume(e.target.value)} />}</Field>
      <fieldset className="space-y-1"><legend className="text-xs text-subtle">Chapitres</legend>
        {chapitres.map((c, i) => (
          <div key={i} className="flex items-center gap-2"><span className="w-14 text-xs text-subtle">{c.debut_secondes !== null ? `${Math.floor(c.debut_secondes / 60)}:${String(c.debut_secondes % 60).padStart(2, "0")}` : "—"}</span>
            <Input aria-label={`Chapitre ${i + 1}`} value={c.titre} onChange={(e) => setChapitres(chapitres.map((x, j) => (j === i ? { ...x, titre: e.target.value } : x)))} /></div>
        ))}
      </fieldset>
      <div><span className="text-xs text-subtle">Versets cités (texte LSG en base)</span>
        <ul className="list-disc pl-5">{a.versets.map((v, i) => <li key={i}><strong>{v.reference}</strong>{v.texte ? ` — ${v.texte}` : " (texte non disponible)"}</li>)}</ul></div>
      <div className="grid gap-2 sm:grid-cols-2">
        <Field label="Titre de la fiche">{(p) => <Input {...p} value={fiche.titre ?? ""} onChange={(e) => setFiche({ ...fiche, titre: e.target.value })} />}</Field>
        <Field label="Verset clé">{(p) => <Input {...p} value={fiche.verset_cle ?? ""} onChange={(e) => setFiche({ ...fiche, verset_cle: e.target.value })} />}</Field>
        <Field label="Questions (une par ligne)" className="sm:col-span-2">{(p) => <textarea {...p} rows={3} className={zone} value={(fiche.questions ?? []).join("\n")} onChange={(e) => setFiche({ ...fiche, questions: e.target.value.split("\n") })} />}</Field>
        <Field label="Application">{(p) => <textarea {...p} rows={2} className={zone} value={fiche.application ?? ""} onChange={(e) => setFiche({ ...fiche, application: e.target.value })} />}</Field>
        <Field label="Prière">{(p) => <textarea {...p} rows={2} className={zone} value={fiche.priere ?? ""} onChange={(e) => setFiche({ ...fiche, priere: e.target.value })} />}</Field>
      </div>
      {d.droits.update && <Button variant="outline" onClick={() => onSave({ resume, chapitres, fiche: { ...fiche, questions: (fiche.questions ?? []).map((q) => q.trim()).filter(Boolean) } })}>Enregistrer la relecture</Button>}
    </div>
  );
}

function Detail_({ id, langues, onClose }: { id: number; langues: Liste["langues"]; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({
    queryKey: ["predication", id], queryFn: () => api<Detail>(`/console/ia/predications/${id}/`),
    refetchInterval: (r) => (r.state.data?.analyse?.statut === "en_cours" || r.state.data?.analyse?.traductions.some((t) => t.statut === "en_cours") ? 5000 : false),
  });
  const [texte, setTexte] = useState("");
  const [fichier, setFichier] = useState<File | null>(null);
  const agir = async (fn: () => Promise<unknown>, succes: string) => {
    try { await fn(); toast.success(succes); qc.invalidateQueries({ queryKey: ["predication", id] }); qc.invalidateQueries({ queryKey: ["predications"] }); }
    catch (e) { toast.error((e as Error).message); }
  };
  const d = q.data;
  const a = d?.analyse;
  const importer = () => {
    const form = new FormData();
    if (fichier) form.append("fichier", fichier); else form.append("texte", texte);
    return agir(() => apiForm(`/console/ia/predications/${id}/`, form), "Transcription importée.");
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-4xl" title={d?.media.titre ?? "Prédication"} description={d?.media.orateur}>
      {q.isPending ? <Skeleton className="h-40" /> : q.isError ? <ErrorState message={q.error.message} /> : d && (
        <div className="space-y-5 text-sm">
          {!d.configure && <p className="rounded-lg bg-warning/10 p-2">Clé de l'API Anthropic absente : l'import reste possible, l'analyse et la traduction sont indisponibles.</p>}
          {a && <p className="flex flex-wrap items-center gap-2"><Badge className={COULEURS[a.statut]}>{a.statut_label}</Badge><span className="text-xs text-subtle">Source : {a.source.toUpperCase()}{a.nb_segments ? ` · ${a.nb_segments} sous-titres horodatés` : ""}{a.valide_par ? ` · publiée par ${a.valide_par}` : ""}</span>{a.erreur && <span className="text-danger">{a.erreur}</span>}</p>}
          {d.droits.update && (
            <Card className="space-y-2 p-4">
              <p className="font-medium">{a ? "Remplacer la transcription" : "Importer la transcription"}</p>
              <p className="text-xs text-subtle">Fichier de sous-titres (.vtt, .srt — par exemple exporté de YouTube Studio) ou texte collé. Aucune transcription automatique de l'audio n'est faite ici.</p>
              <input aria-label="Fichier de transcription" type="file" accept=".vtt,.srt,.txt,text/vtt,text/plain" onChange={(e) => setFichier(e.target.files?.[0] ?? null)} className="text-sm" />
              {!fichier && <textarea aria-label="Transcription (texte)" rows={4} className={zone} value={texte} onChange={(e) => setTexte(e.target.value)} placeholder="Ou collez la transcription ici…" />}
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="outline" disabled={!fichier && texte.trim().length < 200} onClick={importer}><Upload /> Importer</Button>
                {a && <Button size="sm" disabled={!d.configure || a.statut === "en_cours"} onClick={() => agir(() => api(`/console/ia/predications/${id}/`, { method: "POST", body: { action: "analyser" } }), "Analyse lancée : elle se met à jour automatiquement.")}><Sparkles /> {a.statut === "transcription" ? "Analyser avec l'IA" : "Relancer l'analyse"}</Button>}
              </div>
            </Card>
          )}
          {a && ["a_valider", "publiee"].includes(a.statut) && (
            <>
              <Releture d={d} onSave={(corps) => agir(() => api(`/console/ia/predications/${id}/`, { method: "PATCH", body: corps }), "Relecture enregistrée.")} />
              {d.droits.manage && <div className="flex flex-wrap gap-2">{a.statut === "publiee"
                ? <Button variant="outline" onClick={() => agir(() => api(`/console/ia/predications/${id}/`, { method: "POST", body: { action: "depublier" } }), "Synthèse retirée du portail.")}>Retirer du portail</Button>
                : <Button onClick={() => agir(() => api(`/console/ia/predications/${id}/`, { method: "POST", body: { action: "publier" } }), "Synthèse publiée.")}>Publier après relecture</Button>}</div>}
              <Card className="space-y-3 p-4">
                <p className="flex items-center gap-2 font-medium"><Languages className="size-4" /> Traductions</p>
                <div className="flex flex-wrap gap-2">{langues.map((l) => <Button key={l.code} size="sm" variant="outline" disabled={!d.configure || !d.droits.update} onClick={() => agir(() => api(`/console/ia/predications/${id}/traductions/`, { method: "POST", body: { langue: l.code } }), "Traduction lancée.")}>{a.traductions.some((t) => t.langue === l.code) ? "Retraduire" : "Traduire"} — {l.label}</Button>)}</div>
                <ul className="divide-y divide-border">{a.traductions.map((t) => (
                  <li key={t.id} className="space-y-1 py-2">
                    <p className="flex flex-wrap items-center gap-2"><strong>{t.label}</strong><Badge className={COULEURS[t.statut]}>{t.statut_label}</Badge>{t.erreur && <span className="text-danger">{t.erreur}</span>}
                      {t.nb_sous_titres > 0 && <><a className="text-primary hover:underline" href={`/api/v2/console/ia/traductions/${t.id}/?format=vtt`} download><Download className="inline size-3" /> .vtt</a><a className="text-primary hover:underline" href={`/api/v2/console/ia/traductions/${t.id}/?format=srt`} download>.srt</a></>}</p>
                    {t.resume && <p className="text-muted">{t.resume}</p>}
                    {d.droits.manage && ["a_valider", "publiee"].includes(t.statut) && <Button size="sm" variant="ghost" onClick={() => agir(() => api(`/console/ia/traductions/${t.id}/`, { method: "POST", body: { action: t.statut === "publiee" ? "depublier" : "publier" } }), t.statut === "publiee" ? "Traduction retirée." : "Traduction publiée.")}>{t.statut === "publiee" ? "Retirer" : "Publier après relecture"}</Button>}
                  </li>
                ))}</ul>
                <p className="text-xs text-subtle">Dioula et baoulé : traductions expérimentales, à faire relire par un locuteur avant publication.</p>
              </Card>
            </>
          )}
        </div>
      )}
    </Dialog>
  );
}

export function PredicationsPage() {
  const [recherche, setRecherche] = useState("");
  const [ouvert, setOuvert] = useState<number | null>(null);
  const q = useQuery({ queryKey: ["predications", recherche], queryFn: () => api<Liste>(`/console/ia/predications/?q=${encodeURIComponent(recherche)}`) });
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><FileAudio className="size-5 text-primary" /> Prédications intelligentes</h1>
        <p className="text-sm text-muted">À partir de la transcription : résumé, chapitres, versets, fiche de méditation et traductions préparés par l'IA, relus puis publiés sur le portail et dans l'application.</p>
      </div>
      <Input aria-label="Rechercher une prédication" placeholder="Rechercher…" value={recherche} onChange={(e) => setRecherche(e.target.value)} className="w-64" />
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-24" /> : q.isError ? <ErrorState message={q.error.message} /> : q.data.medias.length ? (
          <ul className="divide-y divide-border">{q.data.medias.map((m) => (
            <li key={m.id}><button type="button" onClick={() => setOuvert(m.id)} className="flex w-full flex-wrap items-center gap-3 px-5 py-3 text-left text-sm hover:bg-surface-muted">
              <span className="min-w-0 flex-1"><span className="block font-medium">{m.titre}</span><span className="block text-xs text-subtle">{m.orateur}{m.date ? ` · ${formatDate(m.date)}` : ""}{m.publie ? "" : " · non publiée"}</span></span>
              <Badge className={cn(m.statut ? COULEURS[m.statut] : "bg-surface-muted text-muted")}>{m.statut_label}</Badge>
            </button></li>
          ))}</ul>
        ) : <EmptyState title="Aucune prédication vidéo ou audio" />}
      </Card>
      {ouvert !== null && q.data && <Detail_ id={ouvert} langues={q.data.langues} onClose={() => setOuvert(null)} />}
    </div>
  );
}

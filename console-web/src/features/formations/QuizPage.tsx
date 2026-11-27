import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpenCheck, Check, Plus, X } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Switch } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/features/auth/session";
import { api, ApiError } from "@/lib/api";
import { can } from "@/lib/permissions";
import { cn, depuisSaisieLocale, formatDate, formatDateTime } from "@/lib/utils";

type QuestionQuiz = {
  id: number; texte: string; choix: string[]; bonne_reponse: number; explication: string; livre: string; chapitre: number; verset_debut: number | null;
  verset_fin: number | null; reference: string; niveau: string; niveau_label: string; theme: string; statut: string; statut_label: string;
  auteur: string | null; valide_par: string | null; derniere_utilisation: string | null;
};
type Banque = { count: number; results: QuestionQuiz[]; compteurs: Record<string, number>; livres: string[]; niveaux: { code: string; label: string }[]; droits: { update: boolean; manage: boolean } };
type ChallengeConsole = { id: number; titre: string; description: string; niveau: string; debut: string; fin: string; publie: boolean; eglise: { id: number; name: string } | null; questions: number[]; participants: number; droits: { update: boolean } };
type Stats = { participations: number; joueurs: number; reussite: number; par_jour: { jour: string; participations: number; joueurs: number }[]; difficiles: (QuestionQuiz & { reussite: number })[]; banque: Record<string, number> };

function EditionQuestion({ banque, question, onClose }: { banque: Banque; question?: QuestionQuiz; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState({
    texte: question?.texte ?? "", choix: question?.choix.join("\n") ?? "", bonne_reponse: question?.bonne_reponse ?? 0, explication: question?.explication ?? "",
    livre: question?.livre ?? "Genèse", chapitre: String(question?.chapitre ?? 1), verset_debut: String(question?.verset_debut ?? ""), verset_fin: String(question?.verset_fin ?? ""),
    niveau: question?.niveau ?? "decouverte", theme: question?.theme ?? "",
  });
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const choix = f.choix.split("\n").map((s) => s.trim()).filter(Boolean);
  const enregistrer = async () => {
    try {
      const body = { ...f, choix, chapitre: Number(f.chapitre), verset_debut: f.verset_debut ? Number(f.verset_debut) : null, verset_fin: f.verset_fin ? Number(f.verset_fin) : null };
      await api(question ? `/console/quiz/questions/${question.id}/` : "/console/quiz/questions/", { method: question ? "PATCH" : "POST", body });
      qc.invalidateQueries({ queryKey: ["quiz"] });
      toast.success("Question enregistrée : elle doit être validée avant publication.");
      onClose();
    } catch (e) {
      setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message });
    }
  };
  const t = (k: keyof typeof f) => ({ value: String(f[k]), onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value }) });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-2xl" title={question ? "Modifier la question" : "Nouvelle question"}
      footer={<><Button variant="outline" onClick={onClose}>Annuler</Button><Button onClick={enregistrer} disabled={!f.texte.trim() || choix.length < 2}>Enregistrer</Button></>}>
      <div className="grid gap-3 sm:grid-cols-4">
        <Field label="Question" error={erreurs.texte} className="sm:col-span-4">{(p) => <Input {...p} maxLength={400} {...t("texte")} />}</Field>
        <Field label="Propositions (une par ligne, 2 à 4)" error={erreurs.choix} className="sm:col-span-2">{(p) => <textarea {...p} rows={4} className="w-full rounded-lg border border-border bg-surface p-2 text-sm" {...t("choix")} />}</Field>
        <Field label="Bonne réponse" error={erreurs.bonne_reponse} className="sm:col-span-2">{(p) => <Select {...p} className="h-10 w-full" value={f.bonne_reponse} onChange={(e) => setF({ ...f, bonne_reponse: Number(e.target.value) })}>{choix.map((c, i) => <option key={i} value={i}>{c}</option>)}</Select>}</Field>
        <Field label="Livre" error={erreurs.livre}>{(p) => <Select {...p} className="h-10 w-full" {...t("livre")}>{banque.livres.map((l) => <option key={l}>{l}</option>)}</Select>}</Field>
        <Field label="Chapitre">{(p) => <Input {...p} type="number" min={1} {...t("chapitre")} />}</Field>
        <Field label="Verset">{(p) => <Input {...p} type="number" min={1} {...t("verset_debut")} />}</Field>
        <Field label="Jusqu'au verset" error={erreurs.verset_fin}>{(p) => <Input {...p} type="number" min={1} {...t("verset_fin")} />}</Field>
        <Field label="Niveau">{(p) => <Select {...p} className="h-10 w-full" {...t("niveau")}>{banque.niveaux.map((n) => <option key={n.code} value={n.code}>{n.label}</option>)}</Select>}</Field>
        <Field label="Thème" className="sm:col-span-3">{(p) => <Input {...p} maxLength={60} {...t("theme")} />}</Field>
        <Field label="Explication (montrée à la correction)" className="sm:col-span-4">{(p) => <textarea {...p} rows={2} className="w-full rounded-lg border border-border bg-surface p-2 text-sm" {...t("explication")} />}</Field>
        {erreurs.detail && <p role="alert" className="text-sm text-danger sm:col-span-4">{erreurs.detail}</p>}
      </div>
    </Dialog>
  );
}

function BanqueQuestions() {
  const qc = useQueryClient();
  const toast = useToast();
  const [statut, setStatut] = useState("proposee");
  const [recherche, setRecherche] = useState("");
  const [edition, setEdition] = useState<QuestionQuiz | "nouvelle" | null>(null);
  const q = useQuery({ queryKey: ["quiz", "questions", statut, recherche], queryFn: () => api<Banque>(`/console/quiz/questions/?statut=${statut}&q=${encodeURIComponent(recherche)}&page_size=100`) });
  const agir = async (x: QuestionQuiz, action: string) => {
    try {
      await api(`/console/quiz/questions/${x.id}/`, { method: "POST", body: { action } });
      qc.invalidateQueries({ queryKey: ["quiz"] });
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {[["proposee", "À valider"], ["validee", "Validées"], ["retiree", "Retirées"]].map(([v, l]) => (
          <button key={v} type="button" role="tab" aria-selected={statut === v} onClick={() => setStatut(v)} className={cn("rounded-md px-3 py-1.5 text-sm", statut === v ? "bg-primary text-white" : "text-muted hover:bg-surface-muted")}>{l} {q.data?.compteurs[v] ? `(${q.data.compteurs[v]})` : ""}</button>
        ))}
        <Input aria-label="Rechercher une question" placeholder="Texte, thème, livre…" value={recherche} onChange={(e) => setRecherche(e.target.value)} className="ml-auto w-56" />
        {q.data?.droits.update && <Button onClick={() => setEdition("nouvelle")}><Plus /> Question</Button>}
      </div>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-24" /> : q.isError ? <ErrorState message={q.error.message} /> : q.data.results.length ? (
          <ul className="divide-y divide-border">{q.data.results.map((x) => (
            <li key={x.id} className="space-y-1 px-5 py-3 text-sm">
              <div className="flex flex-wrap items-center gap-2"><span className="flex-1 font-medium">{x.texte}</span><Badge>{x.niveau_label}</Badge>{x.theme && <Badge className="bg-surface-muted text-muted">{x.theme}</Badge>}<span className="text-xs text-primary">{x.reference}</span></div>
              <p className="text-xs">{x.choix.map((c, i) => <span key={i} className={i === x.bonne_reponse ? "font-semibold text-success" : "text-muted"}>{i ? " · " : ""}{c}</span>)}</p>
              {x.explication && <p className="text-xs text-subtle">{x.explication}</p>}
              <div className="flex flex-wrap gap-2">
                {q.data.droits.manage && x.statut !== "validee" && <Button size="sm" onClick={() => agir(x, "valider")}><Check /> Valider</Button>}
                {q.data.droits.manage && x.statut !== "retiree" && <Button size="sm" variant="ghost" onClick={() => agir(x, "retirer")}><X /> Retirer</Button>}
                {q.data.droits.update && <Button size="sm" variant="outline" onClick={() => setEdition(x)}>Modifier</Button>}
                {x.valide_par && <span className="self-center text-xs text-subtle">Validée par {x.valide_par}{x.derniere_utilisation ? ` · dernier quiz ${formatDate(x.derniere_utilisation)}` : ""}</span>}
              </div>
            </li>
          ))}</ul>
        ) : <EmptyState title="Aucune question dans cette file" />}
      </Card>
      {edition && q.data && <EditionQuestion banque={q.data} question={edition === "nouvelle" ? undefined : edition} onClose={() => setEdition(null)} />}
    </div>
  );
}

function Challenges() {
  const qc = useQueryClient();
  const toast = useToast();
  const session = useSession().data ?? undefined;
  const liste = useQuery({ queryKey: ["quiz", "challenges"], queryFn: () => api<ChallengeConsole[]>("/console/quiz/challenges/") });
  const validees = useQuery({ queryKey: ["quiz", "questions", "validee", ""], queryFn: () => api<Banque>("/console/quiz/questions/?statut=validee&page_size=100") });
  const eglises = (session?.eglises ?? []).filter((e) => can(session, "formation.create", e.id));
  const vide = { titre: "", description: "", niveau: "decouverte", debut: "", fin: "", eglise: String(eglises[0]?.id ?? ""), publie: true, questions: [] as number[] };
  const [f, setF] = useState(vide);
  const [creation, setCreation] = useState(false);
  const creer = async () => {
    try {
      await api("/console/quiz/challenges/", { method: "POST", body: { ...f, debut: depuisSaisieLocale(f.debut), fin: depuisSaisieLocale(f.fin), eglise: f.eglise ? Number(f.eglise) : null } });
      qc.invalidateQueries({ queryKey: ["quiz", "challenges"] });
      toast.success("Challenge créé.");
      setCreation(false);
      setF(vide);
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <div className="space-y-3">
      <div className="flex justify-end">{can(session, "formation.create") && <Button onClick={() => setCreation(true)}><Plus /> Challenge</Button>}</div>
      <Card>
        {liste.isPending ? <Skeleton className="m-5 h-16" /> : liste.data?.length ? (
          <ul className="divide-y divide-border text-sm">{liste.data.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center gap-3 px-5 py-3"><span className="min-w-0 flex-1"><span className="block font-medium">{c.titre}</span>
              <span className="block text-xs text-subtle">{formatDateTime(c.debut)} → {formatDateTime(c.fin)} · {c.questions.length} questions · {c.eglise?.name ?? "National"}</span></span>
              <Badge>{c.participants} participant(s)</Badge><Badge className={cn(!c.publie && "bg-surface-muted text-muted")}>{c.publie ? "Publié" : "Brouillon"}</Badge>
              {c.droits.update && <Button size="sm" variant="ghost" onClick={async () => { await api(`/console/quiz/challenges/${c.id}/`, { method: "PATCH", body: { publie: !c.publie } }); qc.invalidateQueries({ queryKey: ["quiz", "challenges"] }); }}>{c.publie ? "Dépublier" : "Publier"}</Button>}
            </li>
          ))}</ul>
        ) : <EmptyState title="Aucun challenge" />}
      </Card>
      {creation && (
        <Dialog open onOpenChange={(o) => !o && setCreation(false)} className="max-w-3xl" title="Nouveau challenge"
          footer={<><Button variant="outline" onClick={() => setCreation(false)}>Annuler</Button><Button onClick={creer} disabled={!f.titre.trim() || !f.debut || !f.fin || f.questions.length < 3}>Créer</Button></>}>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Titre" className="sm:col-span-2">{(p) => <Input {...p} value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} />}</Field>
            <Field label="Début">{(p) => <Input {...p} type="datetime-local" value={f.debut} onChange={(e) => setF({ ...f, debut: e.target.value })} />}</Field>
            <Field label="Fin">{(p) => <Input {...p} type="datetime-local" value={f.fin} onChange={(e) => setF({ ...f, fin: e.target.value })} />}</Field>
            <Field label="Assemblée">{(p) => <Select {...p} className="h-10 w-full" value={f.eglise} onChange={(e) => setF({ ...f, eglise: e.target.value })}>{can(session, "formation.create") && session?.permissions["formation.create"] === "all" && <option value="">National</option>}{eglises.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</Select>}</Field>
            <span className="flex items-center gap-2 text-sm"><Switch checked={f.publie} onChange={(v) => setF({ ...f, publie: v })} label="Publié" /> Publié</span>
            <fieldset className="max-h-64 space-y-1 overflow-y-auto rounded-lg border border-border p-2 text-sm sm:col-span-2"><legend className="px-1 text-xs text-subtle">Questions validées ({f.questions.length} choisie(s), 3 à 20)</legend>
              {validees.data?.results.map((x) => <label key={x.id} className="flex items-start gap-2"><input type="checkbox" checked={f.questions.includes(x.id)} onChange={() => setF({ ...f, questions: f.questions.includes(x.id) ? f.questions.filter((y) => y !== x.id) : [...f.questions, x.id] })} /><span>{x.texte} <span className="text-xs text-subtle">({x.reference})</span></span></label>)}
            </fieldset>
          </div>
        </Dialog>
      )}
    </div>
  );
}

function Statistiques() {
  const q = useQuery({ queryKey: ["quiz", "stats"], queryFn: () => api<Stats>("/console/quiz/statistiques/") });
  if (q.isPending) return <Skeleton className="h-32" />;
  if (q.isError) return <ErrorState message={q.error.message} />;
  const s = q.data;
  const max = Math.max(1, ...s.par_jour.map((j) => j.participations));
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-4">
        {[["Participations (30 j)", s.participations], ["Joueurs", s.joueurs], ["Bonnes réponses", `${s.reussite} %`], ["Questions validées", s.banque.validee ?? 0]].map(([l, v]) => (
          <Card key={String(l)} className="p-4"><span className="block text-xs text-subtle">{l}</span><strong className="text-xl">{v}</strong></Card>
        ))}
      </div>
      {s.par_jour.length > 0 && (
        <Card className="p-4"><p className="mb-2 text-sm font-medium">Participations par jour</p>
          <div className="flex h-32 items-end gap-1" role="img" aria-label="Participations quotidiennes sur 30 jours">
            {s.par_jour.map((j) => <div key={j.jour} title={`${formatDate(j.jour)} : ${j.participations}`} className="flex-1 rounded-t bg-primary" style={{ height: `${(j.participations / max) * 100}%` }} />)}
          </div>
        </Card>
      )}
      {s.difficiles.length > 0 && <Card className="p-4 text-sm"><p className="mb-2 font-medium">Questions les plus difficiles</p><ul className="space-y-1">{s.difficiles.map((d) => <li key={d.id}>{d.texte} — <strong>{d.reussite} %</strong> de réussite</li>)}</ul></Card>}
    </div>
  );
}

export function QuizPage() {
  const [onglet, setOnglet] = useState<"banque" | "challenges" | "stats">("banque");
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><BookOpenCheck className="size-5 text-primary" /> Quiz bibliques</h1>
        <p className="text-sm text-muted">Banque de questions avec références bibliques : chaque question est relue et validée avant d'entrer dans le quiz du jour ou un challenge.</p>
      </div>
      <div role="tablist" className="flex gap-1">
        {([["banque", "Banque de questions"], ["challenges", "Challenges"], ["stats", "Statistiques"]] as const).map(([v, l]) => (
          <button key={v} type="button" role="tab" aria-selected={onglet === v} onClick={() => setOnglet(v)} className={cn("rounded-md px-3 py-1.5 text-sm", onglet === v ? "bg-primary text-white" : "text-muted hover:bg-surface-muted")}>{l}</button>
        ))}
      </div>
      {onglet === "banque" && <BanqueQuestions />}
      {onglet === "challenges" && <Challenges />}
      {onglet === "stats" && <Statistiques />}
    </div>
  );
}

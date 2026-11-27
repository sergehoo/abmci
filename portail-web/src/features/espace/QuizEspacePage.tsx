import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, BookOpen, Flame, Trophy } from "lucide-react";
import { useRef, useState } from "react";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle, Select } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import { cn, formatDateTime } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

type QuestionQuiz = { id: number; texte: string; choix: string[]; niveau: string; theme: string };
type Ligne = { id: number; texte: string; choix: string[]; choisie: number | null; bonne_reponse: number; correcte: boolean; explication: string; reference: string; verset: string | null };
type Resultat = { bonnes: number; total: number; correction: Ligne[]; badges?: { code: string; nom: string; description: string }[]; serie?: number };
type Jour = { disponible: boolean; detail?: string; date?: string; serie?: number; questions?: QuestionQuiz[]; participation?: Resultat };
type ChallengeQuiz = { id: number; titre: string; description: string; niveau: string; debut: string; fin: string; en_cours: boolean; termine: boolean; participants: number; ma_participation: { bonnes: number; total: number } | null;
  classement?: { rang: number; nom: string; bonnes: number; total: number; moi: boolean }[]; questions?: QuestionQuiz[] };
type Moi = { quiz: number; bonnes: number; reussite: number; serie: number; badges: { code: string; nom: string; description: string; obtenu_le: string | null }[] };

function Correction({ r }: { r: Resultat }) {
  return (
    <div className="space-y-3">
      <p role="status" className="rounded-(--radius-card) bg-accent p-3 font-semibold text-primary">{r.bonnes} / {r.total} bonne(s) réponse(s){r.serie ? ` · série de ${r.serie} jour(s)` : ""}</p>
      {r.badges?.map((b) => <p key={b.code} className="flex items-center gap-2 rounded-lg bg-success/10 p-2 text-sm text-success"><Award className="size-4" /> Nouveau badge : {b.nom} — {b.description}</p>)}
      <ol className="space-y-2">{r.correction.map((l) => (
        <li key={l.id} className={cn("rounded-(--radius-card) border bg-surface p-3 text-sm", l.correcte ? "border-success" : "border-danger")}>
          <p className="font-medium">{l.texte}</p>
          <p>{l.correcte ? "✔ " : "✘ "}Réponse : <strong>{l.choix[l.bonne_reponse]}</strong>{!l.correcte && l.choisie !== null ? ` (vous : ${l.choix[l.choisie]})` : ""}</p>
          {l.explication && <p className="text-muted">{l.explication}</p>}
          <p className="text-xs text-primary">{l.reference}{l.verset ? ` — « ${l.verset} »` : ""}</p>
        </li>
      ))}</ol>
    </div>
  );
}

function Questionnaire({ questions, onEnvoi, enCours }: { questions: QuestionQuiz[]; onEnvoi: (r: Record<number, number>, duree: number) => void; enCours: boolean }) {
  const [reponses, setReponses] = useState<Record<number, number>>({});
  const debut = useRef(Date.now());
  return (
    <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); onEnvoi(reponses, Math.round((Date.now() - debut.current) / 1000)); }}>
      {questions.map((q, n) => (
        <fieldset key={q.id} className="space-y-1.5 rounded-(--radius-card) border border-border bg-surface p-4">
          <legend className="px-1 font-medium">{n + 1}. {q.texte}</legend>
          {q.choix.map((c, i) => <label key={i} className="flex items-center gap-2 text-sm"><input type="radio" name={`q${q.id}`} checked={reponses[q.id] === i} onChange={() => setReponses({ ...reponses, [q.id]: i })} /> {c}</label>)}
        </fieldset>
      ))}
      <Button type="submit" disabled={enCours || Object.keys(reponses).length < questions.length}>Valider</Button>
    </form>
  );
}

function useEnvoi<T>(chemin: string, cles: string[][]) {
  const qc = useQueryClient();
  const notifier = useToast();
  return useMutation({
    mutationFn: async ({ reponses, duree }: { reponses: Record<number, number>; duree: number }) => { await ensureCsrf(); return api<T>(chemin, { method: "POST", body: { reponses, duree_secondes: duree } }); },
    onSuccess: () => cles.forEach((k) => qc.invalidateQueries({ queryKey: k })),
    onError: (e) => notifier((e as Error).message),
  });
}

function QuizDuJour() {
  const q = useQuery({ queryKey: ["quiz", "jour"], queryFn: ({ signal }) => api<Jour>("/quiz/jour/", { signal }) });
  const envoi = useEnvoi<Resultat>("/quiz/jour/", [["quiz", "jour"], ["quiz", "moi"]]);
  return (
    <Etat requete={q}>{(j) => !j.disponible ? <EmptyState title={j.detail ?? "Quiz du jour indisponible"} />
      : envoi.data ? <Correction r={envoi.data} /> : j.participation ? <><p className="text-sm text-muted">Déjà joué aujourd'hui — revenez demain !</p><Correction r={{ ...j.participation, serie: j.serie }} /></>
        : <Questionnaire questions={j.questions ?? []} enCours={envoi.isPending} onEnvoi={(reponses, duree) => envoi.mutate({ reponses, duree })} />}</Etat>
  );
}

function Entrainement() {
  const [niveau, setNiveau] = useState("decouverte");
  const [tour, setTour] = useState(0);
  const q = useQuery({ queryKey: ["quiz", "entrainement", niveau, tour], queryFn: ({ signal }) => api<{ questions: QuestionQuiz[]; niveaux: { code: string; label: string }[] }>(`/quiz/entrainement/?niveau=${niveau}`, { signal }) });
  const envoi = useEnvoi<Resultat>("/quiz/entrainement/", []);
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Select aria-label="Niveau" value={niveau} onChange={(e) => { setNiveau(e.target.value); envoi.reset(); }}>{(q.data?.niveaux ?? [{ code: "decouverte", label: "Découverte" }]).map((n) => <option key={n.code} value={n.code}>{n.label}</option>)}</Select>
        <Button variant="outline" onClick={() => { envoi.reset(); setTour(tour + 1); }}>Nouvelles questions</Button>
      </div>
      <Etat requete={q}>{(d) => envoi.data ? <Correction r={envoi.data} /> : d.questions.length ? <Questionnaire questions={d.questions} enCours={envoi.isPending} onEnvoi={(reponses, duree) => envoi.mutate({ reponses, duree })} /> : <EmptyState title="Aucune question validée à ce niveau" />}</Etat>
    </div>
  );
}

function Challenges() {
  const liste = useQuery({ queryKey: ["quiz", "challenges"], queryFn: ({ signal }) => api<ChallengeQuiz[]>("/quiz/challenges/", { signal }) });
  const [ouvert, setOuvert] = useState<number | null>(null);
  const detail = useQuery({ queryKey: ["quiz", "challenge", ouvert], queryFn: ({ signal }) => api<ChallengeQuiz>(`/quiz/challenges/${ouvert}/`, { signal }), enabled: ouvert !== null });
  const envoi = useEnvoi<Resultat>(`/quiz/challenges/${ouvert}/`, [["quiz", "challenge", String(ouvert)], ["quiz", "challenges"], ["quiz", "moi"]]);
  return (
    <Etat requete={liste}>{(l) => l.length ? (
      <ul className="space-y-3">{l.map((c) => (
        <li key={c.id}><Card>
          <CardHeader><CardTitle>{c.titre}</CardTitle><Badge className={cn(c.en_cours ? "bg-success/15 text-success" : "bg-surface-muted text-muted")}>{c.en_cours ? "En cours" : c.termine ? "Terminé" : "À venir"}</Badge></CardHeader>
          <div className="space-y-3 px-5 pb-5 text-sm">
            <p className="text-muted">{formatDateTime(c.debut)} → {formatDateTime(c.fin)} · {c.participants} participant(s){c.ma_participation ? ` · votre score ${c.ma_participation.bonnes}/${c.ma_participation.total}` : ""}</p>
            {c.description && <p>{c.description}</p>}
            <Button size="sm" variant="outline" onClick={() => { envoi.reset(); setOuvert(ouvert === c.id ? null : c.id); }}>{ouvert === c.id ? "Fermer" : c.en_cours && !c.ma_participation ? "Participer" : "Classement"}</Button>
            {ouvert === c.id && detail.data && (
              envoi.data ? <Correction r={envoi.data} /> : detail.data.questions ? <Questionnaire questions={detail.data.questions} enCours={envoi.isPending} onEnvoi={(reponses, duree) => envoi.mutate({ reponses, duree })} />
                : <ol className="space-y-1">{detail.data.classement?.map((x) => <li key={x.rang} className={cn("flex gap-2", x.moi && "font-semibold text-primary")}><span className="w-6">{x.rang}.</span><span className="flex-1">{x.nom}</span><span>{x.bonnes}/{x.total}</span></li>)}</ol>
            )}
          </div>
        </Card></li>
      ))}</ul>
    ) : <EmptyState title="Aucun challenge en ce moment" />}</Etat>
  );
}

export default function QuizEspacePage() {
  useTitre("Quiz bibliques");
  const ouvert = useEspaceOuvert("quiz");
  const [onglet, setOnglet] = useState<"jour" | "entrainement" | "challenges">("jour");
  const moi = useQuery({ queryKey: ["quiz", "moi"], queryFn: ({ signal }) => api<Moi>("/quiz/moi/", { signal }), enabled: ouvert });
  if (!ouvert) return <EspaceFerme titre="Les quiz bibliques ne sont pas encore ouverts">Quiz du jour, challenges et badges arriveront ici.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-3xl space-y-5">
      {moi.data && (
        <div className="grid grid-cols-3 gap-3 text-center">
          <Card className="p-3"><Flame className="mx-auto size-5 text-primary" /><strong className="block text-xl">{moi.data.serie}</strong><span className="text-xs text-muted">jour(s) d'affilée</span></Card>
          <Card className="p-3"><BookOpen className="mx-auto size-5 text-primary" /><strong className="block text-xl">{moi.data.quiz}</strong><span className="text-xs text-muted">quiz joués</span></Card>
          <Card className="p-3"><Trophy className="mx-auto size-5 text-primary" /><strong className="block text-xl">{moi.data.reussite} %</strong><span className="text-xs text-muted">de bonnes réponses</span></Card>
        </div>
      )}
      <div role="tablist" aria-label="Quiz" className="flex flex-wrap gap-1">
        {([["jour", "Quiz du jour"], ["entrainement", "Entraînement"], ["challenges", "Challenges"]] as const).map(([v, l]) => (
          <button key={v} type="button" role="tab" aria-selected={onglet === v} onClick={() => setOnglet(v)} className={cn("rounded-lg px-3 py-1.5 text-sm", onglet === v ? "bg-accent font-medium text-primary" : "text-muted hover:bg-surface-muted")}>{l}</button>
        ))}
      </div>
      {onglet === "jour" && <QuizDuJour />}
      {onglet === "entrainement" && <Entrainement />}
      {onglet === "challenges" && <Challenges />}
      {moi.data && (
        <section aria-label="Badges" className="space-y-2">
          <h2 className="text-lg font-bold">Badges</h2>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">{moi.data.badges.map((b) => (
            <div key={b.code} title={b.description} className={cn("rounded-(--radius-card) border border-border p-3 text-center text-sm", b.obtenu_le ? "bg-accent text-primary" : "opacity-50")}>
              <Award className="mx-auto size-5" /><span className="block font-medium">{b.nom}</span><span className="text-xs text-muted">{b.description}</span>
            </div>
          ))}</div>
        </section>
      )}
    </div>
  );
}

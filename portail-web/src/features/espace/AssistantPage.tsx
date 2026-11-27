import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, CalendarCheck, LifeBuoy, Mic, Plus, Send, Sparkles, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { Link } from "react-router";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { useMembre, useTitre } from "@/lib/queries";
import { cn, formatDateTime } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

type Citation = { type: "verset"; reference: string; texte: string } | { type: "enseignement"; titre: string; orateur: string; slug: string };
type MessageIA = { id: number; role: "user" | "assistant"; texte: string; citations: Citation[]; orientation: boolean; urgence: boolean; le: string };
type Liste = { configure: boolean; quota_restant: number | null; mention: string; conversations: { id: number; titre: string; le: string }[] };

type Reconnaissance = { lang: string; interimResults: boolean; onresult: (e: { results: { 0: { transcript: string } }[] }) => void; onend: () => void; start: () => void; stop: () => void };
function reconnaissanceVocale(): (new () => Reconnaissance) | null {
  const w = window as unknown as { SpeechRecognition?: new () => Reconnaissance; webkitSpeechRecognition?: new () => Reconnaissance };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

function Bulle({ m, rendezVous }: { m: MessageIA; rendezVous: boolean }) {
  if (m.role === "user") return <p className="ml-10 rounded-2xl rounded-br-sm bg-primary px-4 py-2 text-sm text-white">{m.texte}</p>;
  return (
    <div className="mr-6 space-y-2 rounded-2xl rounded-bl-sm bg-surface-muted px-4 py-3 text-sm">
      {m.urgence && <p role="alert" className="flex items-start gap-2 rounded-lg bg-danger/10 p-2 font-medium text-danger"><LifeBuoy className="mt-0.5 size-4 shrink-0" /> Vous n'êtes pas seul(e) : contactez sans attendre une personne de confiance ou les services d'urgence.</p>}
      <p className="whitespace-pre-line leading-relaxed">{m.texte}</p>
      {m.citations.length > 0 && (
        <ul className="space-y-1 border-t border-border pt-2 text-xs">
          {m.citations.map((c, i) => c.type === "verset"
            ? <li key={i} className="flex gap-1.5"><BookOpen className="mt-0.5 size-3.5 shrink-0 text-primary" /><span><strong>{c.reference}</strong> — {c.texte}</span></li>
            : <li key={i}><Link to={`/mediatheque/${c.slug}`} className="text-primary hover:underline">Enseignement : {c.titre}{c.orateur ? ` (${c.orateur})` : ""}</Link></li>)}
        </ul>
      )}
      {m.orientation && (rendezVous
        ? <Button size="sm" variant="outline" asChild><Link to="/espace/rendez-vous"><CalendarCheck /> Prendre rendez-vous avec un pasteur</Link></Button>
        : <p className="text-xs text-muted">Un pasteur de votre assemblée peut vous écouter : n'hésitez pas à le contacter.</p>)}
      <p className="text-[11px] text-subtle">Généré par IA · {formatDateTime(m.le)}</p>
    </div>
  );
}

export default function AssistantPage() {
  useTitre("Assistant spirituel");
  const ouvert = useEspaceOuvert("assistant");
  const membre = useMembre().data;
  const qc = useQueryClient();
  const notifier = useToast();
  const [courante, setCourante] = useState<number | null>(null);
  const [question, setQuestion] = useState("");
  const [ecoute, setEcoute] = useState(false);
  const micro = useRef<Reconnaissance | null>(null);
  const liste = useQuery({ queryKey: ["assistant"], queryFn: ({ signal }) => api<Liste>("/ia/assistant/", { signal }), enabled: ouvert });
  const conv = useQuery({ queryKey: ["assistant", courante], queryFn: ({ signal }) => api<{ messages: MessageIA[] }>(`/ia/assistant/conversations/${courante}/`, { signal }), enabled: courante !== null });
  const poser = useMutation({
    mutationFn: async (q: string) => { await ensureCsrf(); return api<{ conversation: number }>("/ia/assistant/question/", { method: "POST", body: { question: q, conversation: courante } }); },
    onSuccess: (r) => { setQuestion(""); setCourante(r.conversation); qc.invalidateQueries({ queryKey: ["assistant"] }); },
    onError: (e) => notifier((e as Error).message),
  });
  const supprimer = useMutation({
    mutationFn: async (id: number) => { await ensureCsrf(); return api(`/ia/assistant/conversations/${id}/`, { method: "DELETE" }); },
    onSuccess: () => { setCourante(null); qc.invalidateQueries({ queryKey: ["assistant"] }); },
  });
  const Reco = typeof window !== "undefined" ? reconnaissanceVocale() : null;
  const dicter = () => {
    if (!Reco) return;
    if (ecoute) { micro.current?.stop(); return; }
    const r = new Reco();
    r.lang = "fr-FR";
    r.interimResults = false;
    r.onresult = (e) => setQuestion((q) => `${q} ${e.results[0][0].transcript}`.trim());
    r.onend = () => setEcoute(false);
    micro.current = r;
    setEcoute(true);
    r.start();
  };
  if (!ouvert) return <EspaceFerme titre="L'assistant spirituel n'est pas encore ouvert">Il vous aidera à explorer la Bible et les enseignements de l'Église.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-4xl">
      <Etat requete={liste}>{(l) => !l.configure ? <EmptyState title="L'assistant n'est pas disponible pour le moment" /> : (
        <div className="grid gap-4 md:grid-cols-[14rem_1fr]">
          <aside className="space-y-2">
            <Button variant="outline" className="w-full" onClick={() => setCourante(null)}><Plus /> Nouvelle conversation</Button>
            <ul className="space-y-1 text-sm">{l.conversations.map((c) => (
              <li key={c.id} className="flex items-center gap-1">
                <button type="button" onClick={() => setCourante(c.id)} className={cn("min-w-0 flex-1 truncate rounded-lg px-2 py-1.5 text-left hover:bg-surface-muted", courante === c.id && "bg-accent text-primary")}>{c.titre || "Conversation"}</button>
                <button type="button" aria-label={`Supprimer « ${c.titre} »`} onClick={() => window.confirm("Supprimer définitivement cette conversation ?") && supprimer.mutate(c.id)} className="p-1 text-subtle hover:text-danger"><Trash2 className="size-3.5" /></button>
              </li>
            ))}</ul>
            <p className="text-xs text-subtle">Vos conversations sont privées : personne d'autre ne les lit. Elles sont effacées après 90 jours sans activité.</p>
          </aside>
          <Card className="flex min-h-[28rem] flex-col p-4">
            <div className="flex-1 space-y-3">
              {courante === null && !poser.isPending && (
                <div className="space-y-3 text-center text-sm text-muted">
                  <Sparkles className="mx-auto size-8 text-primary" />
                  <p>Posez une question sur la Bible, la prière ou la vie chrétienne{membre?.prenom ? `, ${membre.prenom}` : ""}.</p>
                  <div className="flex flex-wrap justify-center gap-2">{["Que dit la Bible sur le pardon ?", "Comment prier quand on est découragé ?", "Explique-moi Jean 3:16"].map((s) => <Button key={s} size="sm" variant="outline" onClick={() => poser.mutate(s)}>{s}</Button>)}</div>
                </div>
              )}
              {courante !== null && conv.data?.messages.map((m) => <Bulle key={m.id} m={m} rendezVous={Boolean(membre?.espaces?.rendez_vous)} />)}
              {poser.isPending && <p className="mr-6 animate-pulse rounded-2xl bg-surface-muted px-4 py-3 text-sm text-muted">L'assistant consulte les Écritures…</p>}
            </div>
            <form className="mt-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (question.trim()) poser.mutate(question.trim()); }}>
              <textarea aria-label="Votre question" rows={2} maxLength={2000} className="flex-1 rounded-lg border border-border bg-surface p-2 text-sm" value={question} onChange={(e) => setQuestion(e.target.value)} />
              {Reco && <Button type="button" variant={ecoute ? "primary" : "outline"} aria-label={ecoute ? "Arrêter la dictée" : "Dicter ma question"} onClick={dicter}><Mic /></Button>}
              <Button type="submit" aria-label="Envoyer" disabled={!question.trim() || poser.isPending}><Send /></Button>
            </form>
            <p className="mt-2 text-[11px] text-subtle">{l.mention}{l.quota_restant !== null ? ` · ${l.quota_restant} question(s) restante(s) aujourd'hui.` : ""}</p>
          </Card>
        </div>
      )}</Etat>
    </div>
  );
}

import { useMutation, useQuery } from "@tanstack/react-query";
import { Copy, Gauge, Send, Sparkles } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Badge, Card, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { cn, formatDate } from "@/lib/utils";

type Echange = { role: "user" | "assistant"; texte: string; outils?: string[] };
type Etat = { configure: boolean; modele: string; quota_restant: number | null };
const OUTILS: Record<string, string> = { tableau_de_bord: "tableau de bord", rapport_assemblees: "rapport par assemblée", evenements_a_venir: "événements", elements_a_traiter: "éléments à traiter" };
const SUGGESTIONS = ["Qu'est-ce qui attend un traitement dans mon périmètre ?", "Synthèse de l'activité du mois par assemblée", "Rédige une annonce pour les événements des 30 prochains jours"];

/** Rendu Markdown minimal et sûr (titres, listes, gras) : aucun HTML injecté. */
function Texte({ texte }: { texte: string }) {
  return (
    <div className="space-y-1.5 text-sm leading-relaxed">
      {texte.split("\n").map((ligne, i) => {
        const gras = (t: string) => t.split(/\*\*(.+?)\*\*/g).map((p, j) => (j % 2 ? <strong key={j}>{p}</strong> : p));
        if (/^#{1,3} /.test(ligne)) return <p key={i} className="pt-1 font-semibold">{gras(ligne.replace(/^#+ /, ""))}</p>;
        if (/^\s*[-*] /.test(ligne)) return <p key={i} className="pl-4">• {gras(ligne.replace(/^\s*[-*] /, ""))}</p>;
        if (/^\|/.test(ligne)) return <p key={i} className="font-mono text-xs">{ligne}</p>;
        return ligne.trim() ? <p key={i}>{gras(ligne)}</p> : null;
      })}
    </div>
  );
}

export function CopilotePage() {
  const toast = useToast();
  const etat = useQuery({ queryKey: ["ia", "copilote"], queryFn: () => api<Etat>("/console/ia/copilote/") });
  const [echanges, setEchanges] = useState<Echange[]>([]);
  const [question, setQuestion] = useState("");
  const envoyer = useMutation({
    mutationFn: (q: string) => api<{ texte: string; outils: string[]; quota_restant: number | null }>("/console/ia/copilote/", { method: "POST", body: { question: q, historique: echanges.map(({ role, texte }) => ({ role, texte })) } }),
    onSuccess: (r, q) => { setEchanges((e) => [...e, { role: "user", texte: q }, { role: "assistant", texte: r.texte, outils: r.outils }]); setQuestion(""); etat.refetch(); },
    onError: (e) => toast.error((e as Error).message),
  });
  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><Sparkles className="size-5 text-primary" /> Copilote</h1>
        <p className="text-sm text-muted">Questions sur les données que vous êtes autorisé(e) à consulter, synthèses et brouillons de communication. Le copilote ne voit aucune donnée nominative, ne modifie rien et n'envoie rien : relisez avant diffusion.</p>
      </div>
      {etat.isPending ? <Skeleton className="h-16" /> : etat.isError ? <ErrorState message={etat.error.message} /> : !etat.data.configure ? (
        <EmptyState title="L'intelligence artificielle n'est pas configurée">Renseignez la clé de l'API Anthropic dans l'environnement du serveur pour activer le copilote.</EmptyState>
      ) : (
        <>
          <Card className="space-y-4 p-5">
            {echanges.length === 0 && <div className="flex flex-wrap gap-2">{SUGGESTIONS.map((s) => <Button key={s} size="sm" variant="outline" onClick={() => envoyer.mutate(s)}>{s}</Button>)}</div>}
            {echanges.map((e, i) => (
              <div key={i} className={cn("rounded-lg p-3", e.role === "user" ? "ml-12 bg-primary/10" : "mr-12 bg-surface-muted")}>
                {e.role === "assistant" ? <Texte texte={e.texte} /> : <p className="text-sm">{e.texte}</p>}
                {e.role === "assistant" && (
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-subtle">
                    {e.outils?.map((o) => <Badge key={o}>{OUTILS[o] ?? o}</Badge>)}
                    <span>Généré par IA — à vérifier</span>
                    <button type="button" className="ml-auto flex items-center gap-1 hover:text-foreground" onClick={() => { navigator.clipboard?.writeText(e.texte); toast.success("Copié."); }}><Copy className="size-3" /> Copier</button>
                  </div>
                )}
              </div>
            ))}
            {envoyer.isPending && <Skeleton className="mr-12 h-16" />}
          </Card>
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (question.trim()) envoyer.mutate(question.trim()); }}>
            <textarea aria-label="Votre question" rows={2} className="flex-1 rounded-lg border border-border bg-surface p-2 text-sm" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Ex. : combien de nouveaux fidèles ce trimestre, par assemblée ?" />
            <Button type="submit" disabled={!question.trim() || envoyer.isPending}><Send /> Envoyer</Button>
          </form>
          <p className="text-xs text-subtle">Modèle {etat.data.modele}{etat.data.quota_restant !== null ? ` · ${etat.data.quota_restant} question(s) restante(s) aujourd'hui` : ""}</p>
        </>
      )}
    </div>
  );
}

type Consommation = {
  configure: boolean; modele: string; jours: number; appels: number; erreurs: number; refus: number; utilisateurs: number; cout_estime_usd: number;
  quotas: Record<string, number>; par_fonction: { fonction: string; modele: string; appels: number; entree: number; sortie: number; cache_lu: number; cout_estime_usd: number }[];
  par_jour: { jour: string; appels: number }[];
};
const FONCTIONS: Record<string, string> = { assistant: "Assistant spirituel", copilote: "Copilote", predication: "Prédications", traduction: "Traduction" };

export function ConsommationPage() {
  const [jours, setJours] = useState("30");
  const q = useQuery({ queryKey: ["ia", "consommation", jours], queryFn: () => api<Consommation>(`/console/ia/consommation/?jours=${jours}`) });
  const max = Math.max(1, ...(q.data?.par_jour.map((j) => j.appels) ?? [1]));
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><Gauge className="size-5 text-primary" /> Consommation de l'IA</h1>
          <p className="text-sm text-muted">Appels et jetons par fonction (aucun contenu n'est conservé dans ce journal). Coût estimé d'après les tarifs publics du modèle.</p>
        </div>
        <Select aria-label="Période" value={jours} onChange={(e) => setJours(e.target.value)}><option value="7">7 jours</option><option value="30">30 jours</option><option value="90">90 jours</option></Select>
      </div>
      {q.isPending ? <Skeleton className="h-32" /> : q.isError ? <ErrorState message={q.error.message} /> : (
        <>
          {!q.data.configure && <p className="rounded-lg bg-warning/10 p-3 text-sm">Clé de l'API Anthropic absente : les fonctions IA sont indisponibles.</p>}
          <div className="grid gap-3 sm:grid-cols-4">
            {[["Appels", q.data.appels], ["Utilisateurs", q.data.utilisateurs], ["Erreurs / refus", `${q.data.erreurs} / ${q.data.refus}`], ["Coût estimé", `${q.data.cout_estime_usd.toFixed(2)} $`]].map(([l, v]) => (
              <Card key={String(l)} className="p-4"><span className="block text-xs text-subtle">{l}</span><strong className="text-xl">{v}</strong></Card>
            ))}
          </div>
          {q.data.par_jour.length > 0 && (
            <Card className="p-4"><p className="mb-2 text-sm font-medium">Appels par jour</p>
              <div className="flex h-28 items-end gap-1" role="img" aria-label="Appels quotidiens">{q.data.par_jour.map((j) => <div key={j.jour} title={`${formatDate(j.jour)} : ${j.appels}`} className="flex-1 rounded-t bg-primary" style={{ height: `${(j.appels / max) * 100}%` }} />)}</div>
            </Card>
          )}
          <Card>
            {q.data.par_fonction.length ? (
              <table className="w-full text-sm"><thead className="text-left text-xs text-subtle"><tr><th className="px-5 py-2">Fonction</th><th>Modèle</th><th>Appels</th><th>Jetons entrée</th><th>dont cache</th><th>Jetons sortie</th><th>Coût estimé</th><th>Quota / jour</th></tr></thead>
                <tbody className="divide-y divide-border">{q.data.par_fonction.map((l) => (
                  <tr key={`${l.fonction}-${l.modele}`}><td className="px-5 py-2">{FONCTIONS[l.fonction] ?? l.fonction}</td><td className="text-xs">{l.modele}</td><td>{l.appels}</td><td>{l.entree}</td><td>{l.cache_lu}</td><td>{l.sortie}</td><td>{l.cout_estime_usd.toFixed(2)} $</td><td>{q.data.quotas[l.fonction] ?? "—"}</td></tr>
                ))}</tbody></table>
            ) : <EmptyState title="Aucun appel sur la période" />}
          </Card>
        </>
      )}
    </div>
  );
}

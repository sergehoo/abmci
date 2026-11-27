import { useMutation, useQuery } from "@tanstack/react-query";
import { Copy, Gauge, Send, Sparkles } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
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
const FONCTIONS: Record<string, string> = { assistant: "Assistant spirituel", copilote: "Copilote", predication: "Prédications", traduction: "Traduction", transcription: "Transcription audio" };

type Fonction = { code: string; label: string; active: boolean; modele: string; modele_effectif: string; effort: string; quota: number | null; quota_defaut: number | null };
type Parametres = {
  fournisseur: string; fournisseur_label: string; configure: boolean; modele_defaut: string; efforts: string[];
  budget_mensuel_usd: string | null; budget_defaut_usd: number; budget: { plafond_usd: number; depense_mois_usd: number; atteint: boolean; taux: number };
  numeros_urgence: string; urgences_defaut: string; fonctions: Fonction[]; transcription: string; modifie_le: string | null;
};

/** Paramètres d'exploitation de l'IA : lecture ia.view, modification ia.manage nationale (refus serveur sinon). */
function ParametresIA() {
  const notifier = useToast();
  const q = useQuery({ queryKey: ["ia", "configuration"], queryFn: () => api<Parametres>("/console/ia/configuration/") });
  const [brouillon, setBrouillon] = useState<{ budget: string; urgences: string; fonctions: Record<string, Fonction> } | null>(null);
  const d = q.data;
  const courant = brouillon ?? (d ? { budget: d.budget_mensuel_usd ?? "", urgences: d.numeros_urgence, fonctions: Object.fromEntries(d.fonctions.map((f) => [f.code, f])) } : null);
  const enregistrer = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api<Parametres>("/console/ia/configuration/", {
        method: "PATCH",
        body: {
          budget_mensuel_usd: courant!.budget === "" ? null : courant!.budget,
          numeros_urgence: courant!.urgences,
          fonctions: Object.fromEntries(Object.values(courant!.fonctions).map((f) => [f.code, { active: f.active, modele: f.modele, effort: f.effort, quota: f.quota }])),
        },
      });
    },
    onSuccess: () => { setBrouillon(null); q.refetch(); notifier.success("Paramètres de l'IA enregistrés."); },
    onError: (e) => notifier.error((e as Error).message),
  });
  if (q.isPending) return <Skeleton className="h-40" />;
  if (q.isError || !d || !courant) return <ErrorState message={q.error?.message ?? "Paramètres indisponibles"} />;
  const maj = (code: string, champ: Partial<Fonction>) =>
    setBrouillon({ ...courant, fonctions: { ...courant.fonctions, [code]: { ...courant.fonctions[code], ...champ } } });
  return (
    <Card className="space-y-4 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">Paramètres de l'IA</h2>
          <p className="text-sm text-muted">Fournisseur : <strong>{d.fournisseur_label}</strong> · modèle par défaut <code className="text-xs">{d.modele_defaut || "—"}</code>{d.transcription !== "aucun" ? ` · transcription : ${d.transcription}` : " · transcription automatique non configurée"}</p>
        </div>
        <Badge className={d.configure ? "bg-success/15 text-success" : "bg-warning/15 text-warning"}>{d.configure ? "Identifiants présents" : "Non configurée"}</Badge>
      </div>
      <div>
        <div className="mb-1 flex justify-between text-sm"><span>Dépense estimée du mois</span><span>{d.budget.depense_mois_usd.toFixed(2)} $ / {d.budget.plafond_usd.toFixed(2)} $</span></div>
        <div className="h-2 overflow-hidden rounded-full bg-border" role="progressbar" aria-valuenow={d.budget.taux} aria-valuemin={0} aria-valuemax={100}>
          <div className={cn("h-full", d.budget.atteint ? "bg-danger" : d.budget.taux > 80 ? "bg-warning" : "bg-primary")} style={{ width: `${Math.min(100, d.budget.taux)}%` }} />
        </div>
        {d.budget.atteint && <p className="mt-1 text-xs text-danger">Plafond atteint : plus aucun appel n'est envoyé jusqu'au mois prochain.</p>}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-sm">Plafond mensuel (USD)
          <Input type="number" min={0} step="1" placeholder={`${d.budget_defaut_usd} (environnement)`} value={courant.budget} onChange={(e) => setBrouillon({ ...courant, budget: e.target.value })} />
        </label>
        <label className="text-sm">Numéros d'urgence rappelés par l'assistant
          <Input placeholder={d.urgences_defaut} value={courant.urgences} onChange={(e) => setBrouillon({ ...courant, urgences: e.target.value })} />
        </label>
      </div>
      <table className="w-full text-sm">
        <thead className="text-left text-xs text-subtle"><tr><th className="py-2">Fonction</th><th>Active</th><th>Modèle</th><th>Effort</th><th>Quota / jour</th></tr></thead>
        <tbody className="divide-y divide-border">{Object.values(courant.fonctions).map((f) => (
          <tr key={f.code}>
            <td className="py-2 pr-2">{f.label}</td>
            <td><input type="checkbox" aria-label={`Activer ${f.label}`} checked={f.active} onChange={(e) => maj(f.code, { active: e.target.checked })} /></td>
            <td className="pr-2"><Input aria-label={`Modèle ${f.label}`} placeholder={d.modele_defaut} value={f.modele} onChange={(e) => maj(f.code, { modele: e.target.value.trim() })} /></td>
            <td className="pr-2"><Select aria-label={`Effort ${f.label}`} value={f.effort} onChange={(e) => maj(f.code, { effort: e.target.value })}><option value="">par défaut</option>{d.efforts.map((x) => <option key={x} value={x}>{x}</option>)}</Select></td>
            <td><Input aria-label={`Quota ${f.label}`} type="number" min={0} placeholder={f.quota_defaut != null ? String(f.quota_defaut) : "illimité"} value={f.quota ?? ""} onChange={(e) => maj(f.code, { quota: e.target.value === "" ? null : Number(e.target.value) })} /></td>
          </tr>
        ))}</tbody>
      </table>
      <div className="flex justify-end gap-2">
        {brouillon && <Button variant="ghost" onClick={() => setBrouillon(null)}>Annuler</Button>}
        <Button onClick={() => enregistrer.mutate()} disabled={!brouillon || enregistrer.isPending}>Enregistrer</Button>
      </div>
    </Card>
  );
}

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
      <ParametresIA />
      {q.isPending ? <Skeleton className="h-32" /> : q.isError ? <ErrorState message={q.error.message} /> : (
        <>
          {!q.data.configure && <p className="rounded-lg bg-warning/10 p-3 text-sm">Identifiants du fournisseur d'IA absents : les fonctions IA sont indisponibles.</p>}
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

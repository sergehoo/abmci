import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Check, Clock } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle, Input, Label } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { JourLecture, Lecture, MonPlan, PlanDetail, PlanResume } from "@/lib/types";
import { cn } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

const BASE = "/portail/parcours";

async function ecrire<T>(chemin: string, method: "POST" | "DELETE", body?: unknown) {
  await ensureCsrf();
  return api<T>(chemin, { method, body });
}

/** Lien vers le lecteur Bible du portail, au premier chapitre de la lecture. */
function LienLecture({ version, l }: { version: string; l: Lecture }) {
  return (
    <Link to={`/bible/${encodeURIComponent(version)}/${encodeURIComponent(l.livre)}/${l.debut}`} className="font-medium text-primary hover:underline">
      {l.livre} {l.debut}{l.fin && l.fin !== l.debut ? `-${l.fin}` : ""}
    </Link>
  );
}

function Jour({ slug, version, j, aujourd }: { slug: string; version: string; j: JourLecture; aujourd?: boolean }) {
  const qc = useQueryClient();
  const basculer = useMutation({
    mutationFn: () => ecrire(`${BASE}/plans/${slug}/jours/${j.numero}/lu/`, j.lu ? "DELETE" : "POST"),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["parcours"] });
      qc.invalidateQueries({ queryKey: ["plan", slug] });
    },
  });
  return (
    <div className={cn("space-y-2 rounded-lg border p-3", aujourd ? "border-primary bg-accent/40" : "border-border")}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-semibold text-foreground">Jour {j.numero}</span>
        <span className="flex flex-wrap gap-2 text-sm">
          {j.lectures.map((l, i) => <LienLecture key={i} version={version} l={l} />)}
        </span>
        <Button size="sm" variant={j.lu ? "subtle" : "outline"} className="ml-auto" aria-pressed={j.lu} onClick={() => basculer.mutate()} disabled={basculer.isPending}>
          <Check /> {j.lu ? "Lu" : "Marquer comme lu"}
        </Button>
      </div>
      {j.meditation && <p className="whitespace-pre-line text-sm text-muted">{j.meditation}</p>}
    </div>
  );
}

function MesPlans({ plans }: { plans: MonPlan[] }) {
  if (!plans.length) return <EmptyState title="Aucun parcours en cours">Choisissez un plan de lecture ci-dessous.</EmptyState>;
  return (
    <div className="space-y-4 px-5 pb-5">
      {plans.map((p) => (
        <div key={p.plan.slug} className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-semibold text-foreground">{p.plan.titre}</h3>
            {p.termine ? <Badge className="bg-success/15 text-success">Terminé 🎉</Badge> : p.retard > 0 && <Badge className="bg-warning/15 text-warning">{p.retard} jour(s) de retard</Badge>}
            {p.heure_rappel && <span className="flex items-center gap-1 text-xs text-subtle"><Clock className="size-3.5" aria-hidden /> rappel à {p.heure_rappel}</span>}
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-surface-muted" role="progressbar" aria-label={`Progression de ${p.plan.titre}`} aria-valuemin={0} aria-valuemax={p.total} aria-valuenow={p.lus}>
            <div className="h-full bg-primary" style={{ width: `${p.total ? (p.lus / p.total) * 100 : 0}%` }} />
          </div>
          <p className="text-xs text-subtle">{p.lus} / {p.total} jours lus</p>
          {p.du_jour && <Jour slug={p.plan.slug} version={p.plan.version} j={p.du_jour} aujourd />}
          <Link to={`/espace/parcours?plan=${p.plan.slug}`} className="text-sm text-primary hover:underline">Voir tout le plan</Link>
        </div>
      ))}
    </div>
  );
}

function DetailPlan({ slug }: { slug: string }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const plan = useQuery({ queryKey: ["plan", slug], queryFn: () => api<PlanDetail>(`${BASE}/plans/${slug}/`) });
  const [rappel, setRappel] = useState("07:00");
  const inscrire = useMutation({
    mutationFn: () => ecrire(`${BASE}/plans/${slug}/inscription/`, "POST", { heure_rappel: rappel || null }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["parcours"] });
      qc.invalidateQueries({ queryKey: ["plan", slug] });
      notifier("Parcours commencé : bonne lecture !");
    },
  });
  const quitter = useMutation({
    mutationFn: () => ecrire(`${BASE}/plans/${slug}/inscription/`, "DELETE"),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["parcours"] });
      qc.invalidateQueries({ queryKey: ["plan", slug] });
    },
  });
  return (
    <Etat requete={plan} lignes={3}>
      {(p) => (
        <div className="space-y-3 px-5 pb-5">
          <p className="text-sm text-muted">{p.description}</p>
          {p.inscrit ? (
            <Button variant="ghost" size="sm" className="text-danger" onClick={() => quitter.mutate()}>Arrêter ce parcours (efface ma progression)</Button>
          ) : (
            <div className="flex flex-wrap items-end gap-2">
              <div className="space-y-1">
                <Label htmlFor="rappel">Rappel quotidien</Label>
                <Input id="rappel" type="time" value={rappel} onChange={(e) => setRappel(e.target.value)} className="w-32" />
              </div>
              <Button onClick={() => inscrire.mutate()} disabled={inscrire.isPending}><BookOpen /> Commencer ce parcours</Button>
            </div>
          )}
          <ol className="space-y-2">
            {p.programme.map((j) => <li key={j.numero}><Jour slug={p.slug} version={p.version} j={j} aujourd={p.suivi?.jour_calendrier === j.numero} /></li>)}
          </ol>
        </div>
      )}
    </Etat>
  );
}

export default function ParcoursPage() {
  useTitre("Parcours spirituel");
  const ouvert = useEspaceOuvert("parcours");
  const mes = useQuery({ queryKey: ["parcours"], queryFn: () => api<MonPlan[]>(`${BASE}/`), enabled: ouvert });
  const plans = useQuery({ queryKey: ["parcours", "plans"], queryFn: () => api<PlanResume[]>(`${BASE}/plans/`), enabled: ouvert });
  const [params] = useSearchParams();
  const [ouvertPlan, setOuvertPlan] = useState<string | null>(params.get("plan"));
  if (!ouvert) return <EspaceFerme titre="Le parcours spirituel n'est pas encore ouvert">Les plans de lecture seront disponibles ici dès leur ouverture.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Card>
        <CardHeader><CardTitle>Ma lecture du jour</CardTitle></CardHeader>
        <Etat requete={mes} lignes={2}>{(liste) => <MesPlans plans={liste} />}</Etat>
      </Card>
      <Card>
        <CardHeader><CardTitle>Plans de lecture</CardTitle></CardHeader>
        <Etat requete={plans} lignes={2}>
          {(liste) => liste.length ? (
            <ul className="divide-y divide-border">
              {liste.map((p) => (
                <li key={p.slug}>
                  <button type="button" aria-expanded={ouvertPlan === p.slug} onClick={() => setOuvertPlan(ouvertPlan === p.slug ? null : p.slug)}
                    className="flex w-full items-center gap-3 px-5 py-3 text-left hover:bg-surface-muted">
                    <span className="min-w-0 flex-1">
                      <span className="block font-medium text-foreground">{p.titre}</span>
                      <span className="block text-xs text-subtle">{p.jours} jours{p.eglise ? ` · ${p.eglise}` : ""}</span>
                    </span>
                    {p.inscrit && <Badge>En cours</Badge>}
                  </button>
                  {ouvertPlan === p.slug && <DetailPlan slug={p.slug} />}
                </li>
              ))}
            </ul>
          ) : <EmptyState title="Aucun plan publié pour le moment" />}
        </Etat>
      </Card>
      <p className="text-center text-xs text-subtle">Votre progression est privée : personne d'autre ne la voit.</p>
    </div>
  );
}

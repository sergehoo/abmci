import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Compass } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { cn, formatDate } from "@/lib/utils";

type MentorConsole = { id: number; nom: string; email: string; domaines: string[]; presentation: string; eglise: string; statut: string; statut_label: string; capacite: number; disponible: boolean; actifs: number; droits: { manage: boolean } };
type DemandeConsole = { id: number; demandeur: string; type: string; type_label: string; message: string; statut_label: string; eglise: { id: number; name: string }; le: string; mentor_souhaite: { id: number; nom: string } | null; droits: { manage: boolean } };
type Modele = { id: number; type: string; type_label: string; titre: string; etapes: { titre: string; description: string }[]; actif: boolean; eglise: { name: string } | null; cours_academy: { id: number; titre: string } | null };
type Suivi = { id: number; mentor: string; mentore: string; type_label: string; statut_label: string; debut: string; eglise: string; progression: number; rencontres: number };

function useAction() {
  const qc = useQueryClient();
  const toast = useToast();
  return async (fn: () => Promise<unknown>, succes: string) => {
    try { await fn(); toast.success(succes); qc.invalidateQueries({ queryKey: ["mentorat"] }); return true; } catch (e) { toast.error((e as Error).message); return false; }
  };
}

function Affectation({ d, onClose }: { d: DemandeConsole; onClose: () => void }) {
  const agir = useAction();
  const mentors = useQuery({ queryKey: ["mentorat", "mentors", "valide"], queryFn: () => api<MentorConsole[]>("/console/mentorat/mentors/?statut=valide") });
  const modeles = useQuery({ queryKey: ["mentorat", "modeles"], queryFn: () => api<{ modeles: Modele[] }>("/console/mentorat/modeles/") });
  const [mentor, setMentor] = useState(String(d.mentor_souhaite?.id ?? ""));
  const [modele, setModele] = useState("");
  const [reponse, setReponse] = useState("");
  const candidats = (mentors.data ?? []).filter((m) => m.eglise === d.eglise.name && m.disponible);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-xl" title={`${d.type_label} — ${d.demandeur}`} description={`Demande du ${formatDate(d.le)} · ${d.eglise.name}`}
      footer={<>
        <Button variant="outline" className="text-danger" onClick={async () => { if (await agir(() => api(`/console/mentorat/demandes/${d.id}/`, { method: "POST", body: { action: "refuser", reponse } }), "Réponse envoyée.")) onClose(); }}>Ne pas donner suite</Button>
        <Button disabled={!mentor} onClick={async () => { if (await agir(() => api(`/console/mentorat/demandes/${d.id}/`, { method: "POST", body: { action: "affecter", mentor: Number(mentor), modele: modele ? Number(modele) : null, reponse } }), "Mentor attribué : les deux personnes sont prévenues.")) onClose(); }}>Attribuer</Button>
      </>}>
      <div className="space-y-3 text-sm">
        {d.message && <p className="rounded-lg bg-surface-muted p-3 whitespace-pre-line">{d.message}</p>}
        <Field label="Mentor">{(p) => <Select {...p} className="h-10 w-full" value={mentor} onChange={(e) => setMentor(e.target.value)}><option value="">Choisir…</option>{candidats.map((m) => <option key={m.id} value={m.id} disabled={m.actifs >= m.capacite}>{m.nom} — {m.actifs}/{m.capacite}{m.domaines.includes(d.type) ? " ★" : ""}</option>)}</Select>}</Field>
        <Field label="Parcours (étapes reprises comme objectifs)">{(p) => <Select {...p} className="h-10 w-full" value={modele} onChange={(e) => setModele(e.target.value)}><option value="">Aucun (objectifs libres)</option>{modeles.data?.modeles.filter((m) => m.actif).map((m) => <option key={m.id} value={m.id}>{m.titre} ({m.etapes.length} étapes)</option>)}</Select>}</Field>
        <Field label="Message au demandeur (facultatif)">{(p) => <Input {...p} maxLength={500} value={reponse} onChange={(e) => setReponse(e.target.value)} />}</Field>
      </div>
    </Dialog>
  );
}

function Demandes() {
  const q = useQuery({ queryKey: ["mentorat", "demandes"], queryFn: () => api<DemandeConsole[]>("/console/mentorat/demandes/") });
  const [ouverte, setOuverte] = useState<DemandeConsole | null>(null);
  return (
    <Card>
      {q.isPending ? <Skeleton className="m-5 h-16" /> : q.isError ? <ErrorState message={q.error.message} /> : q.data.length ? (
        <ul className="divide-y divide-border text-sm">{q.data.map((d) => (
          <li key={d.id}><button type="button" disabled={!d.droits.manage} onClick={() => setOuverte(d)} className="flex w-full flex-wrap items-center gap-3 px-5 py-3 text-left hover:bg-surface-muted">
            <span className="flex-1"><span className="block font-medium">{d.demandeur}</span><span className="block text-xs text-subtle">{d.type_label} · {d.eglise.name} · {formatDate(d.le)}{d.mentor_souhaite ? ` · souhaite ${d.mentor_souhaite.nom}` : ""}</span></span>
            <Badge>{d.statut_label}</Badge></button></li>
        ))}</ul>
      ) : <EmptyState title="Aucune demande en attente" />}
      {ouverte && <Affectation d={ouverte} onClose={() => setOuverte(null)} />}
    </Card>
  );
}

function Mentors() {
  const agir = useAction();
  const q = useQuery({ queryKey: ["mentorat", "mentors"], queryFn: () => api<MentorConsole[]>("/console/mentorat/mentors/") });
  return (
    <Card>
      {q.isPending ? <Skeleton className="m-5 h-16" /> : q.isError ? <ErrorState message={q.error.message} /> : q.data.length ? (
        <ul className="divide-y divide-border text-sm">{q.data.map((m) => (
          <li key={m.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
            <span className="flex-1"><span className="block font-medium">{m.nom}</span><span className="block text-xs text-subtle">{m.eglise} · {m.domaines.join(", ")} · {m.actifs}/{m.capacite} accompagné(s){m.presentation ? ` · « ${m.presentation.slice(0, 80)} »` : ""}</span></span>
            <Badge className={cn(m.statut === "valide" && "bg-success/15 text-success")}>{m.statut_label}</Badge>
            {m.droits.manage && m.statut !== "valide" && <Button size="sm" onClick={() => agir(() => api(`/console/mentorat/mentors/${m.id}/`, { method: "POST", body: { action: "valider" } }), "Mentor validé.")}>Valider</Button>}
            {m.droits.manage && m.statut === "valide" && <Button size="sm" variant="ghost" onClick={() => agir(() => api(`/console/mentorat/mentors/${m.id}/`, { method: "POST", body: { action: "suspendre" } }), "Mentor suspendu.")}>Suspendre</Button>}
          </li>
        ))}</ul>
      ) : <EmptyState title="Aucun mentor" >Les fidèles proposent leur candidature depuis l'application ou le portail.</EmptyState>}
    </Card>
  );
}

function Suivis() {
  const q = useQuery({ queryKey: ["mentorat", "accompagnements"], queryFn: () => api<Suivi[]>("/console/mentorat/accompagnements/") });
  return (
    <Card>
      {q.isPending ? <Skeleton className="m-5 h-16" /> : q.isError ? <ErrorState message={q.error.message} /> : q.data.length ? (
        <table className="w-full text-sm"><thead className="text-left text-xs text-subtle"><tr><th className="px-5 py-2">Mentoré</th><th>Mentor</th><th>Parcours</th><th>Progression</th><th>Rencontres</th><th>Depuis</th></tr></thead>
          <tbody className="divide-y divide-border">{q.data.map((a) => <tr key={a.id}><td className="px-5 py-2">{a.mentore}</td><td>{a.mentor}</td><td>{a.type_label}</td><td>{a.progression} %</td><td>{a.rencontres}</td><td>{formatDate(a.debut)}</td></tr>)}</tbody></table>
      ) : <EmptyState title="Aucun accompagnement en cours" />}
    </Card>
  );
}

function Modeles() {
  const agir = useAction();
  const q = useQuery({ queryKey: ["mentorat", "modeles"], queryFn: () => api<{ modeles: Modele[]; types: { code: string; label: string }[]; cours: { id: number; titre: string }[] }>("/console/mentorat/modeles/") });
  const [edition, setEdition] = useState<Modele | null>(null);
  const [etapes, setEtapes] = useState("");
  const [cours, setCours] = useState("");
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">Les modèles proposés sont importés désactivés : relisez et adaptez leurs étapes, puis activez-les.</p>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-16" /> : q.isError ? <ErrorState message={q.error.message} /> : q.data.modeles.length ? (
          <ul className="divide-y divide-border text-sm">{q.data.modeles.map((m) => (
            <li key={m.id} className="space-y-1 px-5 py-3">
              <div className="flex flex-wrap items-center gap-2"><span className="flex-1 font-medium">{m.titre}</span><Badge>{m.type_label}</Badge><Badge className={cn(m.actif ? "bg-success/15 text-success" : "bg-surface-muted text-muted")}>{m.actif ? "Actif" : "Inactif"}</Badge>{m.eglise ? <Badge className="bg-surface-muted text-muted">{m.eglise.name}</Badge> : null}</div>
              <ol className="list-decimal pl-5 text-xs text-muted">{m.etapes.map((e, i) => <li key={i}><span className="font-medium text-foreground">{e.titre}</span>{e.description ? ` — ${e.description}` : ""}</li>)}</ol>
              {m.cours_academy && <p className="text-xs text-primary">Cours recommandé : {m.cours_academy.titre}</p>}
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="outline" onClick={() => { setEdition(m); setEtapes(m.etapes.map((e) => (e.description ? `${e.titre} | ${e.description}` : e.titre)).join("\n")); setCours(String(m.cours_academy?.id ?? "")); }}>Modifier</Button>
                <Button size="sm" variant="ghost" onClick={() => agir(() => api(`/console/mentorat/modeles/${m.id}/`, { method: "PATCH", body: { actif: !m.actif } }), m.actif ? "Modèle désactivé." : "Modèle activé.")}>{m.actif ? "Désactiver" : "Activer"}</Button>
              </div>
            </li>
          ))}</ul>
        ) : <EmptyState title="Aucun modèle" />}
      </Card>
      {edition && (
        <Dialog open onOpenChange={(o) => !o && setEdition(null)} className="max-w-2xl" title={edition.titre}
          footer={<><Button variant="outline" onClick={() => setEdition(null)}>Annuler</Button><Button onClick={async () => {
            const liste = etapes.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => { const [titre, ...reste] = l.split("|"); return { titre: titre.trim(), description: reste.join("|").trim() }; });
            if (await agir(() => api(`/console/mentorat/modeles/${edition.id}/`, { method: "PATCH", body: { etapes: liste, cours_academy: cours ? Number(cours) : null } }), "Modèle enregistré.")) setEdition(null);
          }}>Enregistrer</Button></>}>
          <div className="space-y-3">
            <Field label="Étapes (une par ligne ; « titre | description »)">{(p) => <textarea {...p} rows={8} className="w-full rounded-lg border border-border bg-surface p-2 text-sm" value={etapes} onChange={(e) => setEtapes(e.target.value)} />}</Field>
            <Field label="Cours Alliance Academy recommandé">{(p) => <Select {...p} className="h-10 w-full" value={cours} onChange={(e) => setCours(e.target.value)}><option value="">Aucun</option>{q.data?.cours.map((c) => <option key={c.id} value={c.id}>{c.titre}</option>)}</Select>}</Field>
          </div>
        </Dialog>
      )}
    </div>
  );
}

export function MentoratPage() {
  const [onglet, setOnglet] = useState<"demandes" | "mentors" | "suivis" | "modeles">("demandes");
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><Compass className="size-5 text-primary" /> Mentorat et discipulat</h1>
        <p className="text-sm text-muted">Mentors validés par la pastorale, demandes d'accompagnement, parcours (dont la préparation au baptême) et suivi. Les rencontres apparaissent dans les rendez-vous pastoraux.</p>
      </div>
      <div role="tablist" className="flex flex-wrap gap-1">
        {([["demandes", "Demandes"], ["mentors", "Mentors"], ["suivis", "Accompagnements"], ["modeles", "Parcours"]] as const).map(([v, l]) => (
          <button key={v} type="button" role="tab" aria-selected={onglet === v} onClick={() => setOnglet(v)} className={cn("rounded-md px-3 py-1.5 text-sm", onglet === v ? "bg-primary text-white" : "text-muted hover:bg-surface-muted")}>{l}</button>
        ))}
      </div>
      {onglet === "demandes" && <Demandes />}
      {onglet === "mentors" && <Mentors />}
      {onglet === "suivis" && <Suivis />}
      {onglet === "modeles" && <Modeles />}
    </div>
  );
}

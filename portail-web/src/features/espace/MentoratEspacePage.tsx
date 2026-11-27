import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, CheckCircle2, Circle } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle, Input, Label, Select } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import { cn, depuisSaisieLocale, formatDateTime } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

type Accompagnement = {
  id: number; type_label: string; statut: string; statut_label: string; debut: string; mentor: { nom: string }; mentore: { nom: string }; progression: number; role: string;
  cours_recommande: { slug: string; titre: string } | null; objectifs: { id: number; titre: string; description: string; atteint_le: string | null }[];
  notes: { id: number; texte: string; partagee: boolean; auteur: string; le: string }[]; rencontres: { id: number; quand: string; sujet: string; mode_label: string; statut_label: string; lien_visio: string }[];
};
type Moi = { types: { code: string; label: string }[]; demandes: { id: number; type_label: string; statut: string; statut_label: string; eglise: string; reponse: string }[]; accompagnements: Accompagnement[];
  mentor: { statut: string; statut_label: string; domaines: string[]; capacite: number; disponible: boolean } | null; mentores: Accompagnement[]; a_une_assemblee: boolean };

function useEnvoi() {
  const qc = useQueryClient();
  const notifier = useToast();
  return useMutation({
    mutationFn: async ({ chemin, method = "POST", body }: { chemin: string; method?: "POST" | "PATCH" | "PUT" | "DELETE"; body?: unknown }) => { await ensureCsrf(); return api(chemin, { method, body }); },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["mentorat"] }),
    onError: (e) => notifier((e as Error).message),
  });
}

function Fiche({ a }: { a: Accompagnement }) {
  const envoi = useEnvoi();
  const mentor = a.role === "mentor";
  const [note, setNote] = useState({ texte: "", partagee: true });
  const [rdv, setRdv] = useState({ debut: "", sujet: "", mode: "sur_place" });
  const [objectif, setObjectif] = useState("");
  const base = `/mentorat/accompagnements/${a.id}`;
  return (
    <Card>
      <CardHeader><CardTitle>{a.type_label} — {mentor ? a.mentore.nom : `avec ${a.mentor.nom}`}</CardTitle><Badge>{a.statut_label}</Badge></CardHeader>
      <div className="space-y-4 px-5 pb-5 text-sm">
        <div className="h-2.5 overflow-hidden rounded-full bg-surface-muted" role="progressbar" aria-label={`Progression : ${a.progression} %`} aria-valuenow={a.progression} aria-valuemin={0} aria-valuemax={100}><div className="h-full bg-primary" style={{ width: `${a.progression}%` }} /></div>
        {a.cours_recommande && <p>Cours recommandé : <Link to={`/academy/${a.cours_recommande.slug}`} className="text-primary hover:underline">{a.cours_recommande.titre}</Link></p>}
        <ul className="space-y-1">{a.objectifs.map((o) => (
          <li key={o.id} className="flex items-start gap-2">
            {mentor ? <button type="button" aria-label={o.atteint_le ? `Rouvrir « ${o.titre} »` : `Valider « ${o.titre} »`} onClick={() => envoi.mutate({ chemin: `${base}/objectifs/${o.id}/`, method: "PATCH", body: { atteint: !o.atteint_le } })}>{o.atteint_le ? <CheckCircle2 className="size-5 text-success" /> : <Circle className="size-5 text-subtle" />}</button>
              : o.atteint_le ? <CheckCircle2 className="size-5 text-success" aria-label="Atteint" /> : <Circle className="size-5 text-subtle" aria-label="À venir" />}
            <span><span className={cn("font-medium", o.atteint_le && "line-through decoration-success")}>{o.titre}</span>{o.description && <span className="block text-xs text-muted">{o.description}</span>}</span>
          </li>
        ))}</ul>
        {mentor && a.statut === "actif" && (
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); envoi.mutate({ chemin: `${base}/objectifs/`, body: { titre: objectif } }); setObjectif(""); }}>
            <Input aria-label="Nouvel objectif" placeholder="Nouvel objectif" value={objectif} onChange={(e) => setObjectif(e.target.value)} /><Button type="submit" variant="outline" disabled={!objectif.trim()}>Ajouter</Button>
          </form>
        )}
        {a.rencontres.length > 0 && <ul className="space-y-1">{a.rencontres.map((r) => <li key={r.id} className="flex items-center gap-2"><CalendarClock className="size-4 text-primary" /> {r.quand} · {r.sujet || "Rencontre"} · {r.mode_label}{r.lien_visio && <a href={r.lien_visio} target="_blank" rel="noreferrer" className="text-primary hover:underline">Rejoindre</a>}</li>)}</ul>}
        {mentor && a.statut === "actif" && (
          <form className="grid gap-2 sm:grid-cols-4" onSubmit={(e) => { e.preventDefault(); envoi.mutate({ chemin: `${base}/rencontres/`, body: { debut: depuisSaisieLocale(rdv.debut), sujet: rdv.sujet, mode: rdv.mode } }); }}>
            <Input aria-label="Date de la rencontre" type="datetime-local" value={rdv.debut} onChange={(e) => setRdv({ ...rdv, debut: e.target.value })} />
            <Input aria-label="Sujet de la rencontre" placeholder="Sujet" value={rdv.sujet} onChange={(e) => setRdv({ ...rdv, sujet: e.target.value })} />
            <Select aria-label="Mode" value={rdv.mode} onChange={(e) => setRdv({ ...rdv, mode: e.target.value })}><option value="sur_place">Sur place</option><option value="telephone">Téléphone</option><option value="visio">Visio</option></Select>
            <Button type="submit" variant="outline" disabled={!rdv.debut}>Planifier</Button>
          </form>
        )}
        <ul className="space-y-2">{a.notes.map((n) => <li key={n.id} className="rounded-lg bg-surface-muted p-2"><span className="whitespace-pre-line">{n.texte}</span><span className="block text-xs text-subtle">{n.auteur} · {formatDateTime(n.le)}{mentor && !n.partagee ? " · note privée" : ""}</span></li>)}</ul>
        {mentor && (
          <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); envoi.mutate({ chemin: `${base}/notes/`, body: note }); setNote({ ...note, texte: "" }); }}>
            <textarea aria-label="Note" rows={2} className="w-full rounded-lg border border-border bg-surface p-2 text-sm" value={note.texte} onChange={(e) => setNote({ ...note, texte: e.target.value })} />
            <div className="flex items-center gap-3"><label className="flex items-center gap-2"><input type="checkbox" checked={note.partagee} onChange={(e) => setNote({ ...note, partagee: e.target.checked })} /> Visible de {a.mentore.nom}</label><Button type="submit" size="sm" disabled={!note.texte.trim()}>Enregistrer la note</Button></div>
          </form>
        )}
        {mentor && a.statut === "actif" && <Button size="sm" variant="ghost" onClick={() => window.confirm("Clôturer cet accompagnement ?") && envoi.mutate({ chemin: `${base}/`, method: "PATCH", body: { statut: "termine" } })}>Clôturer l'accompagnement</Button>}
      </div>
    </Card>
  );
}

export default function MentoratEspacePage() {
  useTitre("Mentorat");
  const ouvert = useEspaceOuvert("mentorat");
  const envoi = useEnvoi();
  const q = useQuery({ queryKey: ["mentorat"], queryFn: ({ signal }) => api<Moi>("/mentorat/", { signal }), enabled: ouvert });
  const eglises = useQuery({ queryKey: ["public", "assemblees"], queryFn: ({ signal }) => api<{ id: number; nom: string }[]>("/public/assemblees/", { signal }), enabled: ouvert && q.data?.a_une_assemblee === false });
  const [demande, setDemande] = useState({ type: "discipulat", message: "", eglise: "" });
  const [candidature, setCandidature] = useState<string[]>([]);
  if (!ouvert) return <EspaceFerme titre="Le mentorat n'est pas encore ouvert">Demandes d'accompagnement et parcours de disciple arriveront ici.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Etat requete={q}>{(m) => (
        <>
          {m.accompagnements.map((a) => <Fiche key={a.id} a={a} />)}
          {m.demandes.filter((d) => d.statut !== "affectee").map((d) => <p key={d.id} className="rounded-(--radius-card) border border-border bg-surface p-3 text-sm">{d.type_label} — {d.statut_label} ({d.eglise}){d.reponse && ` · ${d.reponse}`}{d.statut === "nouvelle" && <button type="button" className="ml-2 text-danger" onClick={() => envoi.mutate({ chemin: `/mentorat/demandes/${d.id}/`, method: "DELETE" })}>annuler</button>}</p>)}
          {!m.demandes.some((d) => d.statut === "nouvelle") && (
            <Card>
              <CardHeader><CardTitle>Demander un accompagnement</CardTitle></CardHeader>
              <form className="space-y-3 px-5 pb-5" onSubmit={(e) => { e.preventDefault(); envoi.mutate({ chemin: "/mentorat/demandes/", body: { ...demande, eglise: demande.eglise ? Number(demande.eglise) : null } }); }}>
                <div className="space-y-1"><Label htmlFor="m-type">Je souhaite</Label><Select id="m-type" value={demande.type} onChange={(e) => setDemande({ ...demande, type: e.target.value })} className="w-full">{m.types.map((t) => <option key={t.code} value={t.code}>{t.label}</option>)}</Select></div>
                {!m.a_une_assemblee && <div className="space-y-1"><Label htmlFor="m-eglise">Assemblée</Label><Select id="m-eglise" value={demande.eglise} onChange={(e) => setDemande({ ...demande, eglise: e.target.value })} className="w-full"><option value="">Choisir…</option>{eglises.data?.map((x) => <option key={x.id} value={x.id}>{x.nom}</option>)}</Select></div>}
                <div className="space-y-1"><Label htmlFor="m-message">Vos attentes (confidentiel, lu par la pastorale)</Label><textarea id="m-message" rows={3} className="w-full rounded-lg border border-border bg-surface p-2 text-sm" value={demande.message} onChange={(e) => setDemande({ ...demande, message: e.target.value })} /></div>
                <Button type="submit" disabled={envoi.isPending}>Envoyer ma demande</Button>
              </form>
            </Card>
          )}
          {m.mentores.length > 0 && <section className="space-y-3" aria-label="Personnes que j'accompagne"><h2 className="text-lg font-bold">Personnes que j'accompagne</h2>{m.mentores.map((a) => <Fiche key={a.id} a={a} />)}</section>}
          {m.a_une_assemblee && (
            <Card>
              <CardHeader><CardTitle>Devenir mentor</CardTitle>{m.mentor && <Badge>{m.mentor.statut_label}</Badge>}</CardHeader>
              <form className="space-y-2 px-5 pb-5 text-sm" onSubmit={(e) => { e.preventDefault(); envoi.mutate({ chemin: "/mentorat/candidature/", method: "PUT", body: { domaines: candidature.length ? candidature : m.mentor?.domaines ?? [] } }); }}>
                <p className="text-muted">Proposez d'accompagner des frères et sœurs ; la pastorale valide les candidatures.</p>
                <div className="flex flex-wrap gap-3">{m.types.map((t) => <label key={t.code} className="flex items-center gap-1"><input type="checkbox" checked={(candidature.length ? candidature : m.mentor?.domaines ?? []).includes(t.code)} onChange={() => { const base = candidature.length ? candidature : m.mentor?.domaines ?? []; setCandidature(base.includes(t.code) ? base.filter((x) => x !== t.code) : [...base, t.code]); }} /> {t.label}</label>)}</div>
                <Button type="submit" variant="outline" disabled={!(candidature.length || m.mentor?.domaines.length)}>{m.mentor ? "Mettre à jour" : "Proposer ma candidature"}</Button>
              </form>
            </Card>
          )}
        </>
      )}</Etat>
    </div>
  );
}

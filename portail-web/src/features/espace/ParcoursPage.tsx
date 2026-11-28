import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Check, Clock, MessageCircle, NotebookPen, Share2, Sparkles, Sun, Users } from "lucide-react";
import { useId, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle, Input, Label } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useEditions } from "@/features/bible/bible2";
import { api, ApiError, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { GroupeLecture, JourLecture, Lecture, MonPlan, PlanDetail, PlanResume } from "@/lib/types";
import { cn } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";
import { degrade, ETAPES, PRIERE_PAR_DEFAUT, TempsGuide } from "./TempsGuide";

const BASE = "/portail/parcours";
const PASTORAL = ["meditation", "priere", "question", "application"] as const;

async function ecrire<T>(chemin: string, method: "POST" | "DELETE" | "PUT", body?: unknown) {
  await ensureCsrf();
  return api<T>(chemin, { method, body });
}

function libelle(l: Lecture) {
  if (l.verset_debut) {
    if (l.fin !== l.debut) return `${l.livre} ${l.debut}:${l.verset_debut}-${l.fin}:${l.verset_fin ?? ""}`;
    return `${l.livre} ${l.debut}:${l.verset_debut}${l.verset_fin && l.verset_fin !== l.verset_debut ? `-${l.verset_fin}` : ""}`;
  }
  return `${l.livre} ${l.debut}${l.fin && l.fin !== l.debut ? `-${l.fin}` : ""}`;
}

/** Lien vers le lecteur Bible du portail (édition choisie), au premier verset du passage. */
function LienLecture({ version, l }: { version: string; l: Lecture }) {
  return (
    <Link to={`/bible/${encodeURIComponent(version)}/${encodeURIComponent(l.livre)}/${l.debut}${l.verset_debut ? `#v${l.verset_debut}` : ""}`}
      className="font-medium text-primary hover:underline">
      {libelle(l)}
    </Link>
  );
}

function NoteJour({ slug, numero }: { slug: string; numero: number }) {
  const notifier = useToast();
  const chemin = `${BASE}/plans/${slug}/jours/${numero}/note/`;
  const note = useQuery({ queryKey: ["parcours-note", slug, numero], queryFn: () => api<{ texte: string }>(chemin) });
  const [texte, setTexte] = useState<string | null>(null);
  const id = useId(); // unique : la note peut être ouverte dans la carte et dans le temps guidé
  const enregistrer = useMutation({
    mutationFn: () => ecrire(chemin, "PUT", { texte: texte ?? "" }),
    onSuccess: () => { notifier("Note enregistrée (visible par vous seul)."); setTexte(null); note.refetch(); },
  });
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>Ma note privée</Label>
      <textarea id={id} rows={3} maxLength={5000} className="w-full rounded-lg border border-border bg-background p-2 text-sm"
        value={texte ?? note.data?.texte ?? ""} onChange={(e) => setTexte(e.target.value)} placeholder="Ce que Dieu m'a dit aujourd'hui…" />
      {texte !== null && <Button size="sm" onClick={() => enregistrer.mutate()} disabled={enregistrer.isPending}>Enregistrer la note</Button>}
    </div>
  );
}

function Jour({ slug, version, j, aujourd, inscrit, aNote, compact = false, titrePlan = "", categorie, lus, total }: {
  slug: string; version: string; j: JourLecture; aujourd?: boolean; inscrit?: boolean; aNote?: boolean; compact?: boolean;
  titrePlan?: string; categorie?: string | null; lus?: number; total?: number;
}) {
  const qc = useQueryClient();
  const [note, setNote] = useState(false);
  const [guide, setGuide] = useState(false);
  const basculer = useMutation({
    mutationFn: (lu?: boolean) => ecrire(`${BASE}/plans/${slug}/jours/${j.numero}/lu/`, (lu ?? !j.lu) ? "POST" : "DELETE"),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["parcours"] });
      qc.invalidateQueries({ queryKey: ["plan", slug] });
    },
  });
  return (
    <div className={cn("space-y-3 rounded-2xl border p-4", aujourd ? "border-primary/50 bg-accent/30" : "border-border", compact && "p-3")}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className={cn("grid size-8 shrink-0 place-items-center rounded-full text-xs font-bold", j.lu ? "bg-green-600 text-white" : aujourd ? "bg-primary text-primary-fg" : "bg-surface-muted text-muted")}>
          {j.lu ? <Check className="size-4" aria-label="lu" /> : j.numero}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-semibold text-foreground">Jour {j.numero}{j.titre ? ` — ${j.titre}` : ""}{aujourd && <span className="ml-2 rounded-full bg-primary/10 px-2 py-0.5 text-[11px] font-bold text-primary">Aujourd'hui</span>}</span>
          <span className="flex flex-wrap gap-2 text-sm">{j.lectures.map((l, i) => <LienLecture key={i} version={version} l={l} />)}</span>
        </span>
        <span className="flex flex-wrap gap-1">
          <Button size="sm" variant={compact ? "outline" : "primary"} onClick={() => setGuide(true)}><Sparkles /> Temps guidé</Button>
          {inscrit && <Button size="sm" variant="ghost" aria-expanded={note} onClick={() => setNote(!note)}><NotebookPen /> {aNote ? "Ma note" : "Noter"}</Button>}
          {inscrit && (
            <Button size="sm" variant={j.lu ? "subtle" : "outline"} aria-pressed={j.lu} onClick={() => basculer.mutate(undefined)} disabled={basculer.isPending}>
              <Check /> {j.lu ? "Lu" : "Marquer comme lu"}
            </Button>
          )}
        </span>
      </div>
      {!compact && (
        <div className="grid gap-2 sm:grid-cols-2">
          {PASTORAL.filter((k) => j[k] || k === "priere").map((k) => {
            const e = ETAPES[k];
            return (
              <div key={k} className={cn("rounded-xl border-l-4 px-3 py-2 text-sm", e.fond)}>
                <p className="mb-0.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-subtle"><e.icone className="size-3.5" aria-hidden />{e.titre}</p>
                <p className="whitespace-pre-line text-foreground">{j[k] || PRIERE_PAR_DEFAUT}</p>
              </div>
            );
          })}
        </div>
      )}
      {note && <NoteJour slug={slug} numero={j.numero} />}
      {guide && (
        <TempsGuide j={j} version={version} titrePlan={titrePlan} categorie={categorie} inscrit={!!inscrit} lus={lus} total={total}
          note={<NoteJour slug={slug} numero={j.numero} />} onLu={() => basculer.mutateAsync(true)} onFermer={() => setGuide(false)} />
      )}
    </div>
  );
}

function MesPlans({ plans, categorieDe }: { plans: MonPlan[]; categorieDe: (slug: string) => string | undefined }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const rattraper = useMutation({
    mutationFn: (slug: string) => ecrire(`${BASE}/plans/${slug}/rattraper/`, "POST"),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["parcours"] }); notifier("Calendrier recalé : reprenez à la prochaine journée non lue."); },
  });
  if (!plans.length) return <EmptyState title="Aucun parcours en cours">Choisissez un plan de lecture ci-dessous.</EmptyState>;
  return (
    <div className="space-y-5 px-5 pb-5">
      {plans.map((p) => (
        <div key={p.plan.slug} className="space-y-3">
          <div className={cn("relative overflow-hidden rounded-2xl bg-gradient-to-br p-4 text-white", degrade(categorieDe(p.plan.slug)))}>
            <Sun aria-hidden className="pointer-events-none absolute -right-4 -top-4 size-28 text-white/10" />
            <div className="relative flex flex-wrap items-center gap-2">
              <h3 className="text-lg font-bold">{p.plan.titre}</h3>
              {p.termine ? <Badge className="bg-white text-green-700">Terminé 🎉</Badge> : p.retard > 0 && <Badge className="bg-amber-400 text-black">{p.retard} jour(s) de retard</Badge>}
              {p.groupe && <Badge className="bg-white/20 text-white"><Users className="size-3" aria-hidden /> {p.groupe.nom}</Badge>}
            </div>
            <p className="relative mt-1 flex flex-wrap items-center gap-x-3 text-xs text-white/85">
              {p.heure_rappel && <span className="flex items-center gap-1"><Clock className="size-3.5" aria-hidden /> rappel à {p.heure_rappel}</span>}
              <span>{p.version ?? p.plan.version}</span>
              <span>{p.lus} / {p.total} jours lus</span>
            </p>
            <div className="relative mt-3 h-2 overflow-hidden rounded-full bg-white/25" role="progressbar" aria-label={`Progression de ${p.plan.titre}`} aria-valuemin={0} aria-valuemax={p.total} aria-valuenow={p.lus}>
              <div className="h-full rounded-full bg-white transition-[width]" style={{ width: `${p.total ? (p.lus / p.total) * 100 : 0}%` }} />
            </div>
          </div>
          {p.du_jour && <Jour slug={p.plan.slug} version={p.version ?? p.plan.version} j={p.du_jour} aujourd inscrit aNote={p.notes?.includes(p.du_jour.numero)}
            titrePlan={p.plan.titre} categorie={categorieDe(p.plan.slug)} lus={p.lus} total={p.total} />}
          <div className="flex flex-wrap gap-3">
            <Link to={`/espace/parcours?plan=${p.plan.slug}`} className="text-sm text-primary hover:underline">Voir tout le plan</Link>
            {p.retard > 1 && !p.groupe && !p.campagne && (
              <button type="button" className="text-sm text-primary hover:underline" onClick={() => rattraper.mutate(p.plan.slug)}>Rattraper mon retard</button>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

function DetailPlan({ slug }: { slug: string }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const plan = useQuery({ queryKey: ["plan", slug], queryFn: () => api<PlanDetail>(`${BASE}/plans/${slug}/`) });
  const editions = useEditions();
  const [rappel, setRappel] = useState("07:00");
  const [version, setVersion] = useState("");
  const [page, setPage] = useState(0);
  const [groupe, setGroupe] = useState({ nom: "", debut: "" });
  const rafraichir = () => { qc.invalidateQueries({ queryKey: ["parcours"] }); qc.invalidateQueries({ queryKey: ["plan", slug] }); };
  const inscrire = useMutation({
    mutationFn: () => ecrire(`${BASE}/plans/${slug}/inscription/`, "POST", { heure_rappel: rappel || null, ...(version ? { version } : {}) }),
    onSuccess: () => { rafraichir(); notifier("Parcours commencé : bonne lecture !"); },
  });
  const quitter = useMutation({ mutationFn: () => ecrire(`${BASE}/plans/${slug}/inscription/`, "DELETE"), onSuccess: rafraichir });
  const creerGroupe = useMutation({
    mutationFn: () => ecrire<GroupeLecture>(`${BASE}/groupes/`, "POST", { plan: slug, nom: groupe.nom, ...(groupe.debut ? { debut: groupe.debut } : {}) }),
    onSuccess: (g) => { rafraichir(); qc.invalidateQueries({ queryKey: ["groupes"] }); notifier(`Groupe créé : code d'invitation ${g.code}`); },
    onError: (e) => notifier(e instanceof ApiError ? e.message : "Création impossible"),
  });
  const PAR_PAGE = 30;
  return (
    <Etat requete={plan} lignes={3}>
      {(p) => {
        const pages = Math.ceil(p.programme.length / PAR_PAGE);
        const lecture = p.suivi?.version ?? p.version;
        return (
          <div className="space-y-3 px-5 pb-5">
            <p className="text-sm text-muted">{p.description}</p>
            <p className="text-xs text-subtle">{p.categorie_label}{p.public_label && p.public_label !== "Tous" ? ` · ${p.public_label}` : ""}{p.campagne ? ` · campagne commune depuis le ${p.campagne_debut}` : ""}{p.enseignements ? " · méditations validées" : ""}</p>
            {p.inscrit ? (
              <Button variant="ghost" size="sm" className="text-danger" onClick={() => quitter.mutate()}>Arrêter ce parcours (efface ma progression)</Button>
            ) : (
              <div className="flex flex-wrap items-end gap-2">
                <div className="space-y-1">
                  <Label htmlFor="rappel">Rappel quotidien</Label>
                  <Input id="rappel" type="time" value={rappel} onChange={(e) => setRappel(e.target.value)} className="w-32" />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="edition">Édition</Label>
                  <select id="edition" className="h-10 rounded-lg border border-border bg-background px-2 text-sm" value={version} onChange={(e) => setVersion(e.target.value)}>
                    <option value="">{p.version} (par défaut)</option>
                    {(editions.data ?? []).filter((e) => e.disponible && e.code !== p.version).map((e) => <option key={e.code} value={e.code}>{e.code} — {e.nom}</option>)}
                  </select>
                </div>
                <Button onClick={() => inscrire.mutate()} disabled={inscrire.isPending}><BookOpen /> Commencer ce parcours</Button>
              </div>
            )}
            {!p.campagne && (
              <details className="rounded-lg border border-border p-3 text-sm">
                <summary className="cursor-pointer font-medium"><Users className="mr-1 inline size-4" aria-hidden /> Lire ce plan en groupe</summary>
                <div className="mt-2 flex flex-wrap items-end gap-2">
                  <div className="space-y-1"><Label htmlFor="nom-groupe">Nom du groupe</Label><Input id="nom-groupe" maxLength={120} value={groupe.nom} onChange={(e) => setGroupe({ ...groupe, nom: e.target.value })} /></div>
                  <div className="space-y-1"><Label htmlFor="debut-groupe">Début commun</Label><Input id="debut-groupe" type="date" value={groupe.debut} onChange={(e) => setGroupe({ ...groupe, debut: e.target.value })} /></div>
                  <Button onClick={() => creerGroupe.mutate()} disabled={!groupe.nom.trim() || creerGroupe.isPending}>Créer le groupe</Button>
                </div>
              </details>
            )}
            <ol className="space-y-2">
              {p.programme.slice(page * PAR_PAGE, (page + 1) * PAR_PAGE).map((j) => (
                <li key={j.numero}><Jour slug={p.slug} version={lecture} j={j} inscrit={p.inscrit} aNote={p.suivi?.notes?.includes(j.numero)} aujourd={p.suivi?.jour_calendrier === j.numero}
                  compact titrePlan={p.titre} categorie={p.categorie} lus={p.suivi?.lus} total={p.suivi?.total} /></li>
              ))}
            </ol>
            {pages > 1 && (
              <div className="flex items-center justify-between text-sm">
                <Button size="sm" variant="outline" disabled={page === 0} onClick={() => setPage(page - 1)}>Précédents</Button>
                <span className="text-subtle">Jours {page * PAR_PAGE + 1}–{Math.min((page + 1) * PAR_PAGE, p.programme.length)} sur {p.programme.length}</span>
                <Button size="sm" variant="outline" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Suivants</Button>
              </div>
            )}
          </div>
        );
      }}
    </Etat>
  );
}

function Groupe({ id }: { id: number }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const g = useQuery({ queryKey: ["groupe", id], queryFn: () => api<GroupeLecture>(`${BASE}/groupes/${id}/`) });
  const [message, setMessage] = useState("");
  const [email, setEmail] = useState("");
  const envoyer = useMutation({
    mutationFn: () => ecrire(`${BASE}/groupes/${id}/messages/`, "POST", { texte: message, numero: g.data?.jour_calendrier || null }),
    onSuccess: () => { setMessage(""); g.refetch(); },
    onError: (e) => notifier(e instanceof ApiError ? e.message : "Message non envoyé"),
  });
  const inviter = useMutation({
    mutationFn: () => ecrire<{ detail: string }>(`${BASE}/groupes/${id}/inviter/`, "POST", { email }),
    onSuccess: (r) => { setEmail(""); notifier(r.detail); },
  });
  const retirer = useMutation({ mutationFn: (m: number) => ecrire(`${BASE}/groupes/${id}/messages/${m}/`, "DELETE"), onSuccess: () => g.refetch() });
  const quitter = useMutation({ mutationFn: () => ecrire(`${BASE}/groupes/${id}/`, "DELETE"), onSuccess: () => { qc.invalidateQueries({ queryKey: ["groupes"] }); qc.invalidateQueries({ queryKey: ["parcours"] }); } });
  return (
    <Etat requete={g} lignes={3}>
      {(d) => (
        <div className="space-y-3 px-5 pb-5 text-sm">
          <p className="text-subtle">{d.membres} membre(s) · jour {d.jour_calendrier} / {d.total} · code d'invitation <strong className="font-mono text-foreground">{d.code}</strong>
            <button type="button" className="ml-2 inline-flex items-center gap-1 text-primary hover:underline" onClick={() => navigator.clipboard?.writeText(d.code ?? "").then(() => notifier("Code copié"))}><Share2 className="size-3.5" aria-hidden /> Copier</button>
          </p>
          {!!d.progression?.length && (
            <div aria-label="Progression du groupe (nombre de lecteurs par jour)" className="flex h-12 items-end gap-0.5">
              {d.progression.slice(-30).map((x) => (
                <span key={x.numero} title={`Jour ${x.numero} : ${x.lecteurs} lecteur(s)`} className="w-2 rounded-t bg-primary/70" style={{ height: `${Math.max(8, (x.lecteurs / Math.max(1, d.membres)) * 100)}%` }} />
              ))}
            </div>
          )}
          <ul className="max-h-72 space-y-2 overflow-y-auto">
            {(d.messages ?? []).map((m) => (
              <li key={m.id} className={cn("rounded-lg p-2", m.moi ? "bg-accent/50" : "bg-surface-muted")}>
                <p className="text-xs text-subtle">{m.auteur}{m.numero ? ` · jour ${m.numero}` : ""}{m.masque ? " · masqué" : ""}</p>
                <p className="whitespace-pre-line">{m.masque ? "Message masqué par l'animateur." : m.texte}</p>
                {(m.moi || (d.animateur && !m.masque)) && <button type="button" className="text-xs text-danger hover:underline" onClick={() => retirer.mutate(m.id)}>{m.moi ? "Supprimer" : "Masquer"}</button>}
              </li>
            ))}
            {!d.messages?.length && <li className="text-subtle">Aucun message : partagez ce que la lecture du jour vous inspire.</li>}
          </ul>
          <div className="flex gap-2">
            <Input aria-label="Message au groupe" maxLength={2000} value={message} onChange={(e) => setMessage(e.target.value)} placeholder="Partager avec le groupe…" />
            <Button onClick={() => envoyer.mutate()} disabled={!message.trim() || envoyer.isPending}><MessageCircle /> Envoyer</Button>
          </div>
          <div className="flex gap-2">
            <Input aria-label="Adresse e-mail à inviter" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Inviter par e-mail" />
            <Button variant="outline" onClick={() => inviter.mutate()} disabled={!email.includes("@") || inviter.isPending}>Inviter</Button>
          </div>
          <Button variant="ghost" size="sm" className="text-danger" onClick={() => quitter.mutate()}>Quitter le groupe</Button>
        </div>
      )}
    </Etat>
  );
}

function Groupes() {
  const qc = useQueryClient();
  const notifier = useToast();
  const groupes = useQuery({ queryKey: ["groupes"], queryFn: () => api<GroupeLecture[]>(`${BASE}/groupes/`) });
  const [code, setCode] = useState("");
  const [ouvert, setOuvert] = useState<number | null>(null);
  const rafraichir = () => { qc.invalidateQueries({ queryKey: ["groupes"] }); qc.invalidateQueries({ queryKey: ["parcours"] }); };
  const rejoindre = useMutation({
    mutationFn: () => ecrire<GroupeLecture>(`${BASE}/groupes/rejoindre/`, "POST", { code }),
    onSuccess: (g) => { setCode(""); rafraichir(); notifier(`Vous avez rejoint « ${g.nom} ».`); },
    onError: () => notifier("Code invalide."),
  });
  const repondre = useMutation({ mutationFn: ({ id, accepter }: { id: number; accepter: boolean }) => ecrire(`${BASE}/groupes/${id}/reponse/`, "POST", { accepter }), onSuccess: rafraichir });
  return (
    <Card>
      <CardHeader><CardTitle>Lectures en groupe</CardTitle></CardHeader>
      <div className="flex gap-2 px-5 pb-3">
        <Input aria-label="Code d'invitation" value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} placeholder="Code d'invitation" className="max-w-48 font-mono" />
        <Button variant="outline" onClick={() => rejoindre.mutate()} disabled={code.length < 6}>Rejoindre</Button>
      </div>
      <Etat requete={groupes} lignes={1}>
        {(liste) => liste.length ? (
          <ul className="divide-y divide-border">
            {liste.map((g) => (
              <li key={g.id}>
                {g.statut === "invite" ? (
                  <div className="flex flex-wrap items-center gap-2 px-5 py-3 text-sm">
                    <span className="flex-1">Invitation : <strong>{g.nom}</strong> — {g.plan.titre}</span>
                    <Button size="sm" onClick={() => repondre.mutate({ id: g.id, accepter: true })}>Accepter</Button>
                    <Button size="sm" variant="ghost" onClick={() => repondre.mutate({ id: g.id, accepter: false })}>Décliner</Button>
                  </div>
                ) : (
                  <>
                    <button type="button" aria-expanded={ouvert === g.id} onClick={() => setOuvert(ouvert === g.id ? null : g.id)} className="flex w-full items-center gap-3 px-5 py-3 text-left hover:bg-surface-muted">
                      <span className="min-w-0 flex-1"><span className="block font-medium">{g.nom}</span><span className="block text-xs text-subtle">{g.plan.titre} · {g.membres} membre(s)</span></span>
                      {g.animateur && <Badge>Animateur</Badge>}
                    </button>
                    {ouvert === g.id && <Groupe id={g.id} />}
                  </>
                )}
              </li>
            ))}
          </ul>
        ) : <p className="px-5 pb-5 text-sm text-subtle">Créez un groupe depuis un plan, ou rejoignez-en un avec un code.</p>}
      </Etat>
    </Card>
  );
}

export default function ParcoursPage() {
  useTitre("Parcours spirituel");
  const ouvert = useEspaceOuvert("parcours");
  const mes = useQuery({ queryKey: ["parcours"], queryFn: () => api<MonPlan[]>(`${BASE}/`), enabled: ouvert });
  const plans = useQuery({ queryKey: ["parcours", "plans"], queryFn: () => api<PlanResume[]>(`${BASE}/plans/`), enabled: ouvert });
  const [params] = useSearchParams();
  const [ouvertPlan, setOuvertPlan] = useState<string | null>(params.get("plan"));
  const [categorie, setCategorie] = useState("");
  if (!ouvert) return <EspaceFerme titre="Le parcours spirituel n'est pas encore ouvert">Les plans de lecture seront disponibles ici dès leur ouverture.</EspaceFerme>;
  const categories = [...new Map((plans.data ?? []).filter((p) => p.categorie).map((p) => [p.categorie!, p.categorie_label ?? p.categorie!])).entries()];
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Card>
        <CardHeader><CardTitle>Ma lecture du jour</CardTitle></CardHeader>
        <Etat requete={mes} lignes={2}>{(liste) => <MesPlans plans={liste} categorieDe={(slug) => plans.data?.find((x) => x.slug === slug)?.categorie} />}</Etat>
      </Card>
      <Groupes />
      <Card>
        <CardHeader><CardTitle>Plans de lecture</CardTitle></CardHeader>
        {categories.length > 1 && (
          <div className="flex flex-wrap gap-2 px-5 pb-3" role="group" aria-label="Catégories">
            {[["", "Tous"], ...categories].map(([k, l]) => (
              <Button key={k} size="sm" variant={categorie === k ? "primary" : "outline"} aria-pressed={categorie === k} onClick={() => setCategorie(k)}>{l}</Button>
            ))}
          </div>
        )}
        <Etat requete={plans} lignes={2}>
          {(liste) => liste.length ? (
            <div className="space-y-4 px-5 pb-5">
              <ul className="grid gap-3 sm:grid-cols-2">
                {liste.filter((p) => !categorie || p.categorie === categorie).map((p) => (
                  <li key={p.slug}>
                    <button type="button" aria-expanded={ouvertPlan === p.slug} onClick={() => setOuvertPlan(ouvertPlan === p.slug ? null : p.slug)}
                      className={cn("relative flex h-36 w-full flex-col overflow-hidden rounded-2xl bg-gradient-to-br p-4 text-left text-white shadow-sm transition hover:-translate-y-0.5 hover:shadow-lg",
                        degrade(p.categorie), ouvertPlan === p.slug && "ring-4 ring-primary/40")}>
                      <BookOpen aria-hidden className="pointer-events-none absolute -bottom-5 -right-3 size-28 text-white/15" />
                      <span className="relative flex items-center gap-2">
                        {p.categorie_label && <span className="rounded-full bg-white/20 px-2 py-0.5 text-[11px] font-semibold">{p.categorie_label}</span>}
                        {p.campagne && <span className="rounded-full bg-amber-400 px-2 py-0.5 text-[11px] font-semibold text-black">Campagne</span>}
                        {p.inscrit && <span className="ml-auto rounded-full bg-white px-2 py-0.5 text-[11px] font-bold text-indigo-700">En cours</span>}
                      </span>
                      <span className="relative mt-auto block text-lg font-bold leading-tight">{p.titre}</span>
                      <span className="relative block text-xs text-white/85">{p.jours} jours{p.theme ? ` · ${p.theme}` : ""}{p.eglise ? ` · ${p.eglise}` : ""}</span>
                    </button>
                  </li>
                ))}
              </ul>
              {ouvertPlan && liste.some((p) => p.slug === ouvertPlan) && (
                <section aria-label="Détail du plan" className="rounded-2xl border border-border pt-4">
                  <h3 className="px-5 pb-2 text-lg font-bold">{liste.find((p) => p.slug === ouvertPlan)!.titre}</h3>
                  <DetailPlan slug={ouvertPlan} />
                </section>
              )}
            </div>
          ) : <EmptyState title="Aucun plan publié pour le moment" />}
        </Etat>
      </Card>
      <p className="text-center text-xs text-subtle">Votre progression et vos notes sont privées ; dans un groupe, seule la progression agrégée est partagée.</p>
    </div>
  );
}

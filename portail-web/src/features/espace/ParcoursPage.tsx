import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Check, Clock, MessageCircle, NotebookPen, Share2, Users } from "lucide-react";
import { useState } from "react";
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

const BASE = "/portail/parcours";
const PASTORAL = [["meditation", "Méditation"], ["priere", "Prière"], ["question", "Question"], ["application", "Application"]] as const;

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
  const enregistrer = useMutation({
    mutationFn: () => ecrire(chemin, "PUT", { texte: texte ?? "" }),
    onSuccess: () => { notifier("Note enregistrée (visible par vous seul)."); setTexte(null); note.refetch(); },
  });
  return (
    <div className="space-y-2">
      <Label htmlFor={`note-${slug}-${numero}`}>Ma note privée</Label>
      <textarea id={`note-${slug}-${numero}`} rows={3} maxLength={5000} className="w-full rounded-lg border border-border bg-background p-2 text-sm"
        value={texte ?? note.data?.texte ?? ""} onChange={(e) => setTexte(e.target.value)} placeholder="Ce que Dieu m'a dit aujourd'hui…" />
      {texte !== null && <Button size="sm" onClick={() => enregistrer.mutate()} disabled={enregistrer.isPending}>Enregistrer la note</Button>}
    </div>
  );
}

function Jour({ slug, version, j, aujourd, inscrit, aNote }: { slug: string; version: string; j: JourLecture; aujourd?: boolean; inscrit?: boolean; aNote?: boolean }) {
  const qc = useQueryClient();
  const [note, setNote] = useState(false);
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
        <span className="text-sm font-semibold text-foreground">Jour {j.numero}{j.titre ? ` — ${j.titre}` : ""}</span>
        <span className="flex flex-wrap gap-2 text-sm">{j.lectures.map((l, i) => <LienLecture key={i} version={version} l={l} />)}</span>
        {inscrit && (
          <span className="ml-auto flex gap-1">
            <Button size="sm" variant="ghost" aria-expanded={note} onClick={() => setNote(!note)}><NotebookPen /> {aNote ? "Ma note" : "Noter"}</Button>
            <Button size="sm" variant={j.lu ? "subtle" : "outline"} aria-pressed={j.lu} onClick={() => basculer.mutate()} disabled={basculer.isPending}>
              <Check /> {j.lu ? "Lu" : "Marquer comme lu"}
            </Button>
          </span>
        )}
      </div>
      {PASTORAL.filter(([k]) => j[k]).map(([k, label]) => (
        <div key={k} className="text-sm"><p className="text-xs font-semibold uppercase tracking-wide text-subtle">{label}</p><p className="whitespace-pre-line text-muted">{j[k]}</p></div>
      ))}
      {note && <NoteJour slug={slug} numero={j.numero} />}
    </div>
  );
}

function MesPlans({ plans }: { plans: MonPlan[] }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const rattraper = useMutation({
    mutationFn: (slug: string) => ecrire(`${BASE}/plans/${slug}/rattraper/`, "POST"),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["parcours"] }); notifier("Calendrier recalé : reprenez à la prochaine journée non lue."); },
  });
  if (!plans.length) return <EmptyState title="Aucun parcours en cours">Choisissez un plan de lecture ci-dessous.</EmptyState>;
  return (
    <div className="space-y-4 px-5 pb-5">
      {plans.map((p) => (
        <div key={p.plan.slug} className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-semibold text-foreground">{p.plan.titre}</h3>
            {p.termine ? <Badge className="bg-success/15 text-success">Terminé 🎉</Badge> : p.retard > 0 && <Badge className="bg-warning/15 text-warning">{p.retard} jour(s) de retard</Badge>}
            {p.groupe && <Badge><Users className="size-3" aria-hidden /> {p.groupe.nom}</Badge>}
            {p.heure_rappel && <span className="flex items-center gap-1 text-xs text-subtle"><Clock className="size-3.5" aria-hidden /> rappel à {p.heure_rappel}</span>}
            <span className="text-xs text-subtle">{p.version ?? p.plan.version}</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-surface-muted" role="progressbar" aria-label={`Progression de ${p.plan.titre}`} aria-valuemin={0} aria-valuemax={p.total} aria-valuenow={p.lus}>
            <div className="h-full bg-primary" style={{ width: `${p.total ? (p.lus / p.total) * 100 : 0}%` }} />
          </div>
          <p className="text-xs text-subtle">{p.lus} / {p.total} jours lus</p>
          {p.du_jour && <Jour slug={p.plan.slug} version={p.version ?? p.plan.version} j={p.du_jour} aujourd inscrit aNote={p.notes?.includes(p.du_jour.numero)} />}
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
                <li key={j.numero}><Jour slug={p.slug} version={lecture} j={j} inscrit={p.inscrit} aNote={p.suivi?.notes?.includes(j.numero)} aujourd={p.suivi?.jour_calendrier === j.numero} /></li>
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
        <Etat requete={mes} lignes={2}>{(liste) => <MesPlans plans={liste} />}</Etat>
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
            <ul className="divide-y divide-border">
              {liste.filter((p) => !categorie || p.categorie === categorie).map((p) => (
                <li key={p.slug}>
                  <button type="button" aria-expanded={ouvertPlan === p.slug} onClick={() => setOuvertPlan(ouvertPlan === p.slug ? null : p.slug)}
                    className="flex w-full items-center gap-3 px-5 py-3 text-left hover:bg-surface-muted">
                    <span className="min-w-0 flex-1">
                      <span className="block font-medium text-foreground">{p.titre}</span>
                      <span className="block text-xs text-subtle">{p.jours} jours{p.theme ? ` · ${p.theme}` : ""}{p.eglise ? ` · ${p.eglise}` : ""}</span>
                    </span>
                    {p.campagne && <Badge className="bg-warning/15 text-warning">Campagne</Badge>}
                    {p.inscrit && <Badge>En cours</Badge>}
                  </button>
                  {ouvertPlan === p.slug && <DetailPlan slug={p.slug} />}
                </li>
              ))}
            </ul>
          ) : <EmptyState title="Aucun plan publié pour le moment" />}
        </Etat>
      </Card>
      <p className="text-center text-xs text-subtle">Votre progression et vos notes sont privées ; dans un groupe, seule la progression agrégée est partagée.</p>
    </div>
  );
}

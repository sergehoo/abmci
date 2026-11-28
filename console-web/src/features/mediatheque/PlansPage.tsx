import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Library, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useSession } from "@/features/auth/session";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Field, Switch, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import { can } from "@/lib/permissions";
import type { JourPlan, PlanLecture } from "@/lib/types";
import { cn } from "@/lib/utils";

type Liste = { count: number; results: PlanLecture[]; droits: { national: boolean; create: boolean } };
type Bible = { versions: string[]; version: string; livres: { livre: string; chapitres: number }[] };

function Creation({ national, onClose }: { national: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const session = useSession().data ?? undefined;
  const eglises = (session?.eglises ?? []).filter((e) => can(session, "mediatheque.create", e.id));
  const [version, setVersion] = useState("");
  const bible = useQuery({ queryKey: ["bible-livres", version], queryFn: () => api<Bible>(`/console/spiritualite/bible/${version ? `?version=${version}` : ""}`) });
  const [f, setF] = useState({ titre: "", description: "", eglise: national ? "" : String(eglises[0]?.id ?? ""), chapitres: "1", publie: false });
  const [livres, setLivres] = useState<string[]>([]);
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const [envoi, setEnvoi] = useState(false);
  const total = (bible.data?.livres ?? []).filter((l) => livres.includes(l.livre)).reduce((n, l) => n + Math.ceil(l.chapitres / Number(f.chapitres)), 0);
  const creer = async () => {
    setEnvoi(true);
    setErreurs({});
    try {
      await api("/console/spiritualite/plans/", {
        method: "POST",
        body: { titre: f.titre, description: f.description, eglise: f.eglise ? Number(f.eglise) : null, version: bible.data?.version, livres, chapitres_par_jour: Number(f.chapitres), publie: f.publie },
      });
      qc.invalidateQueries({ queryKey: ["plans"] });
      toast.success(`Plan créé : ${total} jours.`);
      onClose();
    } catch (e) {
      setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message });
    } finally {
      setEnvoi(false);
    }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-3xl" title="Nouveau plan de lecture"
      description="Les journées sont générées à partir des livres de la Bible enregistrée ; les enseignements rédigés ensuite sont soumis à validation pastorale."
      footer={<><Button variant="outline" onClick={onClose}>Annuler</Button><Button onClick={creer} disabled={envoi || !f.titre.trim() || !livres.length}>Créer ({total} jours)</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Titre" required error={erreurs.titre}>{(p) => <Input {...p} maxLength={160} value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} />}</Field>
        <Field label="Assemblée" hint={national ? "Vide : plan national" : undefined}>{(p) => <Select {...p} className="h-10 w-full" value={f.eglise} onChange={(e) => setF({ ...f, eglise: e.target.value })}>{national && <option value="">Toutes (national)</option>}{eglises.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</Select>}</Field>
        <Field label="Description" className="sm:col-span-2">{(p) => <Textarea {...p} rows={2} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />}</Field>
        <Field label="Version">{(p) => <Select {...p} className="h-10 w-full" value={bible.data?.version ?? ""} onChange={(e) => { setVersion(e.target.value); setLivres([]); }}>{(bible.data?.versions ?? []).map((v) => <option key={v}>{v}</option>)}</Select>}</Field>
        <Field label="Chapitres par jour">{(p) => <Select {...p} className="h-10 w-full" value={f.chapitres} onChange={(e) => setF({ ...f, chapitres: e.target.value })}>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}</Select>}</Field>
        <fieldset className="space-y-2 sm:col-span-2">
          <legend className="text-sm font-medium">Livres ({livres.length} choisis)</legend>
          {bible.isPending ? <Skeleton className="h-24" /> : bible.data?.livres.length ? (
            <div className="grid max-h-56 grid-cols-2 gap-1 overflow-y-auto rounded-lg border border-border p-2 sm:grid-cols-4">
              {bible.data.livres.map((l) => (
                <label key={l.livre} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" className="size-4 accent-(--primary)" checked={livres.includes(l.livre)}
                    onChange={(e) => setLivres(e.target.checked ? [...livres, l.livre] : livres.filter((x) => x !== l.livre))} />
                  {l.livre} <span className="text-xs text-subtle">({l.chapitres})</span>
                </label>
              ))}
            </div>
          ) : <p className="text-sm text-muted">Aucune Bible enregistrée sur le serveur.</p>}
          {erreurs.livres && <p className="text-xs text-danger">{erreurs.livres}</p>}
        </fieldset>
        <span className="flex items-center gap-2 text-sm"><Switch checked={f.publie} onChange={(v) => setF({ ...f, publie: v })} label="Publier" /> Publier tout de suite</span>
        {erreurs.detail && <p role="alert" className="text-sm text-danger sm:col-span-2">{erreurs.detail}</p>}
      </div>
    </Dialog>
  );
}

export const CATEGORIES: Record<string, string> = {
  bible: "Toute la Bible", chronologique: "Chronologique", nouveau_testament: "Nouveau Testament", livre: "Livre biblique",
  thematique: "Thématique", autre: "Autre",
};
export const PUBLICS: Record<string, string> = {
  tous: "Tous", nouveaux_convertis: "Nouveaux convertis", jeunes: "Jeunes", familles: "Familles", responsables: "Responsables et leaders",
};
const CHAMPS_PASTORAUX = [
  ["meditation", "Méditation"], ["priere", "Prière"], ["question", "Question de réflexion"], ["application", "Application pratique"],
] as const;
type Champ = "titre" | (typeof CHAMPS_PASTORAUX)[number][0];
type Stats = { inscrits: number; actifs_7_jours: number; termines: number; groupes: number; messages: number; lectures_par_jour: { numero: number; lectures: number }[] };

export function statutBadge(p: PlanLecture) {
  const ton = { aucun: "bg-surface-muted text-muted", brouillon: "bg-warning/15 text-warning", en_validation: "bg-primary/15 text-primary", valide: "bg-success/15 text-success" }[p.statut_pastoral];
  return <Badge className={ton}>{p.statut_pastoral_label}</Badge>;
}

/** Journée : lectures (fixes) et enseignements (rédigés puis validés pastoralement) */
export function JourneeLecture({ j, editable, onSave }: { j: JourPlan; editable: boolean; onSave?: (champs: Partial<Record<Champ, string>>) => Promise<void> }) {
  const [v, setV] = useState<Partial<Record<Champ, string>>>({});
  const modifie = Object.entries(v).some(([k, x]) => x !== j[k as Champ]);
  return (
    <li className="rounded-lg border border-border p-3">
      <p className="text-sm font-medium">Jour {j.numero}{j.titre ? ` — ${j.titre}` : ""}</p>
      <p className="text-xs text-subtle">{j.libelle}</p>
      {editable ? (
        <div className="mt-2 grid gap-2 sm:grid-cols-2">
          <Input aria-label={`Intitulé du jour ${j.numero}`} placeholder="Intitulé (facultatif)" className="sm:col-span-2"
            value={v.titre ?? j.titre} onChange={(e) => setV({ ...v, titre: e.target.value })} />
          {CHAMPS_PASTORAUX.map(([k, label]) => (
            <Textarea key={k} rows={2} aria-label={`${label} du jour ${j.numero}`} placeholder={label}
              value={v[k] ?? j[k]} onChange={(e) => setV({ ...v, [k]: e.target.value })} />
          ))}
          {modifie && <div className="sm:col-span-2"><Button size="sm" onClick={async () => { await onSave?.(v); setV({}); }}>Enregistrer le jour {j.numero}</Button></div>}
        </div>
      ) : (
        <dl className="mt-1 space-y-1 text-sm">
          {CHAMPS_PASTORAUX.filter(([k]) => j[k]).map(([k, label]) => (
            <div key={k}><dt className="text-xs font-medium text-subtle">{label}</dt><dd className="whitespace-pre-line text-muted">{j[k]}</dd></div>
          ))}
        </dl>
      )}
    </li>
  );
}

function Parametres({ p, onSaved }: { p: PlanLecture; onSaved: () => void }) {
  const toast = useToast();
  const [f, setF] = useState({
    categorie: p.categorie, theme: p.theme, public: p.public, publication_le: p.publication_le ? p.publication_le.slice(0, 16) : "",
    campagne: p.campagne, campagne_debut: p.campagne_debut ?? "",
  });
  const enregistrer = async () => {
    try {
      await api(`/console/spiritualite/plans/${p.id}/`, { method: "PATCH", body: {
        ...f, publication_le: f.publication_le ? new Date(f.publication_le).toISOString() : null, campagne_debut: f.campagne_debut || null,
      } });
      toast.success("Paramètres enregistrés.");
      onSaved();
    } catch (e) {
      toast.error(e instanceof ApiError && Object.keys(e.fields).length ? Object.values(e.fields).join(" ") : (e as Error).message);
    }
  };
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <Field label="Catégorie">{(a) => <Select {...a} className="h-10 w-full" disabled={!p.droits.update} value={f.categorie} onChange={(e) => setF({ ...f, categorie: e.target.value })}>{Object.entries(CATEGORIES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>}</Field>
      <Field label="Public visé">{(a) => <Select {...a} className="h-10 w-full" disabled={!p.droits.update} value={f.public} onChange={(e) => setF({ ...f, public: e.target.value })}>{Object.entries(PUBLICS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>}</Field>
      <Field label="Thème">{(a) => <Input {...a} maxLength={60} disabled={!p.droits.update} value={f.theme} onChange={(e) => setF({ ...f, theme: e.target.value })} />}</Field>
      <Field label="Publication programmée" hint="Vide : visible dès la publication">{(a) => <Input {...a} type="datetime-local" disabled={!p.droits.update} value={f.publication_le} onChange={(e) => setF({ ...f, publication_le: e.target.value })} />}</Field>
      <span className="flex items-center gap-2 text-sm"><Switch checked={f.campagne} onChange={(v) => setF({ ...f, campagne: v })} label="Campagne" disabled={!p.droits.update} /> Campagne de lecture commune</span>
      {f.campagne && <Field label="Début de la campagne">{(a) => <Input {...a} type="date" disabled={!p.droits.update} value={f.campagne_debut} onChange={(e) => setF({ ...f, campagne_debut: e.target.value })} />}</Field>}
      {p.droits.update && <div className="sm:col-span-2"><Button size="sm" onClick={enregistrer}>Enregistrer les paramètres</Button></div>}
    </div>
  );
}

function Validation({ p, onDone }: { p: PlanLecture; onDone: () => void }) {
  const toast = useToast();
  const agir = async (action: string) => {
    try {
      await api(`/console/spiritualite/plans/${p.id}/pastoral/`, { method: "POST", body: { action } });
      toast.success({ soumettre: "Enseignements soumis à la validation pastorale.", valider: "Enseignements validés.", renvoyer: "Renvoyé en rédaction." }[action] ?? "");
      onDone();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border p-3 text-sm">
      {statutBadge(p)}
      <span className="flex-1 text-muted">
        {p.statut_pastoral === "valide" ? `Validé par ${p.valide_par ?? "—"}` : p.statut_pastoral === "en_validation" ? `Soumis par ${p.soumis_par ?? "—"}` : "Méditations, prières, questions et applications ne sont visibles des fidèles qu'après validation pastorale (par une autre personne)."}
      </span>
      {p.droits.update && p.statut_pastoral === "brouillon" && <Button size="sm" onClick={() => agir("soumettre")}>Soumettre à la validation</Button>}
      {p.droits.valider && p.statut_pastoral === "en_validation" && <>
        <Button size="sm" onClick={() => agir("valider")}>Valider</Button>
        <Button size="sm" variant="outline" onClick={() => agir("renvoyer")}>Renvoyer</Button>
      </>}
    </div>
  );
}

function Statistiques({ id }: { id: number }) {
  const q = useQuery({ queryKey: ["plan-stats", id], queryFn: () => api<Stats>(`/console/spiritualite/plans/${id}/statistiques/`) });
  if (!q.data) return <Skeleton className="h-16" />;
  const s = q.data;
  return (
    <div className="space-y-2 text-sm">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {([["Inscrits", s.inscrits], ["Actifs (7 jours)", s.actifs_7_jours], ["Terminés", s.termines], ["Groupes", s.groupes], ["Messages", s.messages]] as const).map(([l, n]) => (
          <div key={l} className="rounded-lg bg-surface-muted p-2"><p className="text-xs text-subtle">{l}</p><p className="text-lg font-semibold">{n}</p></div>
        ))}
      </div>
      <p className="text-xs text-subtle">Indicateurs agrégés : aucune progression, note ni discussion individuelle n'est visible ici.</p>
    </div>
  );
}

function Detail({ id, onClose }: { id: number; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["plan", id], queryFn: () => api<PlanLecture>(`/console/spiritualite/plans/${id}/`) });
  const [page, setPage] = useState(0);
  const p = q.data;
  const rafraichir = () => { qc.invalidateQueries({ queryKey: ["plan", id] }); qc.invalidateQueries({ queryKey: ["plans"] }); };
  const enregistrer = async (numero: number, champs: Partial<Record<Champ, string>>) => {
    try {
      await api(`/console/spiritualite/plans/${id}/jours/${numero}/`, { method: "PATCH", body: champs });
      toast.success(`Jour ${numero} enregistré.`);
      rafraichir();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const publier = async (v: boolean) => {
    await api(`/console/spiritualite/plans/${id}/`, { method: "PATCH", body: { publie: v } });
    rafraichir();
  };
  const PAR_PAGE = 20;
  const programme = p?.programme ?? [];
  const pages = Math.ceil(programme.length / PAR_PAGE);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-4xl" title={p?.titre ?? "Plan de lecture"}
      description={p ? `${p.jours} jours · ${p.inscrits} inscrit(s) · ${p.version}${p.eglise ? ` · ${p.eglise.name}` : " · national"}${p.modele ? " · catalogue officiel" : ""}` : undefined}>
      {q.isPending ? <Skeleton className="h-40" /> : q.isError ? <ErrorState message={q.error.message} /> : p && (
        <div className="space-y-5">
          {p.droits.update && <span className="flex items-center gap-2 text-sm"><Switch checked={p.publie} onChange={publier} label="Publié" /> Publié{p.publication_le && ` (visible à partir du ${new Date(p.publication_le).toLocaleString("fr-FR")})`}</span>}
          <section aria-label="Paramètres"><h3 className="mb-2 text-sm font-semibold">Ciblage et programmation</h3><Parametres key={p.id + String(p.publication_le) + p.categorie} p={p} onSaved={rafraichir} /></section>
          <section aria-label="Validation pastorale"><h3 className="mb-2 text-sm font-semibold">Validation pastorale</h3><Validation p={p} onDone={rafraichir} /></section>
          <section aria-label="Statistiques"><h3 className="mb-2 text-sm font-semibold">Statistiques</h3><Statistiques id={p.id} /></section>
          <section aria-label="Programme">
            <h3 className="mb-2 text-sm font-semibold">Programme ({programme.length} jours)</h3>
            <ol className="space-y-3">
              {programme.slice(page * PAR_PAGE, (page + 1) * PAR_PAGE).map((j) => (
                <JourneeLecture key={j.numero + j.meditation + j.titre} j={j} editable={p.droits.update} onSave={(c) => enregistrer(j.numero, c)} />
              ))}
            </ol>
            {pages > 1 && (
              <div className="mt-3 flex items-center justify-between text-sm">
                <Button size="sm" variant="outline" disabled={page === 0} onClick={() => setPage(page - 1)}>Jours précédents</Button>
                <span className="text-muted">Jours {page * PAR_PAGE + 1}–{Math.min((page + 1) * PAR_PAGE, programme.length)}</span>
                <Button size="sm" variant="outline" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Jours suivants</Button>
              </div>
            )}
          </section>
        </div>
      )}
    </Dialog>
  );
}

function Catalogue({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["plans-catalogue"], queryFn: () => api<{ code: string; titre: string; categorie: string; importe: boolean }[]>("/console/spiritualite/plans/catalogue/") });
  const [envoi, setEnvoi] = useState(false);
  const importer = async () => {
    setEnvoi(true);
    try {
      const r = await api<{ rapport: string[] }>("/console/spiritualite/plans/catalogue/", { method: "POST" });
      toast.success(`Catalogue importé (${r.rapport.join(" ")}). Rien n'est publié automatiquement.`);
      qc.invalidateQueries({ queryKey: ["plans"] });
      qc.invalidateQueries({ queryKey: ["plans-catalogue"] });
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setEnvoi(false);
    }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-2xl" title="Catalogue officiel des plans"
      description="Plans complets construits sur la structure de la Bible (aucune journée vide). Import idempotent, non publié ; les enseignements sont à rédiger puis à faire valider."
      footer={<><Button variant="outline" onClick={onClose}>Fermer</Button><Button onClick={importer} disabled={envoi}>Importer / mettre à jour</Button></>}>
      {q.isPending ? <Skeleton className="h-40" /> : (
        <ul className="divide-y divide-border text-sm">
          {(q.data ?? []).map((x) => (
            <li key={x.code} className="flex items-center gap-3 py-2">
              <span className="flex-1">{x.titre} <span className="text-xs text-subtle">· {CATEGORIES[x.categorie] ?? x.categorie}</span></span>
              <Badge className={cn(!x.importe && "bg-surface-muted text-muted")}>{x.importe ? "Importé" : "À importer"}</Badge>
            </li>
          ))}
        </ul>
      )}
    </Dialog>
  );
}

export function PlansPage() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["plans"], queryFn: () => api<Liste>("/console/spiritualite/plans/?page_size=100") });
  const [creation, setCreation] = useState(false);
  const [catalogue, setCatalogue] = useState(false);
  const [ouvert, setOuvert] = useState<number | null>(null);
  const [suppression, setSuppression] = useState<PlanLecture | null>(null);
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><BookOpen className="size-5 text-primary" /> Plans de lecture</h1>
          <p className="text-sm text-muted">Parcours de lecture biblique proposés aux fidèles (rappel quotidien, suivi personnel privé : seul le nombre d'inscrits est visible ici).</p>
        </div>
        <div className="flex gap-2">
          {q.data?.droits.national && <Button variant="outline" onClick={() => setCatalogue(true)}><Library /> Catalogue officiel</Button>}
          {q.data?.droits.create && <Button onClick={() => setCreation(true)}><Plus /> Nouveau plan</Button>}
        </div>
      </div>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-24" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.results.length ? (
          <ul className="divide-y divide-border">
            {q.data.results.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setOuvert(p.id)}>
                  <span className="block font-medium text-foreground">{p.titre}</span>
                  <span className="block text-xs text-subtle">{CATEGORIES[p.categorie] ?? p.categorie} · {p.jours} jours · {p.inscrits} inscrit(s) · {p.eglise?.name ?? "National"}{p.campagne ? " · campagne" : ""}</span>
                </button>
                {p.statut_pastoral !== "aucun" && statutBadge(p)}
                <Badge className={cn(!p.publie && "bg-surface-muted text-muted")}>{p.publie ? (p.publication_le && new Date(p.publication_le) > new Date() ? "Programmé" : "Publié") : "Brouillon"}</Badge>
                {p.droits.delete && <Button variant="ghost" size="icon" aria-label={`Supprimer ${p.titre}`} onClick={() => setSuppression(p)}><Trash2 /></Button>}
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucun plan de lecture">Créez un plan à partir des livres de la Bible (ex. les Évangiles en 30 jours).</EmptyState>}
      </Card>
      {creation && q.data && <Creation national={q.data.droits.national} onClose={() => setCreation(false)} />}
      {ouvert !== null && <Detail id={ouvert} onClose={() => setOuvert(null)} />}
      {catalogue && <Catalogue onClose={() => setCatalogue(false)} />}
      <ConfirmDialog open={!!suppression} onOpenChange={(o) => !o && setSuppression(null)} title="Supprimer ce plan ?" danger confirmLabel="Supprimer"
        message={`« ${suppression?.titre} » et la progression de ses ${suppression?.inscrits ?? 0} inscrit(s) seront supprimés.`}
        onConfirm={async () => { await api(`/console/spiritualite/plans/${suppression!.id}/`, { method: "DELETE" }); await qc.invalidateQueries({ queryKey: ["plans"] }); }} />
    </div>
  );
}

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { BellRing, BookOpen, Copy, Download, FileUp, Link2, Mail, RefreshCw, Save, Search, Send, Settings2, Sparkles, UserCheck, UserPlus, Users, X, XCircle } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { DataTable, type Page } from "@/components/data/DataTable";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Field, Switch, Textarea } from "@/components/ui/field";
import { Badge, Card, CardHeader, CardTitle, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, apiForm, ApiError } from "@/lib/api";
import { cn, depuisSaisieLocale, formatDateTime, versSaisieLocale } from "@/lib/utils";

export type Cible = { type: "individu" | "groupe" | "departement" | "assemblee" | "communaute" | "externe"; id: number | null; libelle: string };
type Verset = { reference: string; texte: string; cle?: string; source?: string; motif?: string };
type Compteurs = { invites: number; en_attente: number; acceptee: number; peut_etre: number; declinee: number; presents: number; inscrits?: number };
type Kpis = {
  invites: number; a_envoyer: number; acceptes: number; peut_etre: number; declines: number; sans_reponse: number; annulees: number;
  inscrits: number; presents: number; vues: number; taux_reponse: number | null; taux_mobilisation: number | null; taux_participation: number | null;
  membres: Compteurs; externes: Compteurs;
  envois: { push: { envoyes: number; echecs: number; prevus: number }; email: { envoyes: number; echecs: number; prevus: number } };
};
type Campagne = {
  existe: boolean; statut: "brouillon" | "validee" | "envoyee" | "annulee"; acces: "public" | "invitation"; envoi: "publication" | "immediat" | "programme";
  envoi_le: string | null; organisateur: string; organisateur_defaut: string; modele: number | null; titre: string; message: string; exhortation_ia: boolean;
  versets: Verset[]; partage_autorise: boolean; relances_sans_reponse: number[] | null; rappels_acceptes: number[] | null; relances_peut_etre: number[] | null;
  remerciement: boolean | null; message_remerciement: string; lien_medias: string; valide_le: string | null; envoyee_le: string | null; annulee_le: string | null;
  cibles: Cible[]; generaux: { relances_sans_reponse: number[]; rappels_acceptes: number[]; relances_peut_etre: number[]; remerciement: boolean };
  apercu_notification: { titre: string; message: string }; valeurs?: Record<string, string>; evenement_public: boolean; droits: { gerer: boolean; exporter: boolean }; kpis: Kpis | null;
};
type Apercu = {
  total: number; membres: number; externes: number; externes_desinscrits: number; externes_deja_membres: number; doublons: number; hors_perimetre: number;
  nouveaux: number; deja_invites: number; cibles: { type: string; libelle: string; membres: number; retenus: number; hors_perimetre: number }[];
  par_assemblee: { assemblee: string; total: number }[]; echantillon: { id: number; nom: string; assemblee: string | null }[];
};
type Ligne = {
  id: number; nom: string; type: "membre" | "externe"; assemblee: string | null; statut: string; statut_libelle: string; envoyee_le: string | null;
  vue_le: string | null; repondu_le: string | null; inscrit: boolean; present: boolean; email?: string; telephone?: string; organisation?: string; desinscrit?: boolean;
};
type Modeles = { modeles: { id: number; nom: string; categorie: string; titre: string; corps: string }[]; defauts: { id: string; nom: string; titre: string; corps: string }[]; variables: string[] };
type Resultat = { id: number | null; type: string; libelle: string; detail: string };
type Import = { lignes: number; valides: number; nb_invalides: number; invalides: { ligne: number; motif: string; valeur: string }[]; doublons: number; deja_membres: number; desinscrits: number; apercu: { prenom: string; nom: string; email: string; organisation: string; membre: boolean; desinscrit: boolean }[]; importes?: number };

const STATUTS: Record<string, [string, string]> = {
  en_attente: ["Sans réponse", "bg-surface-muted text-muted"], acceptee: ["Acceptée", "bg-emerald-100 text-emerald-900"],
  peut_etre: ["Peut-être", "bg-amber-100 text-amber-900"], declinee: ["Déclinée", "bg-red-50 text-red-800"], annulee: ["Annulée", "bg-surface-muted text-subtle"],
};
const CAMPAGNE: Record<string, string> = { brouillon: "Brouillon", validee: "Validée · envoi en attente", envoyee: "Envoyée", annulee: "Annulée" };
const TYPES: { v: Cible["type"]; l: string }[] = [
  { v: "individu", l: "Personnes" }, { v: "groupe", l: "Groupes" }, { v: "departement", l: "Départements" }, { v: "assemblee", l: "Assemblées" }, { v: "externe", l: "Externes connus" },
];
const SOURCES: Record<string, string> = { temps_fort: "Temps fort", theme_mois: "Thème du mois", theme_annee: "Thème de l'année", calendrier: "Calendrier chrétien", categorie: "Catégorie" };
const erreurDe = (e: unknown) => (e instanceof ApiError ? Object.entries(e.fields).map(([, v]) => v).join(" · ") || e.message : (e as Error).message);
const liste = (t: string) => t.split(/[,;\s]+/).filter(Boolean).map(Number).filter((n) => !Number.isNaN(n));
const cleCible = (c: Cible) => `${c.type}:${c.id ?? ""}`;
const libelleRappel = (m: number) => (m >= 1440 ? `J-${Math.round(m / 1440)}` : m >= 60 ? `H-${Math.round(m / 60)}` : `${m} min`);

function Indicateurs({ k }: { k: Kpis }) {
  const cases: [string, string | number, string?][] = [
    ["Invités", k.invites, k.a_envoyer ? `${k.a_envoyer} à envoyer` : undefined], ["Acceptés", k.acceptes], ["Peut-être", k.peut_etre], ["Déclinés", k.declines],
    ["Sans réponse", k.sans_reponse], ["Présents", k.presents, `${k.inscrits} inscrit(s)`],
    ["Mobilisation", k.taux_mobilisation === null ? "—" : `${k.taux_mobilisation} %`, `réponse ${k.taux_reponse ?? "—"} %`],
    ["Participation", k.taux_participation === null ? "—" : `${k.taux_participation} %`],
  ];
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
        {cases.map(([l, v, s]) => (
          <div key={l} className="rounded-lg border border-border p-3"><p className="text-xs text-muted">{l}</p><p className="text-xl font-semibold">{v}</p>{s && <p className="text-[11px] text-subtle">{s}</p>}</div>
        ))}
      </div>
      <p className="text-xs text-subtle">
        Membres : {k.membres.invites} invité(s), {k.membres.acceptee} accepté(s), {k.membres.presents} présent(s) · Externes : {k.externes.invites} invité(s), {k.externes.acceptee} accepté(s), {k.externes.presents} présent(s)
        · Notifications : {k.envois.push.envoyes} envoyée(s){k.envois.push.echecs ? `, ${k.envois.push.echecs} échec(s)` : ""} · E-mails : {k.envois.email.envoyes} envoyé(s){k.envois.email.echecs ? `, ${k.envois.email.echecs} échec(s)` : ""}{k.envois.email.prevus + k.envois.push.prevus ? ` · ${k.envois.email.prevus + k.envois.push.prevus} programmé(s)` : ""}
      </p>
    </div>
  );
}

function ChoixCibles({ cibles, onChange }: { cibles: Cible[]; onChange: (c: Cible[]) => void }) {
  const [type, setType] = useState<Cible["type"]>("individu");
  const [q, setQ] = useState("");
  const [d, setD] = useState("");
  useEffect(() => { const t = setTimeout(() => setD(q.trim()), 300); return () => clearTimeout(t); }, [q]);
  const besoin = type === "individu" || type === "externe" ? d.length >= 2 : true;
  const res = useQuery({ queryKey: ["destinataires", type, d], queryFn: () => api<Resultat[]>(`/console/invitations/destinataires/?type=${type}&q=${encodeURIComponent(d)}`), enabled: besoin });
  const choisis = new Set(cibles.map(cleCible));
  const communaute = cibles.some((c) => c.type === "communaute");
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {cibles.length ? cibles.map((c) => (
          <span key={cleCible(c)} className="inline-flex items-center gap-1 rounded-full bg-accent px-2.5 py-1 text-xs font-medium text-primary">
            {c.type !== "communaute" && <span className="text-subtle">{TYPES.find((t) => t.v === c.type)?.l ?? "Externe"} ·</span>} {c.libelle}
            <button type="button" aria-label={`Retirer ${c.libelle}`} onClick={() => onChange(cibles.filter((x) => cleCible(x) !== cleCible(c)))}><X className="size-3.5" /></button>
          </span>
        )) : <p className="text-sm text-muted">Aucun destinataire choisi.</p>}
      </div>
      <label className="flex items-center gap-2 text-sm"><Switch checked={communaute} label="Toute la communauté" onChange={(v) => onChange(v ? [...cibles, { type: "communaute", id: null, libelle: "Toute la communauté" }] : cibles.filter((c) => c.type !== "communaute"))} /> Toute la communauté (dans votre périmètre)</label>
      <div className="rounded-lg border border-border p-3">
        <div role="tablist" className="mb-2 flex flex-wrap gap-1">
          {TYPES.map((t) => <button key={t.v} type="button" role="tab" aria-selected={type === t.v} onClick={() => { setType(t.v); setQ(""); }} className={cn("rounded-md px-3 py-1.5 text-sm", type === t.v ? "bg-primary text-white" : "text-muted hover:bg-surface-muted")}>{t.l}</button>)}
        </div>
        <div className="relative"><Search className="absolute top-2.5 left-3 size-4 text-subtle" /><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={type === "individu" || type === "externe" ? "Nom ou e-mail (2 lettres au moins)…" : "Filtrer…"} aria-label="Rechercher des destinataires" className="pl-9" /></div>
        <ul className="mt-2 max-h-52 divide-y divide-border overflow-y-auto text-sm">
          {(res.data ?? []).map((r) => {
            const c: Cible = { type: r.type as Cible["type"], id: r.id, libelle: r.libelle };
            const pris = choisis.has(cleCible(c));
            return (
              <li key={cleCible(c)} className="flex items-center gap-2 py-1.5">
                <span className="min-w-0 flex-1 truncate">{r.libelle} <span className="text-xs text-subtle">{r.detail}</span></span>
                <Button size="sm" variant={pris ? "ghost" : "outline"} disabled={pris} aria-label={`${pris ? "Déjà ajouté" : "Ajouter"} ${r.libelle}`} onClick={() => onChange([...cibles, c])}>{pris ? "Ajouté" : "Ajouter"}</Button>
              </li>
            );
          })}
          {besoin && res.data?.length === 0 && <li className="py-2 text-xs text-subtle">Aucun résultat dans votre périmètre.</li>}
        </ul>
      </div>
    </div>
  );
}

function AjoutExternes({ id, onAjout }: { id: number; onAjout: (c: Cible[]) => void }) {
  const toast = useToast();
  const vide = { prenom: "", nom: "", email: "", telephone: "", organisation: "" };
  const [f, setF] = useState(vide);
  const [erreur, setErreur] = useState("");
  const [fichier, setFichier] = useState<File | null>(null);
  const [apercu, setApercu] = useState<Import | null>(null);
  const ajouter = async () => {
    setErreur("");
    try {
      const r = await api<{ id: number; libelle: string; desinscrit: boolean }>(`/console/evenements/${id}/invitations/externes/`, { method: "POST", body: f });
      onAjout([{ type: "externe", id: r.id, libelle: r.libelle }]);
      setF(vide);
      toast.success(r.desinscrit ? `${r.libelle} ajouté(e) (désinscrit(e) des e-mails : aucun envoi).` : `${r.libelle} ajouté(e).`);
    } catch (e) { setErreur(erreurDe(e)); }
  };
  const importer = async (confirmer: boolean) => {
    if (!fichier) return;
    setErreur("");
    const form = new FormData();
    form.append("fichier", fichier);
    if (confirmer) form.append("confirmer", "1");
    try {
      const r = await apiForm<Import & { cibles?: Cible[] }>(`/console/evenements/${id}/invitations/import/`, form);
      if (confirmer) {
        onAjout((r.cibles ?? []).filter((c) => c.type === "externe"));
        toast.success(`${r.importes} invité(s) externe(s) importé(s).`);
        setApercu(null);
        setFichier(null);
      } else setApercu(r);
    } catch (e) { setErreur(erreurDe(e)); }
  };
  const t = (k: keyof typeof f) => ({ value: f[k], onChange: (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value }) });
  return (
    <div className="space-y-3 rounded-lg bg-surface-muted p-3">
      <p className="text-sm font-medium">Invités externes (sans compte ni application) : invitation par e-mail avec lien personnel</p>
      <div className="grid gap-2 sm:grid-cols-5">
        <Input aria-label="Prénom" placeholder="Prénom" {...t("prenom")} />
        <Input aria-label="Nom" placeholder="Nom" {...t("nom")} />
        <Input aria-label="E-mail" placeholder="E-mail *" type="email" {...t("email")} />
        <Input aria-label="Téléphone" placeholder="Téléphone" {...t("telephone")} />
        <Input aria-label="Organisation" placeholder="Organisation" {...t("organisation")} />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" onClick={ajouter} disabled={!f.email.includes("@")}><UserPlus /> Ajouter</Button>
        <span className="text-xs text-subtle">ou</span>
        <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-border bg-surface px-3 py-1.5 text-sm"><FileUp className="size-4" /> {fichier ? fichier.name : "Importer un fichier CSV ou Excel"}
          <input type="file" accept=".csv,.xlsx,.txt" className="sr-only" onChange={(e) => { setFichier(e.target.files?.[0] ?? null); setApercu(null); }} />
        </label>
        {fichier && !apercu && <Button size="sm" variant="outline" onClick={() => importer(false)}>Vérifier</Button>}
        <span className="text-xs text-subtle">Colonnes : prénom, nom, email, téléphone, organisation</span>
      </div>
      {apercu && (
        <div className="rounded-lg border border-border bg-surface p-3 text-sm">
          <p>{apercu.lignes} ligne(s) : <strong>{apercu.valides} valide(s)</strong>, {apercu.nb_invalides} invalide(s), {apercu.doublons} doublon(s) retiré(s), {apercu.deja_membres} déjà membre(s) (invités dans l'application), {apercu.desinscrits} désinscrit(s).</p>
          {apercu.invalides.length > 0 && <ul className="mt-1 text-xs text-danger">{apercu.invalides.slice(0, 5).map((i) => <li key={i.ligne}>Ligne {i.ligne} : {i.motif} {i.valeur && `(${i.valeur})`}</li>)}</ul>}
          <div className="mt-2 flex gap-2"><Button size="sm" onClick={() => importer(true)} disabled={!apercu.valides}>Importer {apercu.valides} invité(s)</Button><Button size="sm" variant="ghost" onClick={() => setApercu(null)}>Annuler</Button></div>
        </div>
      )}
      {erreur && <p role="alert" className="text-sm text-danger">{erreur}</p>}
    </div>
  );
}

function Suivi({ id, droits, onChange }: { id: number; droits: Campagne["droits"]; onChange: () => void }) {
  const toast = useToast();
  const [statut, setStatut] = useState("");
  const [type, setType] = useState("");
  const [present, setPresent] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [selection, setSelection] = useState<number[]>([]);
  const [lien, setLien] = useState<{ nom: string; url: string } | null>(null);
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  if (statut) params.set("statut", statut);
  if (type) params.set("type", type);
  if (present) params.set("present", present);
  if (q.trim().length >= 2) params.set("q", q.trim());
  const res = useQuery({ queryKey: ["invitations-liste", id, params.toString()], queryFn: () => api<Page<Ligne>>(`/console/evenements/${id}/invitations/liste/?${params}`), placeholderData: keepPreviousData });
  const action = async (l: Ligne, a: "lien" | "revoquer" | "presence" | "annuler") => {
    try {
      const r = await api<{ lien?: string; deja?: boolean }>(`/console/evenements/${id}/invitations/${l.id}/`, { method: "POST", body: { action: a } });
      if (a === "lien" || (a === "revoquer" && r.lien)) setLien({ nom: l.nom, url: r.lien! });
      if (a === "revoquer") toast.success("Nouveau lien créé : l'ancien lien et l'ancien pass ne fonctionnent plus.");
      if (a === "presence") toast.success(r.deja ? `${l.nom} était déjà pointé(e).` : `Présence de ${l.nom} enregistrée.`);
      if (a === "annuler") toast.success(`Invitation de ${l.nom} annulée.`);
      res.refetch();
      onChange();
    } catch (e) { toast.error(erreurDe(e)); }
  };
  const relancer = async (statuts: string[], ids?: number[]) => {
    try {
      const r = await api<{ relances: number }>(`/console/evenements/${id}/invitations/relancer/`, { method: "POST", body: { statuts, ids } });
      toast.success(r.relances ? `${r.relances} relance(s) programmée(s) (plages silencieuses et fréquence maximale respectées).` : "Aucune relance : déjà relancé(s) dans les 12 dernières heures ou réponse donnée.");
      setSelection([]);
      onChange();
    } catch (e) { toast.error(erreurDe(e)); }
  };
  const colonnes = useMemo<ColumnDef<Ligne, unknown>[]>(() => [
    ...(droits.gerer ? [{ id: "sel", header: () => <span className="sr-only">Sélection</span>, cell: ({ row }: { row: { original: Ligne } }) => (
      <input type="checkbox" aria-label={`Sélectionner ${row.original.nom}`} checked={selection.includes(row.original.id)} onChange={(e) => setSelection(e.target.checked ? [...selection, row.original.id] : selection.filter((x) => x !== row.original.id))} />
    ) } as ColumnDef<Ligne, unknown>] : []),
    { id: "nom", header: "Invité", cell: ({ row: { original: l } }) => (
      <span className="block min-w-0">
        <span className="font-medium text-foreground">{l.nom}</span> {l.type === "externe" && <Badge className="ml-1">Externe</Badge>} {l.desinscrit && <Badge className="ml-1 bg-red-50 text-red-800">Désinscrit</Badge>}
        <span className="block text-xs text-subtle">{[l.assemblee, l.organisation, l.email, l.telephone].filter(Boolean).join(" · ")}</span>
      </span>
    ) },
    { id: "statut", header: "Réponse", cell: ({ row: { original: l } }) => <Badge className={STATUTS[l.statut]?.[1]}>{STATUTS[l.statut]?.[0] ?? l.statut_libelle}</Badge> },
    { id: "suivi", header: "Suivi", meta: { hideBelow: "md" }, cell: ({ row: { original: l } }) => (
      <span className="text-xs text-subtle">{l.envoyee_le ? `Envoyée ${formatDateTime(l.envoyee_le)}` : "Non envoyée"}{l.vue_le ? " · vue" : ""}{l.repondu_le ? ` · répondu ${formatDateTime(l.repondu_le)}` : ""}</span>
    ) },
    { id: "presence", header: "Présence", cell: ({ row: { original: l } }) => (
      <span className="text-xs">{l.present ? <Badge className="bg-emerald-100 text-emerald-900">Présent</Badge> : l.inscrit ? <span className="text-subtle">Inscrit</span> : "—"}</span>
    ) },
    { id: "actions", header: () => <span className="sr-only">Actions</span>, cell: ({ row: { original: l } }) => droits.gerer ? (
      <span className="flex justify-end gap-1">
        {l.type === "externe" && <Button size="icon" variant="ghost" aria-label={`Lien personnel de ${l.nom}`} onClick={() => action(l, "lien")}><Link2 /></Button>}
        {l.type === "externe" && <Button size="icon" variant="ghost" aria-label={`Nouveau lien pour ${l.nom}`} onClick={() => action(l, "revoquer")}><RefreshCw /></Button>}
        {!l.present && l.statut !== "annulee" && <Button size="icon" variant="ghost" aria-label={`Pointer ${l.nom}`} onClick={() => action(l, "presence")}><UserCheck /></Button>}
        {l.statut !== "annulee" && <Button size="icon" variant="ghost" aria-label={`Annuler l'invitation de ${l.nom}`} onClick={() => action(l, "annuler")}><XCircle /></Button>}
      </span>
    ) : null },
  // eslint-disable-next-line react-hooks/exhaustive-deps
  ], [droits.gerer, selection, id]);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Input value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder="Rechercher un invité…" aria-label="Rechercher un invité" className="h-9 max-w-xs" />
        <Select aria-label="Réponse" value={statut} onChange={(e) => { setStatut(e.target.value); setPage(1); }} className="h-9 w-auto"><option value="">Toutes les réponses</option>{Object.entries(STATUTS).map(([k, [l]]) => <option key={k} value={k}>{l}</option>)}</Select>
        <Select aria-label="Type d'invité" value={type} onChange={(e) => { setType(e.target.value); setPage(1); }} className="h-9 w-auto"><option value="">Membres et externes</option><option value="membre">Membres</option><option value="externe">Externes</option></Select>
        <Select aria-label="Présence" value={present} onChange={(e) => { setPresent(e.target.value); setPage(1); }} className="h-9 w-auto"><option value="">Présence : tous</option><option value="1">Présents</option><option value="0">Absents</option></Select>
        <span className="flex-1" />
        {droits.exporter && <Button size="sm" variant="outline" asChild><a href={`/api/v2/console/evenements/${id}/invitations/liste/?export=csv&${params}`} download><Download /> CSV</a></Button>}
        {droits.gerer && (selection.length
          ? <Button size="sm" onClick={() => relancer(["en_attente", "peut_etre"], selection)}><BellRing /> Relancer la sélection ({selection.length})</Button>
          : <><Button size="sm" variant="outline" onClick={() => relancer(["en_attente"])}><BellRing /> Relancer les sans-réponse</Button><Button size="sm" variant="outline" onClick={() => relancer(["peut_etre"])}>Relancer les « peut-être »</Button></>)}
      </div>
      {res.isError ? <ErrorState message={res.error.message} onRetry={() => res.refetch()} /> : (
        <DataTable columns={colonnes} page={res.data} loading={res.isFetching} ordering="" onOrdering={() => undefined} onPage={setPage} pageSize={pageSize} onPageSize={(s) => { setPageSize(s); setPage(1); }}
          empty={<EmptyState title="Aucune invitation">Les invitations apparaissent après la validation de la campagne.</EmptyState>} />
      )}
      {lien && (
        <Dialog open onOpenChange={(o) => !o && setLien(null)} title={`Lien personnel — ${lien.nom}`} description="Lien d'invitation strictement personnel (réponse, calendrier, pass). Ne le publiez pas : « Nouveau lien » le révoque.">
          <div className="flex gap-2"><Input readOnly value={lien.url} aria-label="Lien personnel" onFocus={(e) => e.target.select()} /><Button variant="outline" onClick={async () => { try { await navigator.clipboard.writeText(lien.url); toast.success("Lien copié."); } catch { toast.error("Copie impossible : sélectionnez le lien."); } }}><Copy /> Copier</Button></div>
        </Dialog>
      )}
    </div>
  );
}

function Statistiques({ id }: { id: number }) {
  const [axe, setAxe] = useState<"type" | "assemblee" | "groupe" | "departement">("type");
  const q = useQuery({ queryKey: ["invitations-stats", id], queryFn: () => api<Record<string, { libelle: string; invites: number; acceptee: number; peut_etre: number; declinee: number; en_attente: number; presents: number }[]>>(`/console/evenements/${id}/invitations/statistiques/`) });
  const lignes = q.data?.[axe] ?? [];
  return (
    <div className="space-y-2">
      <div role="tablist" className="flex flex-wrap gap-1">
        {([["type", "Membres / externes"], ["assemblee", "Par assemblée"], ["groupe", "Par groupe"], ["departement", "Par département"]] as const).map(([v, l]) => (
          <button key={v} type="button" role="tab" aria-selected={axe === v} onClick={() => setAxe(v)} className={cn("rounded-md px-3 py-1.5 text-sm", axe === v ? "bg-primary text-white" : "text-muted hover:bg-surface-muted")}>{l}</button>
        ))}
      </div>
      {!q.data ? <Skeleton className="h-24" /> : lignes.length === 0 ? <p className="text-sm text-muted">Aucune donnée pour cet axe.</p> : (
        <div className="overflow-x-auto"><table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-muted"><th className="py-1.5">Libellé</th><th>Invités</th><th>Acceptés</th><th>Peut-être</th><th>Déclinés</th><th>Sans réponse</th><th>Présents</th><th>Mobilisation</th></tr></thead>
          <tbody className="divide-y divide-border">{lignes.map((l) => (
            <tr key={l.libelle}><td className="py-1.5 font-medium">{l.libelle}</td><td>{l.invites}</td><td>{l.acceptee}</td><td>{l.peut_etre}</td><td>{l.declinee}</td><td>{l.en_attente}</td><td>{l.presents}</td><td>{l.invites ? `${Math.round((100 * l.acceptee) / l.invites)} %` : "—"}</td></tr>
          ))}</tbody>
        </table></div>
      )}
    </div>
  );
}

function Historique({ id }: { id: number }) {
  const q = useQuery({ queryKey: ["invitations-historique", id], queryFn: () => api<{
    envois: { type_libelle: string; canal_libelle: string; statut: string; n: number }[]; prochains: { type_libelle: string; canal: string; n: number; premier: string }[];
    echecs: { date: string; type: string; canal: string; motif: string; destinataire: string }[]; journal: { date: string; action: string; auteur: string }[];
  }>(`/console/evenements/${id}/invitations/historique/`) });
  if (!q.data) return <Skeleton className="h-24" />;
  const STAT: Record<string, string> = { envoye: "envoyé(s)", prevu: "programmé(s)", ignore: "non envoyé(s)", echec: "échec(s)" };
  return (
    <div className="grid gap-4 text-sm lg:grid-cols-2">
      <div><h4 className="mb-1 font-semibold">Envois</h4><ul className="space-y-0.5 text-muted">{q.data.envois.map((e, i) => <li key={i}>{e.type_libelle} · {e.canal_libelle} : {e.n} {STAT[e.statut] ?? e.statut}</li>)}{!q.data.envois.length && <li>Aucun envoi.</li>}</ul>
        {q.data.prochains.length > 0 && <><h4 className="mt-3 mb-1 font-semibold">Prochains envois</h4><ul className="space-y-0.5 text-muted">{q.data.prochains.map((p, i) => <li key={i}>{p.type_libelle} ({p.canal}) : {p.n} à partir du {formatDateTime(p.premier)}</li>)}</ul></>}
      </div>
      <div><h4 className="mb-1 font-semibold">Journal</h4><ul className="space-y-0.5 text-muted">{q.data.journal.map((j, i) => <li key={i}>{formatDateTime(j.date)} — {j.action}{j.auteur ? ` (${j.auteur})` : ""}</li>)}</ul>
        {q.data.echecs.length > 0 && <><h4 className="mt-3 mb-1 font-semibold text-danger">Échecs</h4><ul className="space-y-0.5 text-xs text-danger">{q.data.echecs.map((e, i) => <li key={i}>{formatDateTime(e.date)} · {e.destinataire} · {e.type} ({e.canal}) : {e.motif}</li>)}</ul></>}
      </div>
    </div>
  );
}

export function ParametresMobilisation({ onClose }: { onClose: () => void }) {
  const toast = useToast();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["invitations-parametres"], queryFn: () => api<{ relances_sans_reponse: number[]; rappels_acceptes: number[]; relances_peut_etre: number[]; remerciement: boolean; delai_remerciement_h: number; silence_debut: string; silence_fin: string; max_par_jour: number; modifiable: boolean }>("/console/invitations/parametres/") });
  const [f, setF] = useState<Record<string, string | boolean>>({});
  useEffect(() => {
    if (q.data) setF({ relances: q.data.relances_sans_reponse.join(", "), rappels: q.data.rappels_acceptes.join(", "), peut_etre: q.data.relances_peut_etre.join(", "), remerciement: q.data.remerciement, delai: String(q.data.delai_remerciement_h), debut: q.data.silence_debut, fin: q.data.silence_fin, max: String(q.data.max_par_jour) });
  }, [q.data]);
  const enregistrer = async () => {
    try {
      await api("/console/invitations/parametres/", { method: "PUT", body: { relances_sans_reponse: liste(String(f.relances)), rappels_acceptes: liste(String(f.rappels)), relances_peut_etre: liste(String(f.peut_etre)), remerciement: f.remerciement, delai_remerciement_h: Number(f.delai), silence_debut: f.debut, silence_fin: f.fin, max_par_jour: Number(f.max) } });
      qc.invalidateQueries({ queryKey: ["invitations-parametres"] });
      toast.success("Paramètres de mobilisation enregistrés.");
      onClose();
    } catch (e) { toast.error(erreurDe(e)); }
  };
  const t = (k: string) => ({ value: String(f[k] ?? ""), onChange: (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value }) });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Paramètres généraux de mobilisation" description="Valeurs par défaut de toutes les campagnes (chaque événement peut les surcharger). Respect des plages silencieuses et de la fréquence maximale pour les relances et rappels."
      footer={q.data?.modifiable ? <><Button variant="outline" onClick={onClose}>Annuler</Button><Button onClick={enregistrer}><Save /> Enregistrer</Button></> : <Button variant="outline" onClick={onClose}>Fermer</Button>}>
      {!q.data ? <Skeleton className="h-40" /> : (
        <fieldset disabled={!q.data.modifiable} className="grid gap-3 sm:grid-cols-2">
          <Field label="Relances sans réponse (jours après l'envoi)">{(p) => <Input {...p} {...t("relances")} />}</Field>
          <Field label="Rappels après acceptation (minutes avant)" hint="10080 = J-7, 1440 = J-1, 180 = H-3">{(p) => <Input {...p} {...t("rappels")} />}</Field>
          <Field label="Relance « peut-être » (jours après)">{(p) => <Input {...p} {...t("peut_etre")} />}</Field>
          <Field label="Rappels maximum par personne et par jour">{(p) => <Input {...p} type="number" min={1} max={10} {...t("max")} />}</Field>
          <Field label="Plage silencieuse : début">{(p) => <Input {...p} type="time" {...t("debut")} />}</Field>
          <Field label="Plage silencieuse : fin">{(p) => <Input {...p} type="time" {...t("fin")} />}</Field>
          <label className="flex items-center gap-2 text-sm"><Switch checked={Boolean(f.remerciement)} label="Remerciement" onChange={(v) => setF({ ...f, remerciement: v })} /> Remerciement après l'événement</label>
          <Field label="Remerciement (heures après la fin)">{(p) => <Input {...p} type="number" min={0} max={72} {...t("delai")} />}</Field>
          {!q.data.modifiable && <p className="text-xs text-subtle sm:col-span-2">Paramétrage national : consultation seule.</p>}
        </fieldset>
      )}
    </Dialog>
  );
}

function ModelesMessages({ onClose, onChoisir }: { onClose: () => void; onChoisir: (m: { titre: string; corps: string; id?: number }) => void }) {
  const toast = useToast();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["invitations-modeles"], queryFn: () => api<Modeles>("/console/invitations/modeles/") });
  const [f, setF] = useState({ nom: "", titre: "Invitation · {evenement}", corps: "", categorie: "autre" });
  const creer = async () => {
    try {
      await api("/console/invitations/modeles/", { method: "POST", body: f });
      qc.invalidateQueries({ queryKey: ["invitations-modeles"] });
      setF({ nom: "", titre: "Invitation · {evenement}", corps: "", categorie: "autre" });
      toast.success("Modèle enregistré.");
    } catch (e) { toast.error(erreurDe(e)); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-3xl" title="Modèles de messages" description={`Variables : ${q.data?.variables.map((v) => `{${v}}`).join(", ") ?? ""}`}>
      {!q.data ? <Skeleton className="h-40" /> : (
        <div className="space-y-4">
          <ul className="max-h-72 divide-y divide-border overflow-y-auto rounded-lg border border-border text-sm">
            {[...q.data.modeles.map((m) => ({ ...m, defaut: false })), ...q.data.defauts.map((d) => ({ ...d, defaut: true }))].map((m) => (
              <li key={String(m.id)} className="flex items-start gap-3 p-3">
                <span className="min-w-0 flex-1"><span className="font-medium">{m.nom}</span> {m.defaut && <Badge>Proposé</Badge>}<span className="block text-xs text-subtle">{m.titre}</span><span className="block whitespace-pre-line text-xs text-muted">{m.corps}</span></span>
                <Button size="sm" variant="outline" onClick={() => { onChoisir({ titre: m.titre, corps: m.corps, id: typeof m.id === "number" ? m.id : undefined }); onClose(); }}>Utiliser</Button>
                {!m.defaut && <Button size="icon" variant="ghost" aria-label={`Retirer ${m.nom}`} onClick={async () => { try { await api(`/console/invitations/modeles/${m.id}/`, { method: "DELETE" }); qc.invalidateQueries({ queryKey: ["invitations-modeles"] }); } catch (e) { toast.error(erreurDe(e)); } }}><X /></Button>}
              </li>
            ))}
          </ul>
          <div className="grid gap-2 rounded-lg bg-surface-muted p-3 sm:grid-cols-2">
            <Input aria-label="Nom du modèle" placeholder="Nom du modèle" value={f.nom} onChange={(e) => setF({ ...f, nom: e.target.value })} />
            <Input aria-label="Titre de la notification" placeholder="Titre" value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} />
            <Textarea aria-label="Message du modèle" rows={3} placeholder="Message (variables entre accolades)" value={f.corps} onChange={(e) => setF({ ...f, corps: e.target.value })} className="sm:col-span-2" />
            <div className="sm:col-span-2"><Button size="sm" onClick={creer} disabled={!f.nom.trim() || !f.corps.trim()}>Enregistrer le modèle (national ou de votre assemblée selon vos droits)</Button></div>
          </div>
        </div>
      )}
    </Dialog>
  );
}

export function InvitationsPanel({ id }: { id: number }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["invitations", id], queryFn: () => api<Campagne>(`/console/evenements/${id}/invitations/`) });
  const [f, setF] = useState<Campagne | null>(null);
  const [rappels, setRappels] = useState({ relances: "", rappels: "", peut_etre: "", perso: false });
  const [apercu, setApercu] = useState<Apercu | null>(null);
  const [confirmer, setConfirmer] = useState(false);
  const [annuler, setAnnuler] = useState(false);
  const [ia, setIa] = useState(false);
  const [modeles, setModeles] = useState(false);
  const [parametres, setParametres] = useState(false);
  const [onglet, setOnglet] = useState<"preparer" | "suivi" | "stats" | "historique">("preparer");
  const [manuel, setManuel] = useState("");
  const versets = useQuery({ queryKey: ["invitations-versets", id], queryFn: () => api<{ propositions: Verset[] }>(`/console/evenements/${id}/invitations/versets/`), enabled: onglet === "preparer" });
  const initialiser = (c: Campagne) => {
    setF(c);
    setRappels({ relances: (c.relances_sans_reponse ?? c.generaux.relances_sans_reponse).join(", "), rappels: (c.rappels_acceptes ?? c.generaux.rappels_acceptes).join(", "), peut_etre: (c.relances_peut_etre ?? c.generaux.relances_peut_etre).join(", "), perso: c.relances_sans_reponse !== null || c.rappels_acceptes !== null || c.relances_peut_etre !== null });
  };
  // Le formulaire n'est initialisé qu'une fois : un rechargement en arrière-plan (focus, compteurs) n'écrase
  // jamais une saisie en cours ; nos propres enregistrements le réinitialisent explicitement.
  useEffect(() => {
    if (!q.data || f) return;
    initialiser(q.data);
    if (q.data.statut !== "brouillon" && q.data.kpis && q.data.kpis.invites > 0) setOnglet("suivi");
  }, [q.data]); // eslint-disable-line react-hooks/exhaustive-deps
  if (q.isError) return <Card><CardHeader><CardTitle>Invitations et mobilisation</CardTitle></CardHeader><div className="px-5 pb-5"><ErrorState message={q.error.message} onRetry={() => q.refetch()} /></div></Card>;
  if (!q.data || !f) return <Card><Skeleton className="m-5 h-48" /></Card>;
  const c = q.data;
  const gerer = c.droits.gerer && c.statut !== "annulee";
  const rafraichir = () => { qc.invalidateQueries({ queryKey: ["invitations", id] }); qc.invalidateQueries({ queryKey: ["invitations-liste", id] }); qc.invalidateQueries({ queryKey: ["invitations-stats", id] }); qc.invalidateQueries({ queryKey: ["invitations-historique", id] }); };
  const corps = () => ({
    acces: f.acces, envoi: f.envoi, envoi_le: f.envoi === "programme" && f.envoi_le ? f.envoi_le : null, organisateur: f.organisateur, modele: f.modele, titre: f.titre,
    message: f.message, exhortation_ia: f.exhortation_ia, versets: f.versets.map((v) => v.reference), partage_autorise: f.partage_autorise,
    relances_sans_reponse: rappels.perso ? liste(rappels.relances) : null, rappels_acceptes: rappels.perso ? liste(rappels.rappels) : null,
    relances_peut_etre: rappels.perso ? liste(rappels.peut_etre) : null, remerciement: f.remerciement, message_remerciement: f.message_remerciement,
    lien_medias: f.lien_medias, cibles: f.cibles.map((x) => ({ type: x.type, id: x.id })),
  });
  const enregistrer = async (silencieux = false) => {
    try {
      const r = await api<Campagne>(`/console/evenements/${id}/invitations/`, { method: "PUT", body: corps() });
      qc.setQueryData(["invitations", id], r);
      initialiser(r);
      if (!silencieux) toast.success("Campagne enregistrée.");
      return true;
    } catch (e) { toast.error(erreurDe(e)); return false; }
  };
  const verifier = async () => {
    try { setApercu(await api<Apercu>(`/console/evenements/${id}/invitations/apercu/`, { method: "POST", body: { cibles: f.cibles.map((x) => ({ type: x.type, id: x.id })) } })); }
    catch (e) { toast.error(erreurDe(e)); }
  };
  const valider = async () => {
    if (!(await enregistrer(true))) return;
    try {
      const r = await api<Campagne & { nouvelles: number }>(`/console/evenements/${id}/invitations/valider/`, { method: "POST" });
      qc.setQueryData(["invitations", id], r);
      initialiser(r);
      toast.success(`${r.nouvelles} nouvelle(s) invitation(s) ${r.envoi === "programme" ? "programmée(s)" : r.envoi === "publication" && !r.evenement_public ? "en attente de la publication de l'événement" : "en cours d'envoi"}.`);
      rafraichir();
      setOnglet("suivi");
    } catch (e) { toast.error(erreurDe(e)); }
  };
  const proposerIa = async () => {
    setIa(true);
    try {
      await enregistrer(true);
      const r = await api<{ proposition: string }>(`/console/evenements/${id}/invitations/exhortation/`, { method: "POST" });
      setF((x) => x && { ...x, message: r.proposition, exhortation_ia: true });
      toast.success("Proposition de l'IA insérée : relisez-la et adaptez-la avant de valider.");
    } catch (e) { toast.error(erreurDe(e)); } finally { setIa(false); }
  };
  const basculerVerset = (v: Verset) => {
    const pris = f.versets.some((x) => x.reference === v.reference);
    if (!pris && f.versets.length >= 2) { toast.error("Deux passages au maximum."); return; }
    setF({ ...f, versets: pris ? f.versets.filter((x) => x.reference !== v.reference) : [...f.versets, v] });
  };
  const exemples: Record<string, string> = { ...c.valeurs, prenom: "Awa", nom: "Awa", organisateur: f.organisateur || c.organisateur_defaut };
  const exemple = (t: string) => t.replace(/\{(prenom|nom|evenement|date|heure|lieu|assemblee|organisateur)\}/g, (_, cle: string) => exemples[cle] ?? "…");

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center gap-2">
        <CardTitle className="flex flex-1 items-center gap-2"><Send className="size-4 text-primary" /> Invitations et mobilisation</CardTitle>
        <Badge className={c.statut === "envoyee" ? "bg-emerald-100 text-emerald-900" : c.statut === "annulee" ? "bg-red-50 text-red-800" : undefined}>{CAMPAGNE[c.statut]}</Badge>
        <Badge>{c.acces === "invitation" ? "Sur invitation" : "Événement ouvert"}</Badge>
        <Button size="sm" variant="ghost" onClick={() => setParametres(true)}><Settings2 /> Paramètres généraux</Button>
      </CardHeader>
      <div className="space-y-4 px-5 pb-5">
        {c.kpis && c.kpis.invites + c.kpis.a_envoyer > 0 && <Indicateurs k={c.kpis} />}
        <div role="tablist" className="flex flex-wrap gap-1 border-b border-border pb-2">
          {([["preparer", "Préparer et envoyer"], ["suivi", "Suivi des invités"], ["stats", "Statistiques"], ["historique", "Historique"]] as const).map(([v, l]) => (
            <button key={v} type="button" role="tab" aria-selected={onglet === v} onClick={() => setOnglet(v)} className={cn("rounded-md px-3 py-1.5 text-sm", onglet === v ? "bg-primary text-white" : "text-muted hover:bg-surface-muted")}>{l}</button>
          ))}
        </div>

        {onglet === "preparer" && (
          <fieldset disabled={!gerer} className="space-y-5">
            <section className="space-y-2">
              <h3 className="flex items-center gap-2 text-sm font-semibold"><Users className="size-4" /> 1. Destinataires</h3>
              <div className="flex flex-wrap gap-4 text-sm">
                <label className="flex items-center gap-2"><input type="radio" name="acces" checked={f.acces === "public"} onChange={() => setF({ ...f, acces: "public" })} /> Événement ouvert (les invités sont en plus)</label>
                <label className="flex items-center gap-2"><input type="radio" name="acces" checked={f.acces === "invitation"} onChange={() => setF({ ...f, acces: "invitation" })} /> Sur invitation uniquement</label>
              </div>
              {f.acces === "invitation" && c.evenement_public && <p role="alert" className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">Cet événement est publié sur le portail : retirez la publication avant de le réserver aux invités.</p>}
              <ChoixCibles cibles={f.cibles} onChange={(x) => { setF({ ...f, cibles: x }); setApercu(null); }} />
              <AjoutExternes id={id} onAjout={(x) => { setF((p) => p && { ...p, cibles: [...p.cibles, ...x.filter((n) => !p.cibles.some((o) => cleCible(o) === cleCible(n)))] }); setApercu(null); }} />
              <div className="flex flex-wrap items-center gap-2"><Button size="sm" variant="outline" onClick={verifier} disabled={!f.cibles.length}><Search /> Aperçu des destinataires</Button>
                {apercu && <span className="text-sm"><strong>{apercu.total}</strong> destinataire(s) : {apercu.membres} membre(s) (application), {apercu.externes} externe(s) (e-mail){apercu.doublons ? ` · ${apercu.doublons} doublon(s) retiré(s)` : ""}{apercu.hors_perimetre ? ` · ${apercu.hors_perimetre} hors de votre périmètre exclu(s)` : ""}{apercu.deja_invites ? ` · ${apercu.deja_invites} déjà invité(s)` : ""}{apercu.externes_deja_membres ? ` · ${apercu.externes_deja_membres} externe(s) déjà membre(s)` : ""}{apercu.externes_desinscrits ? ` · ${apercu.externes_desinscrits} désinscrit(s) (aucun e-mail)` : ""}</span>}
              </div>
              {apercu && apercu.echantillon.length > 0 && (
                <p className="text-xs text-subtle">Par assemblée : {apercu.par_assemblee.slice(0, 6).map((p) => `${p.assemblee} (${p.total})`).join(", ")} · Exemples : {apercu.echantillon.slice(0, 8).map((e) => e.nom).join(", ")}…</p>
              )}
            </section>

            <section className="space-y-2">
              <h3 className="flex items-center gap-2 text-sm font-semibold"><Mail className="size-4" /> 2. Message</h3>
              <div className="flex flex-wrap gap-2"><Button size="sm" variant="outline" onClick={() => setModeles(true)}>Modèles de messages</Button><Button size="sm" variant="outline" onClick={proposerIa} disabled={ia}><Sparkles /> {ia ? "Proposition en cours…" : "Proposer une exhortation (IA)"}</Button></div>
              <div className="grid gap-3 lg:grid-cols-[1fr_300px]">
                <div className="space-y-2">
                  <Field label="Titre de la notification">{(p) => <Input {...p} maxLength={160} value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} />}</Field>
                  <Field label="Message / exhortation" hint="Variables : {prenom} {evenement} {date} {heure} {lieu} {assemblee} {organisateur}">{(p) => <Textarea {...p} rows={5} maxLength={2000} value={f.message} onChange={(e) => setF({ ...f, message: e.target.value, exhortation_ia: f.exhortation_ia })} />}</Field>
                  {f.exhortation_ia && <p className="text-xs text-amber-800">Exhortation proposée par l'IA : relue et validée par l'organisateur avant l'envoi.</p>}
                  <Field label="Organisateur affiché">{(p) => <Input {...p} maxLength={120} placeholder={c.organisateur_defaut} value={f.organisateur} onChange={(e) => setF({ ...f, organisateur: e.target.value })} />}</Field>
                </div>
                <div aria-label="Prévisualisation de la notification" className="rounded-2xl border border-border bg-surface-muted p-3 text-sm">
                  <p className="text-[11px] text-subtle">Aperçu (exemple pour « Awa »)</p>
                  <div className="mt-1 rounded-xl bg-surface p-3 shadow-sm">
                    <p className="font-semibold">{exemple(f.titre || "Invitation · {evenement}")}</p>
                    <p className="mt-1 whitespace-pre-line break-words text-xs text-muted">{exemple(f.message || "—")}</p>
                    {f.versets[0] && <p className="mt-2 border-l-2 border-primary pl-2 text-xs italic">« {f.versets[0].texte.slice(0, 140)} » — {f.versets[0].reference}</p>}
                    <div className="mt-2 flex gap-1 text-[11px] font-semibold text-primary"><span>ACCEPTER</span>·<span>PEUT-ÊTRE</span>·<span>DÉCLINER</span></div>
                  </div>
                </div>
              </div>
            </section>

            <section className="space-y-2">
              <h3 className="flex items-center gap-2 text-sm font-semibold"><BookOpen className="size-4" /> 3. Passage biblique (deux au plus)</h3>
              <p className="text-xs text-subtle">Propositions selon la catégorie, le thème de l'événement, le calendrier chrétien et la Vision (année / mois). Texte relu dans l'édition Louis Segond : aucun verset n'est inventé.</p>
              {versets.isPending ? <Skeleton className="h-16" /> : (
                <ul className="grid gap-2 md:grid-cols-2">
                  {[...f.versets.filter((v) => !(versets.data?.propositions ?? []).some((p) => p.reference === v.reference)), ...(versets.data?.propositions ?? [])].map((v) => {
                    const pris = f.versets.some((x) => x.reference === v.reference);
                    return (
                      <li key={v.reference}><button type="button" onClick={() => basculerVerset(v)} aria-pressed={pris} className={cn("w-full rounded-lg border p-3 text-left text-sm", pris ? "border-primary bg-accent" : "border-border hover:bg-surface-muted")}>
                        <span className="flex items-center gap-2 font-medium">{v.reference} {v.source && <Badge>{SOURCES[v.source] ?? v.source}</Badge>}</span>
                        <span className="mt-1 block text-xs text-muted">{v.texte.slice(0, 220)}</span>
                        {v.motif && <span className="mt-1 block text-[11px] text-subtle">{v.motif}</span>}
                      </button></li>
                    );
                  })}
                </ul>
              )}
              <div className="flex gap-2"><Input aria-label="Référence biblique" placeholder="Autre passage (ex. Ésaïe 60:1)" value={manuel} onChange={(e) => setManuel(e.target.value)} className="max-w-xs" /><Button size="sm" variant="outline" disabled={!manuel.trim()} onClick={() => { basculerVerset({ reference: manuel.trim(), texte: "(texte relu à l'enregistrement)" }); setManuel(""); }}>Ajouter</Button></div>
            </section>

            <section className="space-y-2">
              <h3 className="flex items-center gap-2 text-sm font-semibold"><BellRing className="size-4" /> 4. Envoi et rappels</h3>
              <div className="flex flex-wrap gap-4 text-sm">
                {([["publication", "À la publication de l'événement"], ["immediat", "Immédiat"], ["programme", "Programmé"]] as const).map(([v, l]) => <label key={v} className="flex items-center gap-2"><input type="radio" name="envoi" checked={f.envoi === v} onChange={() => setF({ ...f, envoi: v })} /> {l}</label>)}
              </div>
              {f.envoi === "programme" && <Input type="datetime-local" aria-label="Date d'envoi" value={versSaisieLocale(f.envoi_le)} onChange={(e) => setF({ ...f, envoi_le: e.target.value ? depuisSaisieLocale(e.target.value) : null })} className="max-w-xs" />}
              {f.envoi === "publication" && !c.evenement_public && <p className="text-xs text-subtle">L'envoi partira dès que l'événement sera publié sur le portail.</p>}
              <label className="flex items-center gap-2 text-sm"><Switch checked={f.partage_autorise} label="Partage" onChange={(v) => setF({ ...f, partage_autorise: v })} /> Les invités peuvent partager l'événement</label>
              <label className="flex items-center gap-2 text-sm"><Switch checked={rappels.perso} label="Rappels personnalisés" onChange={(v) => setRappels({ ...rappels, perso: v })} /> Personnaliser les relances et rappels pour cet événement</label>
              <div className="grid gap-2 sm:grid-cols-3">
                <Field label="Sans réponse : relances (jours)">{(p) => <Input {...p} disabled={!rappels.perso} value={rappels.relances} onChange={(e) => setRappels({ ...rappels, relances: e.target.value })} />}</Field>
                <Field label="Acceptée : rappels (min avant)" hint={liste(rappels.rappels).map(libelleRappel).join(", ")}>{(p) => <Input {...p} disabled={!rappels.perso} value={rappels.rappels} onChange={(e) => setRappels({ ...rappels, rappels: e.target.value })} />}</Field>
                <Field label="Peut-être : relance (jours)">{(p) => <Input {...p} disabled={!rappels.perso} value={rappels.peut_etre} onChange={(e) => setRappels({ ...rappels, peut_etre: e.target.value })} />}</Field>
              </div>
              <p className="text-xs text-subtle">Décliné : aucun rappel. Modification ou annulation de l'événement : invités prévenus et rappels reprogrammés automatiquement. Présence confirmée : rappels arrêtés.</p>
              <div className="grid gap-2 sm:grid-cols-2">
                <Field label="Message de remerciement (après l'événement)">{(p) => <Textarea {...p} rows={2} maxLength={1000} value={f.message_remerciement} onChange={(e) => setF({ ...f, message_remerciement: e.target.value })} />}</Field>
                <Field label="Lien des médias (vidéo, photos)">{(p) => <Input {...p} type="url" placeholder="https://…" value={f.lien_medias} onChange={(e) => setF({ ...f, lien_medias: e.target.value })} />}</Field>
              </div>
            </section>

            {gerer && (
              <div className="flex flex-wrap gap-2 border-t border-border pt-4">
                <Button variant="outline" onClick={() => enregistrer()}><Save /> Enregistrer le brouillon</Button>
                <Button onClick={async () => { await verifier(); setConfirmer(true); }} disabled={!f.cibles.length}><Send /> {c.statut === "brouillon" ? "Valider et envoyer" : "Inviter les nouveaux destinataires"}</Button>
                {c.existe && c.statut !== "brouillon" && <Button variant="ghost" className="text-danger" onClick={() => setAnnuler(true)}><XCircle /> Annuler la campagne</Button>}
              </div>
            )}
          </fieldset>
        )}
        {onglet === "suivi" && (c.existe ? <Suivi id={id} droits={c.droits} onChange={rafraichir} /> : <p className="text-sm text-muted">Aucune campagne pour cet événement.</p>)}
        {onglet === "stats" && (c.existe ? <Statistiques id={id} /> : <p className="text-sm text-muted">Aucune campagne pour cet événement.</p>)}
        {onglet === "historique" && (c.existe ? <Historique id={id} /> : <p className="text-sm text-muted">Aucune campagne pour cet événement.</p>)}
      </div>
      <ConfirmDialog open={confirmer} onOpenChange={setConfirmer} title="Valider la campagne ?"
        message={<>{apercu ? <><strong>{apercu.nouveaux}</strong> nouvelle(s) invitation(s) ({apercu.membres} membre(s) dans l'application, {apercu.externes} invité(s) externe(s) par e-mail).</> : "Invitations aux destinataires choisis."} Envoi : {f.envoi === "immediat" ? "immédiat" : f.envoi === "programme" ? `programmé le ${f.envoi_le ? formatDateTime(f.envoi_le) : "—"}` : "à la publication de l'événement"}. Les relances et rappels suivront les règles indiquées.</>}
        confirmLabel="Valider" onConfirm={valider} />
      <ConfirmDialog open={annuler} onOpenChange={setAnnuler} danger title="Annuler la campagne ?"
        message="Les invitations sont annulées, les rappels arrêtés et les invités déjà notifiés (hors déclinés) sont prévenus." confirmLabel="Annuler la campagne"
        onConfirm={async () => { const r = await api<Campagne & { prevenus: number }>(`/console/evenements/${id}/invitations/annuler/`, { method: "POST" }); qc.setQueryData(["invitations", id], r); initialiser(r); rafraichir(); toast.success(`Campagne annulée : ${r.prevenus} invité(s) prévenu(s).`); }} />
      {modeles && <ModelesMessages onClose={() => setModeles(false)} onChoisir={(m) => setF((x) => x && { ...x, titre: m.titre, message: m.corps, modele: m.id ?? null, exhortation_ia: false })} />}
      {parametres && <ParametresMobilisation onClose={() => setParametres(false)} />}
    </Card>
  );
}

type Pointage = { ok: boolean; message: string; nom?: string; type?: string; organisation?: string; deja?: boolean; pointe_le?: string; code?: string };

declare global {
  interface Window { BarcodeDetector?: new (o: { formats: string[] }) => { detect: (s: CanvasImageSource) => Promise<{ rawValue: string }[]> } }
}

/** Accueil : pass personnels scannés (caméra, lecteur ou saisie), présence enregistrée une seule fois. */
export function AccueilPointage({ id }: { id: number }) {
  const [saisie, setSaisie] = useState("");
  const [dernier, setDernier] = useState<Pointage | null>(null);
  const [camera, setCamera] = useState(false);
  const video = useState<{ el: HTMLVideoElement | null }>({ el: null })[0];
  const stats = useQuery({ queryKey: ["pointage", id], queryFn: () => api<{ membres: number; externes: number; derniers: { nom: string; date: string; methode: string }[] }>(`/console/evenements/${id}/pointage/`), refetchInterval: 15000 });
  const pointer = async (texte: string) => {
    if (!texte.trim()) return;
    try { setDernier(await api<Pointage>(`/console/evenements/${id}/pointage/`, { method: "POST", body: { contenu: texte.trim() } })); }
    catch (e) { setDernier({ ok: false, message: (e as Error).message }); }
    setSaisie("");
    stats.refetch();
  };
  useEffect(() => {
    if (!camera || !window.BarcodeDetector) return;
    let actif = true;
    let flux: MediaStream | null = null;
    let precedent = "";
    const detecteur = new window.BarcodeDetector({ formats: ["qr_code"] });
    navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } }).then(async (s) => {
      flux = s;
      if (!video.el) return;
      video.el.srcObject = s;
      await video.el.play();
      while (actif && video.el) {
        const codes = await detecteur.detect(video.el).catch(() => []);
        const valeur = codes[0]?.rawValue;
        if (valeur && valeur !== precedent) { precedent = valeur; await pointer(valeur); }
        await new Promise((r) => setTimeout(r, 400));
      }
    }).catch(() => setCamera(false));
    return () => { actif = false; flux?.getTracks().forEach((t) => t.stop()); };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [camera, id]);
  return (
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-2"><UserCheck className="size-4" /> Accueil : pass des invités</CardTitle>
        {stats.data && <Badge>{stats.data.membres} membre(s) · {stats.data.externes} externe(s) présents</Badge>}</CardHeader>
      <div className="space-y-3 px-5 pb-5 text-sm">
        <p className="text-muted">Scannez le pass personnel (PDF ou écran du téléphone) : la présence est enregistrée une seule fois, les rappels s'arrêtent. Le QR de l'événement reste réservé au pointage par l'invité lui-même.</p>
        <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); pointer(saisie); }}>
          <Field label="Pass (lecteur, collage ou saisie)" className="min-w-64 flex-1">{(p) => <Input {...p} autoFocus value={saisie} onChange={(e) => setSaisie(e.target.value)} placeholder="Scannez le pass…" />}</Field>
          <Button type="submit">Valider</Button>
          {typeof window !== "undefined" && window.BarcodeDetector && <Button type="button" variant="outline" onClick={() => setCamera(!camera)}>{camera ? "Arrêter la caméra" : "Caméra"}</Button>}
        </form>
        {camera && <video ref={(el) => { video.el = el; }} className="mx-auto max-h-64 rounded-lg" muted playsInline />}
        {dernier && (
          <div role="status" className={cn("rounded-lg p-4 text-base font-semibold", dernier.ok && !dernier.deja ? "bg-success/15 text-success" : dernier.ok ? "bg-amber-50 text-amber-900" : "bg-danger/10 text-danger")}>
            {dernier.message}{dernier.nom ? ` — ${dernier.nom}` : ""}{dernier.organisation ? ` (${dernier.organisation})` : ""}{dernier.type === "externe" ? " · invité externe" : dernier.type === "membre" ? " · membre" : ""}
            {dernier.deja && dernier.pointe_le && <span className="block text-sm font-normal">Premier pointage : {formatDateTime(dernier.pointe_le)}</span>}
          </div>
        )}
        {stats.data && stats.data.derniers.length > 0 && <ul className="divide-y divide-border text-xs">{stats.data.derniers.map((d, i) => <li key={i} className="flex gap-2 py-1"><span className="w-32 text-subtle">{formatDateTime(d.date)}</span><span className="flex-1">{d.nom}</span><span className="text-subtle">{d.methode}</span></li>)}</ul>}
      </div>
    </Card>
  );
}

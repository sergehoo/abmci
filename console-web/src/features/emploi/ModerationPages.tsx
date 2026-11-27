import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BadgeCheck, Briefcase, Store } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { cn, formatDate } from "@/lib/utils";

type Ref = { id: number; name: string } | null;
type Personne = { nom: string; email: string };
export type OffreModeration = {
  id: number; titre: string; organisation: string; metier: string; type_contrat_label: string; localisation: string;
  teletravail: boolean; experience_min: number; remuneration: string; date_limite: string | null; competences: string[];
  statut: string; statut_label: string; recruteur: Personne; eglise: Ref; motif_moderation: string; modere_par: string | null;
  created_at: string; candidatures: number; description?: string; droits: { manage: boolean };
  profil_recruteur?: { organisation: string; secteur: string; telephone: string; email_contact: string; entreprise: { nom: string; statut: string } | null };
};
export type FicheModeration = {
  id: number; slug: string; nom: string; type_label: string; activites: (string | { id: number; nom: string })[]; ville: string;
  statut: string; statut_label: string; motif: string; proprietaire: Personne; eglise: Ref; created_at: string; resume: string;
  description?: string; telephone?: string | null; email?: string | null; whatsapp?: string | null; site?: string | null; adresse?: string;
  photos?: { id: number; url: string }[]; prestations?: { id: number; titre: string; prix_indicatif: string }[]; droits: { manage: boolean };
};
type Liste<T> = { count: number; results: T[]; compteurs: Record<string, number> };

function Onglets({ valeurs, actif, compteurs, onChange }: { valeurs: [string, string][]; actif: string; compteurs: Record<string, number>; onChange: (v: string) => void }) {
  return (
    <div role="tablist" className="flex flex-wrap gap-1">
      {valeurs.map(([v, l]) => (
        <button key={v} type="button" role="tab" aria-selected={actif === v} onClick={() => onChange(v)}
          className={cn("rounded-md px-3 py-1.5 text-sm", actif === v ? "bg-primary text-white" : "text-muted hover:bg-surface-muted")}>
          {l} {compteurs[v] ? <span className="ml-1 text-xs opacity-80">({compteurs[v]})</span> : null}
        </button>
      ))}
    </div>
  );
}

function Decision({ titre, url, actions, cle, onClose, children }: {
  titre: string; url: string; actions: [string, string, boolean][]; cle: string; onClose: () => void; children: React.ReactNode;
}) {
  const qc = useQueryClient();
  const toast = useToast();
  const [motif, setMotif] = useState("");
  const [erreur, setErreur] = useState("");
  const agir = async (action: string) => {
    setErreur("");
    try {
      const r = await api<{ alertes_envoyees?: number }>(url, { method: "POST", body: { action, motif } });
      toast.success(r.alertes_envoyees ? `Décision enregistrée — ${r.alertes_envoyees} alerte(s) envoyée(s).` : "Décision enregistrée.");
      qc.invalidateQueries({ queryKey: [cle] });
      onClose();
    } catch (e) {
      setErreur((e as Error).message);
    }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-3xl" title={titre}
      footer={actions.length ? <>{actions.map(([a, l, danger]) => <Button key={a} variant={danger ? "outline" : undefined} className={cn(danger && "text-danger")} onClick={() => agir(a)}>{l}</Button>)}</> : undefined}>
      <div className="space-y-4 text-sm">
        {children}
        {actions.length > 0 && <Field label="Motif communiqué (obligatoire pour un refus ou une suspension)">{(p) => <Textarea {...p} rows={2} maxLength={500} value={motif} onChange={(e) => setMotif(e.target.value)} />}</Field>}
        {erreur && <p role="alert" className="text-danger">{erreur}</p>}
      </div>
    </Dialog>
  );
}

export function OffresEmploiPage() {
  const [statut, setStatut] = useState("moderation");
  const [q, setQ] = useState("");
  const [ouverte, setOuverte] = useState<number | null>(null);
  const liste = useQuery({ queryKey: ["offres-emploi", statut, q], queryFn: () => api<Liste<OffreModeration>>(`/console/emploi/offres/?statut=${statut}&q=${encodeURIComponent(q)}`) });
  const detail = useQuery({ queryKey: ["offres-emploi", "detail", ouverte], enabled: ouverte !== null, queryFn: () => api<OffreModeration>(`/console/emploi/offres/${ouverte}/`) });
  const o = detail.data;
  const actions: [string, string, boolean][] = !o?.droits.manage ? [] : o.statut === "moderation" ? [["refuser", "Refuser", true], ["publier", "Publier", false]] : o.statut === "publiee" ? [["suspendre", "Retirer l'offre", true]] : [];
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><Briefcase className="size-5 text-primary" /> Offres d'emploi</h1>
        <p className="text-sm text-muted">Modération avant publication (Alliance Emploi). Les CV et candidatures restent privés : seuls le candidat et le recruteur y accèdent.</p>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Onglets valeurs={[["moderation", "À modérer"], ["publiee", "Publiées"], ["refusee", "Refusées"], ["close", "Closes"], ["pourvue", "Pourvues"]]} actif={statut} compteurs={liste.data?.compteurs ?? {}} onChange={setStatut} />
        <Input aria-label="Rechercher une offre" placeholder="Titre, organisation, lieu…" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" />
      </div>
      <Card>
        {liste.isPending ? <Skeleton className="m-5 h-24" /> : liste.isError ? <ErrorState message={liste.error.message} onRetry={() => liste.refetch()} /> : liste.data.results.length ? (
          <ul className="divide-y divide-border">
            {liste.data.results.map((x) => (
              <li key={x.id}>
                <button type="button" onClick={() => setOuverte(x.id)} className="flex w-full flex-wrap items-center gap-3 px-5 py-3 text-left text-sm hover:bg-surface-muted">
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium text-foreground">{x.titre}</span>
                    <span className="block text-xs text-subtle">{x.organisation} · {x.type_contrat_label} · {x.localisation} · {x.eglise?.name ?? "National"}</span>
                  </span>
                  <Badge>{x.candidatures} candidature(s)</Badge>
                  <span className="text-xs text-subtle">{formatDate(x.created_at)}</span>
                </button>
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucune offre dans cette file" />}
      </Card>
      {ouverte !== null && (
        <Decision titre={o?.titre ?? "Offre"} url={`/console/emploi/offres/${ouverte}/`} actions={actions} cle="offres-emploi" onClose={() => setOuverte(null)}>
          {detail.isPending ? <Skeleton className="h-32" /> : o && (
            <>
              <p className="text-muted">{o.organisation} · {o.type_contrat_label} · {o.localisation}{o.teletravail ? " · télétravail possible" : ""} · {o.experience_min} an(s) d'expérience{o.date_limite ? ` · jusqu'au ${formatDate(o.date_limite)}` : ""}</p>
              <p className="whitespace-pre-line">{o.description}</p>
              {o.competences.length > 0 && <p className="flex flex-wrap gap-1">{o.competences.map((c) => <Badge key={c}>{c}</Badge>)}</p>}
              <p className="rounded-lg bg-surface-muted p-3 text-xs">Recruteur : {o.recruteur.nom} ({o.recruteur.email}){o.profil_recruteur ? ` — ${o.profil_recruteur.organisation}${o.profil_recruteur.secteur ? `, ${o.profil_recruteur.secteur}` : ""}${o.profil_recruteur.telephone ? `, ${o.profil_recruteur.telephone}` : ""}` : ""}{o.profil_recruteur?.entreprise ? ` · fiche annuaire : ${o.profil_recruteur.entreprise.nom} (${o.profil_recruteur.entreprise.statut})` : ""}</p>
              {o.motif_moderation && <p className="text-danger">Motif : {o.motif_moderation}</p>}
            </>
          )}
        </Decision>
      )}
    </div>
  );
}

export function AnnuaireBusinessPage() {
  const [statut, setStatut] = useState("verification");
  const [q, setQ] = useState("");
  const [ouverte, setOuverte] = useState<number | null>(null);
  const liste = useQuery({ queryKey: ["fiches-business", statut, q], queryFn: () => api<Liste<FicheModeration>>(`/console/business/fiches/?statut=${statut}&q=${encodeURIComponent(q)}`) });
  const detail = useQuery({ queryKey: ["fiches-business", "detail", ouverte], enabled: ouverte !== null, queryFn: () => api<FicheModeration>(`/console/business/fiches/${ouverte}/`) });
  const f = detail.data;
  const actions: [string, string, boolean][] = !f?.droits.manage ? [] : f.statut === "verification" ? [["refuser", "Refuser", true], ["verifier", "Vérifier et publier", false]] : f.statut === "verifiee" ? [["suspendre", "Suspendre", true]] : f.statut === "suspendue" ? [["verifier", "Rétablir", false]] : [];
  const nomActivite = (a: string | { nom: string }) => (typeof a === "string" ? a : a.nom);
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><Store className="size-5 text-primary" /> Annuaire Alliance Business</h1>
        <p className="text-sm text-muted">Vérification administrative des fiches professionnelles : seules les fiches vérifiées sont publiques.</p>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Onglets valeurs={[["verification", "À vérifier"], ["verifiee", "Vérifiées"], ["refusee", "Refusées"], ["suspendue", "Suspendues"], ["brouillon", "Brouillons"]]} actif={statut} compteurs={liste.data?.compteurs ?? {}} onChange={setStatut} />
        <Input aria-label="Rechercher une fiche" placeholder="Nom, ville, activité…" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" />
      </div>
      <Card>
        {liste.isPending ? <Skeleton className="m-5 h-24" /> : liste.isError ? <ErrorState message={liste.error.message} onRetry={() => liste.refetch()} /> : liste.data.results.length ? (
          <ul className="divide-y divide-border">
            {liste.data.results.map((x) => (
              <li key={x.id}>
                <button type="button" onClick={() => setOuverte(x.id)} className="flex w-full flex-wrap items-center gap-3 px-5 py-3 text-left text-sm hover:bg-surface-muted">
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium text-foreground">{x.nom}</span>
                    <span className="block text-xs text-subtle">{x.type_label} · {x.activites.map(nomActivite).join(", ") || "—"} · {x.ville || "ville ?"} · {x.eglise?.name ?? "National"}</span>
                  </span>
                  <span className="text-xs text-subtle">{x.proprietaire.nom}</span>
                </button>
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucune fiche dans cette file" />}
      </Card>
      {ouverte !== null && (
        <Decision titre={f?.nom ?? "Fiche"} url={`/console/business/fiches/${ouverte}/`} actions={actions} cle="fiches-business" onClose={() => setOuverte(null)}>
          {detail.isPending ? <Skeleton className="h-32" /> : f && (
            <>
              <p className="text-muted">{f.type_label} · {f.adresse || f.ville} · titulaire : {f.proprietaire.nom} ({f.proprietaire.email})</p>
              <p className="whitespace-pre-line">{f.description}</p>
              <p className="flex flex-wrap gap-1">{f.activites.map((a) => <Badge key={nomActivite(a)}>{nomActivite(a)}</Badge>)}</p>
              <p className="text-xs">Contacts : {[f.telephone, f.whatsapp && `WhatsApp ${f.whatsapp}`, f.email, f.site].filter(Boolean).join(" · ") || "—"}</p>
              {f.photos && f.photos.length > 0 && <div className="flex flex-wrap gap-2">{f.photos.map((p) => <img key={p.id} src={p.url} alt="" className="size-20 rounded object-cover" />)}</div>}
              {f.prestations && f.prestations.length > 0 && <ul className="list-disc pl-5">{f.prestations.map((s) => <li key={s.id}>{s.titre}{s.prix_indicatif ? ` — ${s.prix_indicatif}` : ""}</li>)}</ul>}
              {f.motif && <p className="text-danger">Motif : {f.motif}</p>}
            </>
          )}
        </Decision>
      )}
    </div>
  );
}

type Competence = { id: number; nom: string; categorie: string; usages: { entreprises: number; offres: number; candidats: number } };

export function CompetencesPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const [q, setQ] = useState("");
  const [nouvelle, setNouvelle] = useState({ nom: "", categorie: "" });
  const [fusion, setFusion] = useState<Competence | null>(null);
  const [cible, setCible] = useState("");
  const liste = useQuery({ queryKey: ["competences", q], queryFn: () => api<{ count: number; results: Competence[]; droits: { manage: boolean } }>(`/console/competences/?page_size=100&q=${encodeURIComponent(q)}`) });
  const creer = async () => {
    try {
      await api("/console/competences/", { method: "POST", body: nouvelle });
      setNouvelle({ nom: "", categorie: "" });
      qc.invalidateQueries({ queryKey: ["competences"] });
      toast.success("Compétence ajoutée au référentiel.");
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const fusionner = async () => {
    try {
      await api("/console/competences/", { method: "POST", body: { fusion: fusion!.id, cible: Number(cible) } });
      setFusion(null);
      qc.invalidateQueries({ queryKey: ["competences"] });
      toast.success("Doublon fusionné.");
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const manage = liste.data?.droits.manage;
  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><BadgeCheck className="size-5 text-primary" /> Compétences et activités</h1>
        <p className="text-sm text-muted">Référentiel unique partagé par les profils candidats, les offres d'emploi et l'annuaire : fusionnez les doublons plutôt que d'en créer.</p>
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <Input aria-label="Rechercher une compétence" placeholder="Rechercher…" value={q} onChange={(e) => setQ(e.target.value)} className="w-60" />
        {manage && (
          <>
            <Input aria-label="Nouvelle compétence" placeholder="Nouvelle compétence" value={nouvelle.nom} onChange={(e) => setNouvelle({ ...nouvelle, nom: e.target.value })} className="ml-auto w-52" />
            <Input aria-label="Catégorie" placeholder="Catégorie" value={nouvelle.categorie} onChange={(e) => setNouvelle({ ...nouvelle, categorie: e.target.value })} className="w-40" />
            <Button onClick={creer} disabled={!nouvelle.nom.trim()}>Ajouter</Button>
          </>
        )}
      </div>
      <Card>
        {liste.isPending ? <Skeleton className="m-5 h-24" /> : liste.isError ? <ErrorState message={liste.error.message} /> : liste.data.results.length ? (
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-subtle"><tr><th className="px-5 py-2">Libellé</th><th>Catégorie</th><th>Entreprises</th><th>Offres</th><th>Candidats</th><th /></tr></thead>
            <tbody className="divide-y divide-border">
              {liste.data.results.map((c) => (
                <tr key={c.id}>
                  <td className="px-5 py-2 font-medium">{c.nom}</td><td>{c.categorie}</td><td>{c.usages.entreprises}</td><td>{c.usages.offres}</td><td>{c.usages.candidats}</td>
                  <td className="pr-3 text-right">{manage && <Button size="sm" variant="ghost" onClick={() => { setFusion(c); setCible(""); }}>Fusionner…</Button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <EmptyState title="Aucune compétence" />}
      </Card>
      {fusion && (
        <Dialog open onOpenChange={(o) => !o && setFusion(null)} title={`Fusionner « ${fusion.nom} »`} description="Ses usages sont reportés sur la compétence conservée, puis le doublon est supprimé."
          footer={<><Button variant="outline" onClick={() => setFusion(null)}>Annuler</Button><Button onClick={fusionner} disabled={!cible}>Fusionner</Button></>}>
          <Field label="Compétence conservée">{(p) => (
            <select {...p} className="h-10 w-full rounded-md border border-border bg-surface px-2" value={cible} onChange={(e) => setCible(e.target.value)}>
              <option value="">Choisir…</option>
              {(liste.data?.results ?? []).filter((c) => c.id !== fusion.id).map((c) => <option key={c.id} value={c.id}>{c.nom} ({c.categorie})</option>)}
            </select>
          )}</Field>
        </Dialog>
      )}
    </div>
  );
}

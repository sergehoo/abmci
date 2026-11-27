import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Download, FileText, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle, Input, Label, Select } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, apiForm, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import { cn, formatDate } from "@/lib/utils";
import { CarteOffre } from "@/features/emploi/EmploiPage";
import { CONTRATS, type Alerte, type Candidature, type MonOffre, type Offre, type ProfilCandidat, type ProfilRecruteur } from "@/features/emploi/types";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

const ONGLETS = [["candidatures", "Mes candidatures"], ["profil", "Profil et CV"], ["alertes", "Alertes"], ["favoris", "Favoris"], ["recruteur", "Je recrute"]] as const;
type Onglet = (typeof ONGLETS)[number][0];

function useEnvoi<T>(fn: () => Promise<T>, succes: string, cles: string[][]) {
  const qc = useQueryClient();
  const notifier = useToast();
  return useMutation({
    mutationFn: async () => { await ensureCsrf(); return fn(); },
    onSuccess: () => { notifier(succes); cles.forEach((k) => qc.invalidateQueries({ queryKey: k })); },
    onError: (e) => notifier((e as Error).message),
  });
}

function Candidatures() {
  const q = useQuery({ queryKey: ["emploi", "candidatures"], queryFn: () => api<Candidature[]>("/emploi/candidatures/") });
  const qc = useQueryClient();
  const retirer = useMutation({
    mutationFn: async (id: number) => { await ensureCsrf(); return api(`/emploi/candidatures/${id}/`, { method: "PATCH", body: { statut: "retiree" } }); },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["emploi", "candidatures"] }),
  });
  return (
    <Etat requete={q}>
      {(l) => l.length ? (
        <ul className="space-y-3">{l.map((c) => (
          <li key={c.id}><Card className="space-y-1 p-4">
            <div className="flex flex-wrap items-center gap-2"><Link to={`/emploi/${c.offre!.id}`} className="font-semibold text-foreground hover:underline">{c.offre!.titre}</Link><Badge className={cn("ml-auto", ["retenue", "entretien", "preselectionnee"].includes(c.statut) && "bg-success/15 text-success")}>{c.statut_label}</Badge></div>
            <p className="text-sm text-muted">{c.offre!.organisation} · envoyée le {formatDate(c.created_at)}</p>
            {c.message && <p className="rounded-lg bg-accent p-2 text-sm text-foreground">Message du recruteur : {c.message}</p>}
            {!["retiree", "retenue", "non_retenue"].includes(c.statut) && <Button variant="ghost" size="sm" onClick={() => retirer.mutate(c.id)}>Retirer ma candidature</Button>}
          </Card></li>
        ))}</ul>
      ) : <EmptyState title="Aucune candidature"><Link to="/emploi" className="text-primary hover:underline">Parcourir les offres</Link></EmptyState>}
    </Etat>
  );
}

function Profil() {
  const q = useQuery({ queryKey: ["emploi", "profil"], queryFn: () => api<ProfilCandidat>("/emploi/profil/") });
  const [p, setP] = useState({ titre: "", resume: "", competences: "", experience_annees: "0", localisation: "", disponible: true });
  useEffect(() => { if (q.data) setP({ ...q.data, competences: q.data.competences.map((c) => c.nom).join(", "), experience_annees: String(q.data.experience_annees) }); }, [q.data]);
  const enregistrer = useEnvoi(() => api("/emploi/profil/", { method: "PUT", body: { ...p, experience_annees: Number(p.experience_annees), competences: p.competences.split(",").map((s) => s.trim()).filter(Boolean) } }), "Profil enregistré", [["emploi", "profil"]]);
  const [cv, setCv] = useState<File | null>(null);
  const deposer = useEnvoi(() => { const f = new FormData(); f.append("cv", cv!); return apiForm("/emploi/profil/cv/", f); }, "CV enregistré (privé)", [["emploi", "profil"]]);
  const supprimer = useEnvoi(() => api("/emploi/profil/cv/", { method: "DELETE" }), "CV supprimé", [["emploi", "profil"]]);
  return (
    <div className="space-y-4">
      <Card><CardHeader><CardTitle className="flex items-center gap-2"><FileText className="size-4" /> Mon CV</CardTitle></CardHeader>
        <div className="flex flex-wrap items-center gap-3 px-5 pb-5 text-sm">
          {q.data?.cv ? <><Button variant="outline" size="sm" asChild><a href="/api/v2/emploi/profil/cv/" download><Download /> Télécharger</a></Button><Button variant="ghost" size="sm" onClick={() => supprimer.mutate()}><Trash2 /> Supprimer</Button></> : <span className="text-muted">Aucun CV enregistré.</span>}
          <input aria-label="Nouveau CV (PDF)" type="file" accept="application/pdf" onChange={(e) => setCv(e.target.files?.[0] ?? null)} className="text-sm" />
          <Button size="sm" disabled={!cv || deposer.isPending} onClick={() => deposer.mutate()}>Enregistrer le CV</Button>
          <p className="w-full text-xs text-subtle">Privé : transmis uniquement aux recruteurs des offres auxquelles vous postulez.</p>
        </div>
      </Card>
      <form className="grid gap-3 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); enregistrer.mutate(); }}>
        <div className="space-y-1"><Label htmlFor="p-titre">Métier recherché</Label><Input id="p-titre" value={p.titre} onChange={(e) => setP({ ...p, titre: e.target.value })} /></div>
        <div className="space-y-1"><Label htmlFor="p-loc">Localisation</Label><Input id="p-loc" value={p.localisation} onChange={(e) => setP({ ...p, localisation: e.target.value })} /></div>
        <div className="space-y-1"><Label htmlFor="p-exp">Années d'expérience</Label><Input id="p-exp" type="number" min={0} max={60} value={p.experience_annees} onChange={(e) => setP({ ...p, experience_annees: e.target.value })} /></div>
        <div className="space-y-1"><Label htmlFor="p-comp">Compétences (séparées par des virgules)</Label><Input id="p-comp" value={p.competences} onChange={(e) => setP({ ...p, competences: e.target.value })} /></div>
        <div className="space-y-1 sm:col-span-2"><Label htmlFor="p-resume">Présentation</Label><textarea id="p-resume" rows={3} value={p.resume} onChange={(e) => setP({ ...p, resume: e.target.value })} className="w-full rounded-lg border border-border bg-surface p-2 text-sm" /></div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-(--primary)" checked={p.disponible} onChange={(e) => setP({ ...p, disponible: e.target.checked })} /> Disponible</label>
        <Button type="submit" variant="outline" className="sm:col-start-2 sm:justify-self-end" disabled={enregistrer.isPending}>Enregistrer mon profil</Button>
      </form>
    </div>
  );
}

function Alertes() {
  const q = useQuery({ queryKey: ["emploi", "alertes"], queryFn: () => api<Alerte[]>("/emploi/alertes/") });
  const [a, setA] = useState({ mots_cles: "", localisation: "", type_contrat: "" });
  const creer = useEnvoi(() => api("/emploi/alertes/", { method: "POST", body: a }), "Alerte créée : vous serez prévenu(e) des nouvelles offres", [["emploi", "alertes"]]);
  const qc = useQueryClient();
  const supprimer = async (id: number) => { await ensureCsrf(); await api(`/emploi/alertes/${id}/`, { method: "DELETE" }); qc.invalidateQueries({ queryKey: ["emploi", "alertes"] }); };
  return (
    <div className="space-y-4">
      <form className="grid gap-2 sm:grid-cols-4" onSubmit={(e) => { e.preventDefault(); creer.mutate(); }}>
        <Input aria-label="Mots-clés de l'alerte" placeholder="Mots-clés" value={a.mots_cles} onChange={(e) => setA({ ...a, mots_cles: e.target.value })} />
        <Input aria-label="Ville de l'alerte" placeholder="Ville" value={a.localisation} onChange={(e) => setA({ ...a, localisation: e.target.value })} />
        <Select aria-label="Contrat de l'alerte" value={a.type_contrat} onChange={(e) => setA({ ...a, type_contrat: e.target.value })}><option value="">Tous contrats</option>{CONTRATS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select>
        <Button type="submit"><Bell /> Créer l'alerte</Button>
      </form>
      <Etat requete={q}>{(l) => l.length ? <ul className="divide-y divide-border rounded-(--radius-card) border border-border bg-surface">{l.map((x) => (
        <li key={x.id} className="flex items-center gap-2 px-4 py-2 text-sm"><span className="flex-1">{[x.mots_cles, x.localisation, CONTRATS.find(([v]) => v === x.type_contrat)?.[1]].filter(Boolean).join(" · ")}</span><Button variant="ghost" size="sm" aria-label="Supprimer l'alerte" onClick={() => supprimer(x.id)}><Trash2 /></Button></li>
      ))}</ul> : <EmptyState title="Aucune alerte" />}</Etat>
    </div>
  );
}

function Favoris() {
  const q = useQuery({ queryKey: ["emploi", "favoris"], queryFn: () => api<(Offre & { ouverte: boolean })[]>("/emploi/favoris/") });
  return <Etat requete={q}>{(l) => l.length ? <div className="grid gap-3 md:grid-cols-2">{l.map((o) => <CarteOffre key={o.id} o={o} />)}</div> : <EmptyState title="Aucune offre en favori" />}</Etat>;
}

function CandidaturesRecues({ offre }: { offre: MonOffre }) {
  const q = useQuery({ queryKey: ["emploi", "recues", offre.id], queryFn: () => api<{ candidatures: Candidature[] }>(`/emploi/mes-offres/${offre.id}/candidatures/`) });
  const qc = useQueryClient();
  const notifier = useToast();
  const changer = async (c: Candidature, statut: string) => {
    await ensureCsrf();
    try { await api(`/emploi/candidatures/${c.id}/`, { method: "PATCH", body: { statut } }); qc.invalidateQueries({ queryKey: ["emploi", "recues", offre.id] }); } catch (e) { notifier((e as Error).message); }
  };
  return (
    <Etat requete={q}>{(r) => r.candidatures.length ? (
      <ul className="divide-y divide-border text-sm">{r.candidatures.map((c) => (
        <li key={c.id} className="flex flex-wrap items-center gap-2 py-2">
          <span className="min-w-0 flex-1"><span className="block font-medium">{c.candidat!.nom} <span className="text-xs text-subtle">{c.candidat!.titre}</span></span>
            <span className="block text-xs text-subtle">{c.candidat!.email}{c.candidat!.experience_annees !== null ? ` · ${c.candidat!.experience_annees} an(s)` : ""}{c.lettre ? ` · « ${c.lettre.slice(0, 120)} »` : ""}</span></span>
          {c.cv && <Button variant="outline" size="sm" asChild><a href={`/api/v2/emploi/candidatures/${c.id}/cv/`} download><Download /> CV</a></Button>}
          <Select aria-label={`Statut de ${c.candidat!.nom}`} value={c.statut} onChange={(e) => changer(c, e.target.value)}>
            {[["envoyee", "Envoyée"], ["vue", "Consultée"], ["preselectionnee", "Présélectionnée"], ["entretien", "Entretien"], ["retenue", "Retenue"], ["non_retenue", "Non retenue"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </Select>
        </li>
      ))}</ul>
    ) : <p className="text-sm text-muted">Aucune candidature pour l'instant.</p>}</Etat>
  );
}

function Recruteur() {
  const q = useQuery({ queryKey: ["emploi", "mes-offres"], queryFn: () => api<{ recruteur: ProfilRecruteur; offres: MonOffre[] }>("/emploi/mes-offres/") });
  const [r, setR] = useState({ organisation: "", secteur: "", telephone: "", email_contact: "" });
  useEffect(() => { if (q.data?.recruteur) setR({ organisation: q.data.recruteur.organisation, secteur: q.data.recruteur.secteur, telephone: q.data.recruteur.telephone, email_contact: q.data.recruteur.email_contact }); }, [q.data]);
  const profil = useEnvoi(() => api("/emploi/recruteur/", { method: "PUT", body: r }), "Profil recruteur enregistré", [["emploi", "mes-offres"]]);
  const vide = { titre: "", metier: "", type_contrat: "cdi", localisation: "", experience_min: "0", remuneration: "", date_limite: "", description: "", competences: "" };
  const [o, setO] = useState(vide);
  const publier = useEnvoi(() => api("/emploi/mes-offres/", { method: "POST", body: { ...o, experience_min: Number(o.experience_min), date_limite: o.date_limite || null, competences: o.competences.split(",").map((s) => s.trim()).filter(Boolean), soumettre: true } }).then(() => setO(vide)), "Offre envoyée en modération", [["emploi", "mes-offres"]]);
  const [ouverte, setOuverte] = useState<number | null>(null);
  const qc = useQueryClient();
  const action = async (id: number, a: string) => { await ensureCsrf(); await api(`/emploi/mes-offres/${id}/`, { method: "PATCH", body: { action: a } }); qc.invalidateQueries({ queryKey: ["emploi", "mes-offres"] }); };
  const t = (k: keyof typeof o) => ({ value: o[k], onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setO({ ...o, [k]: e.target.value }) });
  return (
    <Etat requete={q}>{(d) => (
      <div className="space-y-5">
        <form className="grid gap-2 sm:grid-cols-4" onSubmit={(e) => { e.preventDefault(); profil.mutate(); }} aria-label="Profil recruteur">
          <Input aria-label="Organisation" placeholder="Organisation *" value={r.organisation} onChange={(e) => setR({ ...r, organisation: e.target.value })} />
          <Input aria-label="Secteur" placeholder="Secteur" value={r.secteur} onChange={(e) => setR({ ...r, secteur: e.target.value })} />
          <Input aria-label="Téléphone recruteur" placeholder="Téléphone" value={r.telephone} onChange={(e) => setR({ ...r, telephone: e.target.value })} />
          <Button type="submit" variant="outline" disabled={!r.organisation.trim()}>{d.recruteur ? "Mettre à jour" : "Devenir recruteur"}</Button>
        </form>
        {d.recruteur && (
          <form className="grid gap-2 rounded-(--radius-card) border border-border bg-surface p-4 sm:grid-cols-3" onSubmit={(e) => { e.preventDefault(); publier.mutate(); }} aria-label="Nouvelle offre">
            <h3 className="font-semibold sm:col-span-3">Nouvelle offre (publiée après modération)</h3>
            <Input aria-label="Intitulé du poste" placeholder="Intitulé *" {...t("titre")} />
            <Input aria-label="Métier" placeholder="Métier" {...t("metier")} />
            <Select aria-label="Contrat" {...t("type_contrat")}>{CONTRATS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select>
            <Input aria-label="Lieu du poste" placeholder="Lieu *" {...t("localisation")} />
            <Input aria-label="Expérience minimale" type="number" min={0} {...t("experience_min")} />
            <Input aria-label="Date limite" type="date" {...t("date_limite")} />
            <Input aria-label="Rémunération" placeholder="Rémunération" {...t("remuneration")} />
            <Input aria-label="Compétences de l'offre" placeholder="Compétences (virgules)" className="sm:col-span-2" {...t("competences")} />
            <textarea aria-label="Description du poste" rows={4} placeholder="Description *" className="rounded-lg border border-border bg-surface p-2 text-sm sm:col-span-3" {...t("description")} />
            <Button type="submit" className="sm:col-start-3" disabled={!o.titre.trim() || !o.localisation.trim() || !o.description.trim() || publier.isPending}>Soumettre</Button>
          </form>
        )}
        {d.offres.length > 0 && <ul className="space-y-3">{d.offres.map((x) => (
          <li key={x.id}><Card className="space-y-2 p-4">
            <div className="flex flex-wrap items-center gap-2"><span className="font-semibold">{x.titre}</span><Badge className={cn(x.statut === "publiee" && "bg-success/15 text-success", x.statut === "refusee" && "bg-danger/10 text-danger")}>{x.statut_label}</Badge>
              <span className="ml-auto text-xs text-subtle">{x.candidatures ?? 0} candidature(s){x.nouvelles ? ` dont ${x.nouvelles} nouvelle(s)` : ""}</span></div>
            {x.motif_moderation && <p className="text-sm text-danger">Motif : {x.motif_moderation}</p>}
            <div className="flex flex-wrap gap-2">
              {x.statut === "refusee" && <Button size="sm" variant="outline" onClick={() => action(x.id, "soumettre")}>Soumettre à nouveau</Button>}
              {x.statut === "publiee" && <Button size="sm" variant="outline" onClick={() => action(x.id, "pourvue")}>Poste pourvu</Button>}
              {!["close", "pourvue"].includes(x.statut) && <Button size="sm" variant="ghost" onClick={() => action(x.id, "close")}>Clore</Button>}
              {(x.candidatures ?? 0) > 0 && <Button size="sm" onClick={() => setOuverte(ouverte === x.id ? null : x.id)}>{ouverte === x.id ? "Masquer" : "Voir"} les candidatures</Button>}
            </div>
            {ouverte === x.id && <CandidaturesRecues offre={x} />}
          </Card></li>
        ))}</ul>}
      </div>
    )}</Etat>
  );
}

export default function EmploiEspacePage() {
  useTitre("Mon espace emploi");
  const ouvert = useEspaceOuvert("emploi");
  const [onglet, setOnglet] = useState<Onglet>("candidatures");
  if (!ouvert) return <EspaceFerme titre="Alliance Emploi n'est pas encore ouvert">Offres, candidatures et alertes apparaîtront ici.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div role="tablist" aria-label="Espace emploi" className="flex flex-wrap gap-1">
        {ONGLETS.map(([v, l]) => <button key={v} type="button" role="tab" aria-selected={onglet === v} onClick={() => setOnglet(v)} className={cn("rounded-lg px-3 py-1.5 text-sm", onglet === v ? "bg-accent font-medium text-primary" : "text-muted hover:bg-surface-muted")}>{l}</button>)}
      </div>
      {onglet === "candidatures" && <Candidatures />}
      {onglet === "profil" && <Profil />}
      {onglet === "alertes" && <Alertes />}
      {onglet === "favoris" && <Favoris />}
      {onglet === "recruteur" && <Recruteur />}
    </div>
  );
}

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ImagePlus, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle, Input, Select } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, apiForm, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import { cn, formatDate } from "@/lib/utils";
import { CarteFiche } from "@/features/annuaire/AnnuairePage";
import type { Demande, Fiche, MaFiche } from "@/features/annuaire/types";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

const TYPES = [["entreprise", "Entreprise"], ["entrepreneur", "Entrepreneur"], ["artisan", "Artisan"], ["professionnel", "Profession libérale"], ["association", "Association / ONG"]];
const CLE = ["business", "mes-fiches"];

function Formulaire({ fiche, onFin }: { fiche?: MaFiche; onFin: () => void }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const [f, setF] = useState({
    nom: fiche?.nom ?? "", type: fiche?.type ?? "entreprise", activites: fiche?.activites.map((a) => a.nom).join(", ") ?? "", description: fiche?.description ?? "",
    telephone: fiche?.telephone ?? "", whatsapp: fiche?.whatsapp ?? "", email: fiche?.email ?? "", site: fiche?.site ?? "", adresse: fiche?.adresse ?? "", ville: fiche?.ville ?? "",
    afficher_contacts: fiche?.afficher_contacts ?? true, lat: fiche?.position?.lat ?? null as number | null, lng: fiche?.position?.lng ?? null as number | null,
  });
  const enregistrer = useMutation({
    mutationFn: async (soumettre: boolean) => {
      await ensureCsrf();
      const corps = { ...f, activites: f.activites.split(",").map((s) => s.trim()).filter(Boolean), soumettre };
      return fiche ? api(`/business/mes-fiches/${fiche.id}/`, { method: "PATCH", body: corps }) : api("/business/mes-fiches/", { method: "POST", body: corps });
    },
    onSuccess: () => { notifier(fiche ? "Fiche mise à jour" : "Fiche enregistrée"); qc.invalidateQueries({ queryKey: CLE }); onFin(); },
    onError: (e) => notifier((e as Error).message),
  });
  const t = (k: "nom" | "activites" | "telephone" | "whatsapp" | "email" | "site" | "adresse" | "ville" | "description") => ({ value: f[k], onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value }) });
  const localiser = () => navigator.geolocation?.getCurrentPosition((p) => setF({ ...f, lat: Number(p.coords.latitude.toFixed(6)), lng: Number(p.coords.longitude.toFixed(6)) }));
  return (
    <form className="grid gap-2 rounded-(--radius-card) border border-border bg-surface p-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); enregistrer.mutate(!fiche); }} aria-label="Fiche professionnelle">
      <Input aria-label="Nom de l'activité" placeholder="Nom *" {...t("nom")} />
      <Select aria-label="Type d'activité" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>{TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select>
      <Input aria-label="Activités" placeholder="Activités (virgules) : menuiserie, plomberie…" className="sm:col-span-2" {...t("activites")} />
      <textarea aria-label="Présentation" rows={3} placeholder="Présentation" className="rounded-lg border border-border bg-surface p-2 text-sm sm:col-span-2" {...t("description")} />
      <Input aria-label="Téléphone" placeholder="Téléphone" {...t("telephone")} />
      <Input aria-label="WhatsApp" placeholder="WhatsApp" {...t("whatsapp")} />
      <Input aria-label="E-mail" placeholder="E-mail" type="email" {...t("email")} />
      <Input aria-label="Site web" placeholder="https://…" type="url" {...t("site")} />
      <Input aria-label="Adresse" placeholder="Adresse" {...t("adresse")} />
      <Input aria-label="Ville" placeholder="Ville" {...t("ville")} />
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-(--primary)" checked={f.afficher_contacts} onChange={(e) => setF({ ...f, afficher_contacts: e.target.checked })} /> Afficher mes coordonnées publiquement</label>
      <span className="flex items-center gap-2 text-sm">{f.lat !== null ? `Position : ${f.lat}, ${f.lng}` : "Position non renseignée"} {"geolocation" in navigator && <Button type="button" variant="ghost" size="sm" onClick={localiser}>Me localiser ici</Button>}</span>
      <div className="flex justify-end gap-2 sm:col-span-2">
        <Button type="button" variant="ghost" onClick={onFin}>Annuler</Button>
        <Button type="submit" disabled={!f.nom.trim() || enregistrer.isPending}>{fiche ? "Enregistrer" : "Envoyer pour vérification"}</Button>
      </div>
    </form>
  );
}

function Gestion({ fiche }: { fiche: MaFiche }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const [prestation, setPrestation] = useState({ titre: "", prix_indicatif: "" });
  const [voirDemandes, setVoirDemandes] = useState(false);
  const demandes = useQuery({ queryKey: ["business", "demandes", fiche.id], queryFn: () => api<Demande[]>(`/business/mes-fiches/${fiche.id}/demandes/`), enabled: voirDemandes });
  const executer = async (fn: () => Promise<unknown>, message?: string) => {
    try { await ensureCsrf(); await fn(); if (message) notifier(message); qc.invalidateQueries({ queryKey: CLE }); } catch (e) { notifier((e as Error).message); }
  };
  const photo = (fichier: File | undefined) => { if (!fichier) return; const form = new FormData(); form.append("image", fichier); executer(() => apiForm(`/business/mes-fiches/${fiche.id}/photos/`, form), "Photo ajoutée"); };
  return (
    <div className="space-y-3 border-t border-border px-5 py-4 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        {fiche.photos?.map((p) => <span key={p.id} className="relative"><img src={p.url} alt="" className="size-16 rounded object-cover" /><button type="button" aria-label="Retirer la photo" className="absolute -right-1 -top-1 rounded-full bg-surface p-0.5 shadow" onClick={() => executer(() => api(`/business/mes-fiches/${fiche.id}/photos/${p.id}/`, { method: "DELETE" }))}><Trash2 className="size-3" /></button></span>)}
        {(fiche.photos?.length ?? 0) < 6 && <label className="grid size-16 cursor-pointer place-items-center rounded border border-dashed border-border text-muted" aria-label="Ajouter une photo"><ImagePlus className="size-5" /><input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" onChange={(e) => photo(e.target.files?.[0])} /></label>}
      </div>
      <ul className="space-y-1">{fiche.prestations?.map((s) => <li key={s.id} className="flex items-center gap-2"><span className="flex-1">{s.titre}{s.prix_indicatif ? ` — ${s.prix_indicatif}` : ""}</span><Button variant="ghost" size="sm" aria-label={`Retirer ${s.titre}`} onClick={() => executer(() => api(`/business/mes-fiches/${fiche.id}/prestations/${s.id}/`, { method: "DELETE" }))}><Trash2 /></Button></li>)}</ul>
      <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); executer(() => api(`/business/mes-fiches/${fiche.id}/prestations/`, { method: "POST", body: prestation }).then(() => setPrestation({ titre: "", prix_indicatif: "" })), "Service ajouté"); }}>
        <Input aria-label="Service proposé" placeholder="Service proposé" value={prestation.titre} onChange={(e) => setPrestation({ ...prestation, titre: e.target.value })} className="flex-1" />
        <Input aria-label="Prix indicatif" placeholder="Prix indicatif" value={prestation.prix_indicatif} onChange={(e) => setPrestation({ ...prestation, prix_indicatif: e.target.value })} className="w-40" />
        <Button type="submit" variant="outline" disabled={!prestation.titre.trim()}><Plus /> Ajouter</Button>
      </form>
      <Button variant="ghost" size="sm" onClick={() => setVoirDemandes(!voirDemandes)}>Demandes de contact ({fiche.demandes ?? 0})</Button>
      {voirDemandes && <Etat requete={demandes}>{(l) => l.length ? <ul className="divide-y divide-border">{l.map((d) => (
        <li key={d.id} className="py-2"><span className="block font-medium">{d.demandeur!.nom} · {d.demandeur!.email}{d.demandeur!.telephone ? ` · ${d.demandeur!.telephone}` : ""}</span><span className="block text-muted">{d.message}</span><span className="text-xs text-subtle">{formatDate(d.created_at)} · {d.statut_label}</span>
          {d.statut !== "repondue" && <Button variant="ghost" size="sm" onClick={() => executer(() => api(`/business/mes-fiches/${fiche.id}/demandes/`, { method: "PATCH", body: { demande: d.id } }), "Le demandeur est prévenu")}>Marquer comme traitée</Button>}</li>
      ))}</ul> : <p className="text-muted">Aucune demande.</p>}</Etat>}
    </div>
  );
}

export default function BusinessEspacePage() {
  useTitre("Ma fiche professionnelle");
  const ouvert = useEspaceOuvert("business");
  const qc = useQueryClient();
  const [edition, setEdition] = useState<MaFiche | "nouvelle" | null>(null);
  const fiches = useQuery({ queryKey: CLE, queryFn: () => api<MaFiche[]>("/business/mes-fiches/"), enabled: ouvert });
  const favoris = useQuery({ queryKey: ["business", "favoris"], queryFn: () => api<Fiche[]>("/business/favoris/"), enabled: ouvert });
  const soumettre = async (id: number) => { await ensureCsrf(); await api(`/business/mes-fiches/${id}/`, { method: "PATCH", body: { action: "soumettre" } }); qc.invalidateQueries({ queryKey: CLE }); };
  if (!ouvert) return <EspaceFerme titre="Alliance Business n'est pas encore ouvert">Votre fiche professionnelle se gérera ici.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted">Les fiches sont publiées dans l'<Link to="/annuaire" className="text-primary hover:underline">annuaire</Link> après vérification par l'administration.</p>
        {edition === null && (fiches.data?.length ?? 0) < 3 && <Button onClick={() => setEdition("nouvelle")}><Plus /> Nouvelle fiche</Button>}
      </div>
      {edition !== null && <Formulaire fiche={edition === "nouvelle" ? undefined : edition} onFin={() => setEdition(null)} />}
      <Etat requete={fiches}>{(l) => l.length ? <ul className="space-y-4">{l.map((f) => (
        <li key={f.id}><Card>
          <CardHeader><CardTitle>{f.nom}</CardTitle><Badge className={cn(f.statut === "verifiee" && "bg-success/15 text-success", ["refusee", "suspendue"].includes(f.statut) && "bg-danger/10 text-danger")}>{f.statut_label}</Badge></CardHeader>
          <div className="space-y-2 px-5 pb-3 text-sm">
            <p className="text-muted">{f.type_label} · {f.activites.map((a) => a.nom).join(", ") || "aucune activité"} · {f.ville || "ville ?"}</p>
            {f.motif && <p className="text-danger">Motif : {f.motif}</p>}
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" size="sm" onClick={() => setEdition(f)}>Modifier</Button>
              {["brouillon", "refusee"].includes(f.statut) && <Button size="sm" onClick={() => soumettre(f.id)}>Envoyer pour vérification</Button>}
              {f.statut === "verifiee" && <Button variant="ghost" size="sm" asChild><Link to={`/annuaire/${f.slug}`}>Voir la fiche publique</Link></Button>}
            </div>
          </div>
          <Gestion fiche={f} />
        </Card></li>
      ))}</ul> : edition === null && <EmptyState title="Vous n'avez pas encore de fiche">Entreprise, artisan, profession libérale : faites-vous connaître du réseau.</EmptyState>}</Etat>
      {favoris.data && favoris.data.length > 0 && <section className="space-y-3"><h2 className="text-lg font-bold">Mes favoris</h2><div className="grid gap-3 md:grid-cols-2">{favoris.data.map((f) => <CarteFiche key={f.id} f={f} />)}</div></section>}
    </div>
  );
}

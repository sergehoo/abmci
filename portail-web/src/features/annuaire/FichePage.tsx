import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Globe, Heart, Mail, MapPin, MessageCircle, Phone, Store } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Partage } from "@/components/Partage";
import { Button } from "@/components/ui/button";
import { Badge, Input, Label } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { useMembre, useTitre } from "@/lib/queries";
import { cn } from "@/lib/utils";
import type { Fiche } from "./types";

function Contact({ f }: { f: Fiche }) {
  const notifier = useToast();
  const [message, setMessage] = useState("");
  const [telephone, setTelephone] = useState("");
  const envoyer = useMutation({
    mutationFn: async () => { await ensureCsrf(); return api(`/business/entreprises/${f.slug}/contact/`, { method: "POST", body: { message, telephone } }); },
    onSuccess: () => { setMessage(""); notifier("Demande envoyée : le professionnel vous répondra directement"); },
    onError: (e) => notifier((e as Error).message),
  });
  return (
    <form className="space-y-3 rounded-(--radius-card) border border-border bg-surface p-5" onSubmit={(e) => { e.preventDefault(); envoyer.mutate(); }}>
      <h2 className="text-lg font-bold text-foreground">Demander une mise en relation</h2>
      <div className="space-y-1"><Label htmlFor="mr-message">Votre besoin</Label>
        <textarea id="mr-message" rows={3} maxLength={2000} required value={message} onChange={(e) => setMessage(e.target.value)} className="w-full rounded-lg border border-border bg-surface p-2 text-sm" /></div>
      <div className="space-y-1"><Label htmlFor="mr-tel">Téléphone (facultatif, transmis au seul professionnel)</Label><Input id="mr-tel" maxLength={30} value={telephone} onChange={(e) => setTelephone(e.target.value)} /></div>
      <Button type="submit" disabled={!message.trim() || envoyer.isPending}>Envoyer</Button>
    </form>
  );
}

export default function FichePage() {
  const { slug = "" } = useParams();
  const membre = useMembre().data;
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["public", "fiche", slug], queryFn: ({ signal }) => api<Fiche>(`/business/entreprises/${encodeURIComponent(slug)}/`, { signal }) });
  useTitre(q.data?.nom);
  const favori = useMutation({
    mutationFn: async (f: Fiche) => { await ensureCsrf(); return api(`/business/entreprises/${f.slug}/favori/`, { method: f.favori ? "DELETE" : "POST" }); },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["public", "fiche", slug] }),
  });
  return (
    <Etat requete={q}>
      {(f) => (
        <article className="mx-auto max-w-3xl space-y-6">
          <nav aria-label="Fil d'Ariane" className="text-sm text-muted"><Link to="/annuaire" className="hover:underline">Annuaire</Link> / <span className="text-foreground">{f.nom}</span></nav>
          <header className="flex flex-wrap items-center gap-4">
            {f.logo ? <img src={f.logo} alt="" className="size-20 rounded-xl object-cover" /> : <span className="grid size-20 place-items-center rounded-xl bg-accent"><Store className="size-8 text-primary" aria-hidden /></span>}
            <div className="min-w-0 flex-1 space-y-1">
              <h1 className="text-3xl font-bold text-foreground">{f.nom}</h1>
              <p className="text-muted">{f.type_label} · <Badge className="bg-success/15 text-success">Vérifiée</Badge></p>
            </div>
            {membre && <Button variant="ghost" size="sm" onClick={() => favori.mutate(f)} aria-pressed={f.favori}><Heart className={cn(f.favori && "fill-current text-danger")} /> {f.favori ? "Favori" : "Mettre en favori"}</Button>}
          </header>
          {f.activites.length > 0 && <p className="flex flex-wrap gap-1.5">{f.activites.map((a) => <Badge key={a} className="bg-accent text-primary">{a}</Badge>)}</p>}
          {f.description && <p className="whitespace-pre-line leading-relaxed text-foreground">{f.description}</p>}
          {f.photos && f.photos.length > 0 && <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">{f.photos.map((p) => <img key={p.id} src={p.url} alt="" loading="lazy" className="aspect-square w-full rounded-lg object-cover" />)}</div>}
          {f.prestations && f.prestations.length > 0 && (
            <section aria-label="Services" className="space-y-2">
              <h2 className="text-xl font-bold text-foreground">Services</h2>
              <ul className="divide-y divide-border rounded-(--radius-card) border border-border bg-surface">
                {f.prestations.map((s) => <li key={s.id} className="flex flex-wrap gap-2 px-4 py-3 text-sm"><span className="min-w-0 flex-1"><span className="block font-medium text-foreground">{s.titre}</span>{s.description && <span className="block text-muted">{s.description}</span>}</span>{s.prix_indicatif && <span className="font-semibold">{s.prix_indicatif}</span>}</li>)}
              </ul>
            </section>
          )}
          <ul className="space-y-1.5 text-sm text-muted">
            {(f.adresse || f.ville) && <li className="flex items-center gap-2"><MapPin className="size-4" aria-hidden /> {[f.adresse, f.ville].filter(Boolean).join(", ")}{f.position && <a className="text-primary hover:underline" href={`https://www.openstreetmap.org/?mlat=${f.position.lat}&mlon=${f.position.lng}#map=17/${f.position.lat}/${f.position.lng}`} target="_blank" rel="noreferrer">Voir sur la carte</a>}</li>}
            {f.telephone && <li className="flex items-center gap-2"><Phone className="size-4" aria-hidden /> <a href={`tel:${f.telephone}`} className="text-primary hover:underline">{f.telephone}</a></li>}
            {f.whatsapp && <li className="flex items-center gap-2"><MessageCircle className="size-4" aria-hidden /> <a href={`https://wa.me/${f.whatsapp.replace(/\D/g, "")}`} target="_blank" rel="noreferrer" className="text-primary hover:underline">WhatsApp</a></li>}
            {f.email && <li className="flex items-center gap-2"><Mail className="size-4" aria-hidden /> <a href={`mailto:${f.email}`} className="text-primary hover:underline">{f.email}</a></li>}
            {f.site && <li className="flex items-center gap-2"><Globe className="size-4" aria-hidden /> <a href={f.site} target="_blank" rel="noreferrer" className="text-primary hover:underline">{f.site.replace(/^https?:\/\//, "")}</a></li>}
            {!f.contacts_visibles && <li className="text-xs text-subtle">Coordonnées non publiques : utilisez la mise en relation.</li>}
          </ul>
          {membre ? <Contact f={f} /> : <Button asChild><Link to={`/connexion?suite=${encodeURIComponent(`/annuaire/${f.slug}`)}`}>Se connecter pour contacter</Link></Button>}
          <section aria-label="Partager la fiche" className="rounded-(--radius-card) border border-border bg-surface p-5">
            <h2 className="mb-3 font-semibold text-foreground">Recommander ce professionnel</h2>
            <Partage titre={f.nom} chemin={`/annuaire/${f.slug}`} />
          </section>
        </article>
      )}
    </Etat>
  );
}

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Heart, MapPin } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Partage } from "@/components/Partage";
import { Button } from "@/components/ui/button";
import { Badge, Label } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api, apiForm, ensureCsrf } from "@/lib/api";
import { useMembre, useTitre } from "@/lib/queries";
import { cn, formatDate } from "@/lib/utils";
import type { Offre, ProfilCandidat } from "./types";

function Postuler({ o }: { o: Offre }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const profil = useQuery({ queryKey: ["emploi", "profil"], queryFn: () => api<ProfilCandidat>("/emploi/profil/") });
  const [lettre, setLettre] = useState("");
  const [cv, setCv] = useState<File | null>(null);
  const envoyer = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      const form = new FormData();
      form.append("lettre", lettre);
      if (cv) form.append("cv", cv);
      return apiForm(`/emploi/offres/${o.id}/candidature/`, form);
    },
    onSuccess: () => { notifier("Candidature envoyée : le recruteur est prévenu"); qc.invalidateQueries({ queryKey: ["public", "offre", String(o.id)] }); },
    onError: (e) => notifier((e as Error).message),
  });
  if (o.ma_candidature && o.ma_candidature !== "retiree") return <p className="rounded-lg bg-success/10 p-3 text-sm text-success">Vous avez postulé. Suivez votre candidature dans <Link to="/espace/emploi" className="underline">votre espace emploi</Link>.</p>;
  return (
    <form className="space-y-3 rounded-(--radius-card) border border-border bg-surface p-5" onSubmit={(e) => { e.preventDefault(); envoyer.mutate(); }}>
      <h2 className="text-lg font-bold text-foreground">Postuler</h2>
      <div className="space-y-1"><Label htmlFor="lettre">Message au recruteur</Label>
        <textarea id="lettre" rows={4} maxLength={5000} value={lettre} onChange={(e) => setLettre(e.target.value)} className="w-full rounded-lg border border-border bg-surface p-2 text-sm" /></div>
      <div className="space-y-1"><Label htmlFor="cv">CV (PDF, 5 Mo max){profil.data?.cv ? " — facultatif : le CV de votre profil sera joint" : ""}</Label>
        <input id="cv" type="file" accept="application/pdf" onChange={(e) => setCv(e.target.files?.[0] ?? null)} className="block text-sm" /></div>
      <p className="text-xs text-subtle">Votre CV n'est transmis qu'à ce recruteur ; il n'est jamais public.</p>
      <Button type="submit" disabled={envoyer.isPending || (!cv && !profil.data?.cv)}>Envoyer ma candidature</Button>
    </form>
  );
}

export default function OffrePage() {
  const { id = "" } = useParams();
  const membre = useMembre().data;
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["public", "offre", id], queryFn: ({ signal }) => api<Offre>(`/emploi/offres/${encodeURIComponent(id)}/`, { signal }) });
  useTitre(q.data ? `${q.data.titre} — ${q.data.organisation}` : undefined);
  const favori = useMutation({
    mutationFn: async (o: Offre) => { await ensureCsrf(); return api(`/emploi/offres/${o.id}/favori/`, { method: o.favori ? "DELETE" : "POST" }); },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["public", "offre", id] }),
  });
  return (
    <Etat requete={q}>
      {(o) => (
        <article className="mx-auto max-w-3xl space-y-6">
          <nav aria-label="Fil d'Ariane" className="text-sm text-muted"><Link to="/emploi" className="hover:underline">Alliance Emploi</Link> / <span className="text-foreground">{o.titre}</span></nav>
          <header className="space-y-2">
            <p className="flex flex-wrap gap-2"><Badge>{o.type_contrat_label}</Badge>{o.metier && <Badge className="bg-surface-muted text-muted">{o.metier}</Badge>}</p>
            <h1 className="text-3xl font-bold text-foreground">{o.titre}</h1>
            <p className="text-muted">{o.entreprise ? <Link to={`/annuaire/${o.entreprise.slug}`} className="text-primary hover:underline">{o.organisation}</Link> : o.organisation}</p>
            <p className="flex flex-wrap items-center gap-3 text-sm text-muted">
              <span className="flex items-center gap-1"><MapPin className="size-4" aria-hidden /> {o.localisation}{o.teletravail ? " · télétravail possible" : ""}</span>
              <span>{o.experience_min ? `${o.experience_min} an(s) d'expérience` : "Débutant accepté"}</span>
              {o.remuneration && <span>{o.remuneration}</span>}
              {o.date_limite && <span>Candidature avant le {formatDate(o.date_limite)}</span>}
            </p>
            {membre && <Button variant="ghost" size="sm" onClick={() => favori.mutate(o)} aria-pressed={o.favori}><Heart className={cn(o.favori && "fill-current text-danger")} /> {o.favori ? "Dans mes favoris" : "Mettre en favori"}</Button>}
          </header>
          <p className="whitespace-pre-line leading-relaxed text-foreground">{o.description}</p>
          {o.competences.length > 0 && <p className="flex flex-wrap gap-1.5">{o.competences.map((c) => <Badge key={c} className="bg-accent text-primary">{c}</Badge>)}</p>}
          {membre ? <Postuler o={o} /> : <Button asChild><Link to={`/connexion?suite=${encodeURIComponent(`/emploi/${o.id}`)}`}>Se connecter pour postuler</Link></Button>}
          <section aria-label="Partager l'offre" className="rounded-(--radius-card) border border-border bg-surface p-5">
            <h2 className="mb-3 font-semibold text-foreground">Faites passer l'offre</h2>
            <Partage titre={o.titre} chemin={`/emploi/${o.id}`} />
          </section>
        </article>
      )}
    </Etat>
  );
}

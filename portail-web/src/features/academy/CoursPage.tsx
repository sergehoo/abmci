import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Circle, Download, FileText, ListChecks, Music, Type, Video } from "lucide-react";
import { Link, useParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { useMembre, useTitre } from "@/lib/queries";
import { duree } from "./AcademyPage";
import type { CoursDetail } from "./types";

const ICONES = { texte: Type, video: Video, audio: Music, pdf: FileText } as const;

export default function CoursPage() {
  const { slug = "" } = useParams();
  const membre = useMembre().data;
  const qc = useQueryClient();
  const notifier = useToast();
  const q = useQuery({ queryKey: ["public", "cours", slug], queryFn: ({ signal }) => api<CoursDetail>(`/academy/cours/${encodeURIComponent(slug)}/`, { signal }) });
  useTitre(q.data?.titre);
  const inscrire = useMutation({
    mutationFn: async () => { await ensureCsrf(); return api(`/academy/cours/${slug}/inscription/`, { method: "POST" }); },
    onSuccess: () => { notifier("Inscription confirmée : bonne formation !"); qc.invalidateQueries({ queryKey: ["public", "cours", slug] }); },
    onError: (e) => notifier((e as Error).message),
  });
  return (
    <Etat requete={q}>
      {(c) => {
        const inscrit = Boolean(c.mon_inscription);
        return (
          <article className="mx-auto max-w-3xl space-y-6">
            <nav aria-label="Fil d'Ariane" className="text-sm text-muted"><Link to="/academy" className="hover:underline">Alliance Academy</Link> / <span className="text-foreground">{c.titre}</span></nav>
            <header className="space-y-2">
              <p className="flex flex-wrap gap-2"><Badge>{c.theme}</Badge><Badge className="bg-surface-muted text-muted">{c.niveau_label}</Badge><Badge className="bg-surface-muted text-muted">{duree(c.duree_minutes)}</Badge></p>
              <h1 className="text-3xl font-bold text-foreground">{c.titre}</h1>
              {c.formateurs.length > 0 && <p className="text-muted">Avec {c.formateurs.join(", ")}</p>}
            </header>
            {c.description && <p className="whitespace-pre-line leading-relaxed text-foreground">{c.description}</p>}
            {c.mon_inscription ? (
              <div className="space-y-2 rounded-(--radius-card) border border-border bg-surface p-4">
                <div className="h-2.5 overflow-hidden rounded-full bg-surface-muted" role="progressbar" aria-label={`Progression : ${c.mon_inscription.progression} %`} aria-valuenow={c.mon_inscription.progression} aria-valuemin={0} aria-valuemax={100}><div className="h-full bg-primary" style={{ width: `${c.mon_inscription.progression}%` }} /></div>
                <p className="text-sm text-muted">{c.mon_inscription.progression} % accompli · réussite aux évaluations à partir de {c.seuil_reussite} %</p>
                {c.mon_inscription.certificat && <Button asChild><a href={`/api/v2/academy/certificats/${c.mon_inscription.certificat}/pdf/`} download><Download /> Mon certificat (PDF)</a></Button>}
              </div>
            ) : membre ? (
              c.accessible ? <Button onClick={() => inscrire.mutate()} disabled={inscrire.isPending}>Suivre ce cours</Button> : <p className="text-sm text-muted">Ce cours est réservé aux fidèles de l'assemblée.</p>
            ) : <Button asChild><Link to={`/connexion?suite=${encodeURIComponent(`/academy/${slug}`)}`}>Se connecter pour suivre ce cours</Link></Button>}
            <section aria-label="Programme" className="space-y-3">
              <h2 className="text-xl font-bold text-foreground">Programme</h2>
              {c.programme.map((ch, n) => (
                <div key={ch.id} className="rounded-(--radius-card) border border-border bg-surface">
                  <h3 className="border-b border-border px-4 py-3 font-semibold">{n + 1}. {ch.titre}</h3>
                  <ul className="divide-y divide-border text-sm">
                    {ch.ressources.map((r) => {
                      const Icone = ICONES[r.type as keyof typeof ICONES] ?? Type;
                      const contenu = <><Icone className="size-4 text-primary" aria-hidden /><span className="flex-1">{r.titre}</span><span className="text-xs text-subtle">{r.duree_minutes} min</span>{inscrit && (r.terminee ? <CheckCircle2 className="size-4 text-success" aria-label="Terminée" /> : <Circle className="size-4 text-subtle" aria-label="À faire" />)}</>;
                      return <li key={r.id}>{inscrit ? <Link to={`/academy/${slug}/ressources/${r.id}`} className="flex items-center gap-2 px-4 py-2.5 hover:bg-surface-muted">{contenu}</Link> : <span className="flex items-center gap-2 px-4 py-2.5">{contenu}</span>}</li>;
                    })}
                    {ch.evaluations.map((e) => <li key={`e${e.id}`}>{inscrit ? <Link to={`/academy/${slug}/evaluations/${e.id}`} className="flex items-center gap-2 px-4 py-2.5 hover:bg-surface-muted"><ListChecks className="size-4 text-primary" aria-hidden /><span className="flex-1">{e.titre}</span>{e.reussie && <Badge className="bg-success/15 text-success">Réussie</Badge>}</Link> : <span className="flex items-center gap-2 px-4 py-2.5"><ListChecks className="size-4" aria-hidden />{e.titre}</span>}</li>)}
                  </ul>
                </div>
              ))}
              {c.evaluation_finale.map((e) => inscrit && <Link key={e.id} to={`/academy/${slug}/evaluations/${e.id}`} className="flex items-center gap-2 rounded-(--radius-card) border border-border bg-surface px-4 py-3 font-medium hover:bg-surface-muted"><ListChecks className="size-4 text-primary" aria-hidden /> {e.titre} {e.reussie && <Badge className="ml-auto bg-success/15 text-success">Réussie</Badge>}</Link>)}
            </section>
          </article>
        );
      }}
    </Etat>
  );
}

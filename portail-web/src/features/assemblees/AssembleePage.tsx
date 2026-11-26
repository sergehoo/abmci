import { BookOpen, Navigation } from "lucide-react";
import { lazy, Suspense, useMemo } from "react";
import { Link, useParams } from "react-router";
import { Introuvable } from "@/app/Introuvable";
import { Etat } from "@/components/Etat";
import { EvenementCarte } from "@/components/EvenementCarte";
import { Partage } from "@/components/Partage";
import { Section } from "@/components/Section";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { usePublic, useTitre } from "@/lib/queries";
import type { AssembleeDetail } from "@/lib/types";

const Carte = lazy(() => import("./Carte"));

export default function AssembleePage() {
  const { id = "" } = useParams();
  const requete = usePublic<AssembleeDetail>(["assemblee", id], /^\d+$/.test(id) ? `/assemblees/${id}/` : null);
  useTitre(requete.data?.nom);
  const point = useMemo(() => {
    const a = requete.data;
    return a?.position ? [{ id: a.id, nom: a.nom, lat: a.position.lat, lng: a.position.lng }] : [];
  }, [requete.data]);
  if (!/^\d+$/.test(id)) return <Introuvable />;
  return (
    <Etat requete={requete}>
      {(a) => (
        <div className="space-y-8">
          <nav aria-label="Fil d'Ariane" className="text-sm text-muted">
            <Link to="/assemblees" className="hover:underline">
              Assemblées
            </Link>{" "}
            / <span className="text-foreground">{a.nom}</span>
          </nav>
          <header className="space-y-2">
            <h1 className="text-3xl font-bold text-foreground">{a.nom}</h1>
            <p className="text-muted">{[a.ville, a.pasteur ? `Pasteur ${a.pasteur}` : null].filter(Boolean).join(" · ")}</p>
          </header>
          <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
            <div className="space-y-3">
              {a.position ? (
                <>
                  <Suspense fallback={<Skeleton className="h-72 w-full" />}>
                    <Carte points={point} hauteur="h-72" />
                  </Suspense>
                  <Button variant="outline" asChild>
                    <a href={`https://www.google.com/maps/dir/?api=1&destination=${a.position.lat},${a.position.lng}`} target="_blank" rel="noopener noreferrer">
                      <Navigation /> Itinéraire
                    </a>
                  </Button>
                </>
              ) : (
                <EmptyState title="Position non renseignée">Contactez l'assemblée pour connaître son adresse.</EmptyState>
              )}
            </div>
            <div className="space-y-4">
              {a.verset && (
                <figure className="rounded-(--radius-card) border border-border bg-surface p-5">
                  <figcaption className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-primary">
                    <BookOpen className="size-4" aria-hidden /> Verset du jour
                  </figcaption>
                  <blockquote className="leading-relaxed text-foreground">« {a.verset.texte} »</blockquote>
                  <p className="mt-2 text-sm text-muted">{a.verset.reference}</p>
                </figure>
              )}
              <div className="rounded-(--radius-card) border border-border bg-surface p-5">
                <h2 className="mb-3 font-semibold text-foreground">Inviter quelqu'un</h2>
                <Partage titre={a.nom} chemin={`/assemblees/${a.id}`} />
              </div>
            </div>
          </div>
          <Section titre="Prochains événements">
            {a.evenements.length ? (
              <div className="grid gap-4 md:grid-cols-2">
                {a.evenements.map((e) => (
                  <EvenementCarte key={e.code} e={e} />
                ))}
              </div>
            ) : (
              <EmptyState title="Aucun événement publié pour cette assemblée" />
            )}
          </Section>
        </div>
      )}
    </Etat>
  );
}

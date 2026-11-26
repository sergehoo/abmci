import { CalendarDays, MapPin, Users } from "lucide-react";
import { Link, useParams } from "react-router";
import { LiensApplication } from "@/app/Layout";
import { Etat } from "@/components/Etat";
import { Partage } from "@/components/Partage";
import { Badge } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { usePublic, useTitre } from "@/lib/queries";
import type { Formation } from "@/lib/types";
import { formatDate } from "@/lib/utils";

export default function FormationPage() {
  const { slug = "" } = useParams();
  const requete = usePublic<Formation>(["formation", slug], `/formations/${encodeURIComponent(slug)}/`);
  useTitre(requete.data?.nom);
  return (
    <Etat requete={requete}>
      {(f) => (
        <article className="mx-auto max-w-3xl space-y-6">
          <nav aria-label="Fil d'Ariane" className="text-sm text-muted">
            <Link to="/formations" className="hover:underline">
              Formations
            </Link>{" "}
            / <span className="text-foreground">{f.nom}</span>
          </nav>
          <header className="space-y-2">
            <Badge>{f.theme}</Badge>
            <h1 className="text-3xl font-bold text-foreground">{f.nom}</h1>
            <p className="text-muted">{[`${f.duree_mois} mois`, f.format].filter(Boolean).join(" · ")}</p>
          </header>
          {f.description && <p className="whitespace-pre-line leading-relaxed text-foreground">{f.description}</p>}
          <section className="space-y-3">
            <h2 className="text-xl font-bold text-foreground">Sessions ouvertes</h2>
            {f.sessions.length ? (
              <ul className="space-y-3">
                {f.sessions.map((s) => (
                  <li key={`${s.nom}-${s.debut}`} className="rounded-(--radius-card) border border-border bg-surface p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="font-semibold text-foreground">{s.nom}</h3>
                      <Badge>{s.statut}</Badge>
                    </div>
                    <ul className="mt-2 space-y-1 text-sm text-muted">
                      <li className="flex items-center gap-2">
                        <CalendarDays className="size-4" aria-hidden /> {formatDate(s.debut)}
                        {s.fin ? ` → ${formatDate(s.fin)}` : ""}
                      </li>
                      {s.lieu && (
                        <li className="flex items-center gap-2">
                          <MapPin className="size-4" aria-hidden /> {s.lieu}
                        </li>
                      )}
                      <li className="flex items-center gap-2">
                        <Users className="size-4" aria-hidden />
                        {s.places_restantes > 0 ? `${s.places_restantes} place${s.places_restantes > 1 ? "s" : ""} disponible${s.places_restantes > 1 ? "s" : ""}` : "Complet"}
                      </li>
                    </ul>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title="Aucune session programmée" />
            )}
          </section>
          <section className="space-y-4 rounded-(--radius-card) border border-border bg-surface p-5">
            <p className="text-sm text-muted">Les inscriptions se font dans l'application Alliance Connect, auprès de votre assemblée.</p>
            <LiensApplication titre="Télécharger l'application" />
            <Partage titre={f.nom} chemin={`/formations/${f.slug}`} />
          </section>
        </article>
      )}
    </Etat>
  );
}

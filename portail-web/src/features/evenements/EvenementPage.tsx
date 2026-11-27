import { CalendarPlus, CalendarDays, Church, MapPin } from "lucide-react";
import { Link, useParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Partage } from "@/components/Partage";
import { Button } from "@/components/ui/button";
import { usePublic, useTitre } from "@/lib/queries";
import type { Evenement } from "@/lib/types";
import { formatHeure, formatPlage } from "@/lib/utils";
import { BilletsEvenement } from "@/features/billetterie/BilletsEvenement";

export default function EvenementPage() {
  const { code = "" } = useParams();
  const requete = usePublic<Evenement>(["evenement", code], `/evenements/${encodeURIComponent(code)}/`);
  useTitre(requete.data?.titre);
  return (
    <Etat requete={requete}>
      {(e) => (
        <article className="mx-auto max-w-3xl space-y-6">
          <nav aria-label="Fil d'Ariane" className="text-sm text-muted">
            <Link to="/evenements" className="hover:underline">
              Événements
            </Link>{" "}
            / <span className="text-foreground">{e.titre}</span>
          </nav>
          {e.banniere && <img src={e.banniere} alt="" className="max-h-96 w-full rounded-(--radius-card) object-cover" />}
          <header className="space-y-3">
            {e.type && <p className="text-sm font-semibold uppercase tracking-wide text-primary">{e.type}</p>}
            <h1 className="text-3xl font-bold text-foreground">{e.titre}</h1>
            <ul className="space-y-1.5 text-muted">
              <li className="flex items-center gap-2">
                <CalendarDays className="size-4 shrink-0" aria-hidden /> {formatPlage(e.debut, e.fin)}
              </li>
              {e.lieu && (
                <li className="flex items-center gap-2">
                  <MapPin className="size-4 shrink-0" aria-hidden /> {e.lieu}
                </li>
              )}
              {e.eglise && (
                <li className="flex items-center gap-2">
                  <Church className="size-4 shrink-0" aria-hidden />
                  <Link to={`/assemblees/${e.eglise.id}`} className="text-primary hover:underline">
                    {e.eglise.nom}
                  </Link>
                  {e.eglise.ville && <span>· {e.eglise.ville}</span>}
                </li>
              )}
            </ul>
          </header>
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" asChild>
              <a href={`/api/v2/public/evenements/${encodeURIComponent(e.code)}/agenda.ics`} download>
                <CalendarPlus /> Ajouter à mon agenda
              </a>
            </Button>
          </div>
          <BilletsEvenement code={e.code} />
          {e.description && <p className="whitespace-pre-line leading-relaxed text-foreground">{e.description}</p>}
          {e.programme && e.programme.length > 0 && (
            <section aria-label="Programme" className="space-y-3">
              <h2 className="text-xl font-bold text-foreground">Programme</h2>
              <ol className="divide-y divide-border rounded-(--radius-card) border border-border bg-surface">
                {e.programme.map((i) => (
                  <li key={i.id} className="flex gap-4 px-4 py-3 text-sm">
                    <span className="w-14 shrink-0 font-semibold tabular-nums text-primary">{formatHeure(i.debut)}</span>
                    <span className="min-w-0">
                      <span className="block font-medium text-foreground">{i.titre}</span>
                      {(i.intervenant || i.lieu) && (
                        <span className="block text-muted">{[i.intervenant && `${i.intervenant}${i.fonction ? `, ${i.fonction}` : ""}`, i.lieu].filter(Boolean).join(" · ")}</span>
                      )}
                      {i.description && <span className="block text-subtle">{i.description}</span>}
                    </span>
                  </li>
                ))}
              </ol>
            </section>
          )}
          <section aria-label="Partager l'événement" className="rounded-(--radius-card) border border-border bg-surface p-5">
            <h2 className="mb-3 font-semibold text-foreground">Venez nombreux : faites passer le mot</h2>
            <Partage titre={e.titre} chemin={`/evenements/${e.code}`} evenement={e.code} />
          </section>
        </article>
      )}
    </Etat>
  );
}

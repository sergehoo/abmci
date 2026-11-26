import { Link } from "react-router";
import { Etat } from "@/components/Etat";
import { PageTitre } from "@/components/Section";
import { EmptyState } from "@/components/ui/states";
import { usePublic, useTitre } from "@/lib/queries";
import type { PageResume } from "@/lib/types";

export default function DecouvrirPage() {
  useTitre("Découvrir l'ABMCI");
  const requete = usePublic<PageResume[]>(["pages"], "/pages/");
  return (
    <div className="space-y-6">
      <PageTitre titre="Découvrir l'ABMCI" sousTitre="Notre histoire, nos convictions et nos ministères." />
      <Etat requete={requete}>
        {(pages) =>
          pages.length ? (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {pages.map((p) => (
                <Link key={p.slug} to={`/decouvrir/${p.slug}`} className="overflow-hidden rounded-(--radius-card) border border-border bg-surface hover:shadow-md">
                  {p.image && <img src={p.image} alt="" loading="lazy" className="h-40 w-full object-cover" />}
                  <div className="p-5">
                    <h2 className="font-semibold text-foreground">{p.titre}</h2>
                    {p.resume && <p className="mt-1 text-sm text-muted">{p.resume}</p>}
                  </div>
                </Link>
              ))}
            </div>
          ) : (
            <EmptyState title="Aucune page publiée pour le moment" />
          )
        }
      </Etat>
    </div>
  );
}

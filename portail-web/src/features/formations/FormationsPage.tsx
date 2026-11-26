import { GraduationCap } from "lucide-react";
import { Link } from "react-router";
import { Etat } from "@/components/Etat";
import { PageTitre } from "@/components/Section";
import { Badge } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { usePublic, useTitre } from "@/lib/queries";
import type { FormationResume } from "@/lib/types";
import { formatDate } from "@/lib/utils";

export default function FormationsPage() {
  useTitre("Formations");
  const requete = usePublic<FormationResume[]>(["formations"], "/formations/");
  return (
    <div className="space-y-6">
      <PageTitre titre="Formations" sousTitre="Les parcours de l'ABMCI pour grandir dans la foi et servir." />
      <Etat requete={requete}>
        {(liste) =>
          liste.length ? (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {liste.map((f) => (
                <Link key={f.slug} to={`/formations/${f.slug}`} className="flex flex-col gap-2 rounded-(--radius-card) border border-border bg-surface p-5 hover:shadow-md">
                  <div className="flex items-center justify-between gap-2">
                    <GraduationCap className="size-5 text-primary" aria-hidden />
                    <Badge>{f.theme}</Badge>
                  </div>
                  <h2 className="font-semibold text-foreground">{f.nom}</h2>
                  {f.resume && <p className="line-clamp-3 text-sm text-muted">{f.resume}</p>}
                  <p className="mt-auto pt-2 text-sm font-medium text-foreground">
                    {f.prochaine_session ? `Prochaine session : ${formatDate(f.prochaine_session.debut)}` : "Pas de session programmée"}
                  </p>
                </Link>
              ))}
            </div>
          ) : (
            <EmptyState title="Aucune formation ouverte pour le moment" />
          )
        }
      </Etat>
    </div>
  );
}

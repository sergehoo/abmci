import { Target } from "lucide-react";
import { Link } from "react-router";
import { Etat } from "@/components/Etat";
import { PageTitre } from "@/components/Section";
import { Badge } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { Campagne } from "@/lib/types";
import { formatMoney } from "@/lib/utils";

export function Progression({ c }: { c: Campagne }) {
  const pct = Math.min(c.pourcentage, 100);
  return (
    <div className="space-y-1">
      <div className="h-2.5 overflow-hidden rounded-full bg-surface-muted" role="progressbar" aria-label={`Collecte : ${c.pourcentage} %`} aria-valuenow={c.pourcentage} aria-valuemin={0} aria-valuemax={100}>
        <div className="h-full rounded-full bg-primary" style={{ width: `${pct}%` }} />
      </div>
      <p className="text-sm text-muted"><span className="font-semibold text-foreground">{formatMoney(c.collecte, c.devise)}</span> collectés sur {formatMoney(c.objectif, c.devise)} · {c.dons} don{c.dons > 1 ? "s" : ""}</p>
    </div>
  );
}

export function CarteCampagne({ c }: { c: Campagne }) {
  return (
    <Link to={`/campagnes/${c.slug}`} className="flex flex-col overflow-hidden rounded-(--radius-card) border border-border bg-surface hover:shadow-md">
      {c.image ? <img src={c.image} alt="" loading="lazy" className="aspect-video w-full object-cover" /> : <span className="grid aspect-video place-items-center bg-accent"><Target className="size-10 text-primary" aria-hidden /></span>}
      <span className="flex flex-1 flex-col gap-2 p-4">
        <span className="flex items-center gap-2">
          <span className="font-semibold text-foreground">{c.titre}</span>
          {!c.active && <Badge className="bg-surface-muted text-muted">{c.cloturee ? "Terminée" : "À venir"}</Badge>}
        </span>
        {c.resume && <span className="line-clamp-2 text-sm text-muted">{c.resume}</span>}
        <span className="mt-auto"><Progression c={c} /></span>
      </span>
    </Link>
  );
}

export default function CampagnesPage() {
  useTitre("Soutenir un projet");
  const q = useQuery({ queryKey: ["public", "campagnes"], queryFn: () => api<Campagne[]>("/campagnes/"), staleTime: 60_000 });
  return (
    <div className="space-y-6">
      <PageTitre titre="Soutenir un projet" sousTitre="Les projets de l'ABMCI financés par vos dons, avec leur progression et l'utilisation des fonds." />
      <Etat requete={q}>
        {(liste) => liste.length ? <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{liste.map((c) => <CarteCampagne key={c.slug} c={c} />)}</div> : <EmptyState title="Aucune campagne en cours" />}
      </Etat>
    </div>
  );
}

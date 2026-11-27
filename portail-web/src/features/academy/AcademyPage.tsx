import { useQuery } from "@tanstack/react-query";
import { Clock, GraduationCap } from "lucide-react";
import { Link } from "react-router";
import { Etat } from "@/components/Etat";
import { PageTitre } from "@/components/Section";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { api } from "@/lib/api";
import { useMembre, useTitre } from "@/lib/queries";
import type { CoursResume } from "./types";

export function duree(minutes: number) {
  return minutes >= 60 ? `${Math.floor(minutes / 60)} h ${minutes % 60 ? `${minutes % 60} min` : ""}` : `${minutes} min`;
}

export function CarteCours({ c }: { c: CoursResume }) {
  return (
    <Link to={`/academy/${c.slug}`} className="flex flex-col overflow-hidden rounded-(--radius-card) border border-border bg-surface hover:shadow-md">
      {c.image ? <img src={c.image} alt="" loading="lazy" className="aspect-video w-full object-cover" /> : <span className="grid aspect-video place-items-center bg-accent"><GraduationCap className="size-10 text-primary" aria-hidden /></span>}
      <span className="flex flex-1 flex-col gap-2 p-4">
        <span className="flex flex-wrap gap-1.5"><Badge>{c.theme}</Badge><Badge className="bg-surface-muted text-muted">{c.niveau_label}</Badge>{!c.ouvert_a_tous && <Badge className="bg-surface-muted text-muted">Fidèles</Badge>}</span>
        <span className="font-semibold text-foreground">{c.titre}</span>
        {c.resume && <span className="line-clamp-2 text-sm text-muted">{c.resume}</span>}
        <span className="mt-auto flex items-center gap-1 text-xs text-subtle"><Clock className="size-3.5" aria-hidden /> {duree(c.duree_minutes)} · {c.chapitres ?? 0} chapitre(s)</span>
        {c.mon_inscription && (
          <span className="space-y-1">
            <span className="block h-2 overflow-hidden rounded-full bg-surface-muted" role="progressbar" aria-label={`Progression : ${c.mon_inscription.progression} %`} aria-valuenow={c.mon_inscription.progression} aria-valuemin={0} aria-valuemax={100}><span className="block h-full bg-primary" style={{ width: `${c.mon_inscription.progression}%` }} /></span>
            <span className="text-xs text-muted">{c.mon_inscription.certificat ? "Certificat obtenu" : `${c.mon_inscription.progression} % accompli`}</span>
          </span>
        )}
      </span>
    </Link>
  );
}

export default function AcademyPage() {
  useTitre("Alliance Academy");
  const membre = useMembre().data;
  const q = useQuery({ queryKey: ["public", "academy"], queryFn: ({ signal }) => api<CoursResume[]>("/academy/cours/", { signal }), staleTime: 60_000 });
  return (
    <div className="space-y-6">
      <PageTitre titre="Alliance Academy" sousTitre="Des parcours de formation à suivre à votre rythme : vidéos, audios, documents, évaluations et certificat.">
        {membre && <Button variant="outline" asChild><Link to="/espace/academy"><GraduationCap /> Mes cours</Link></Button>}
      </PageTitre>
      <Etat requete={q}>{(liste) => liste.length ? <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{liste.map((c) => <CarteCours key={c.slug} c={c} />)}</div> : <EmptyState title="Aucun cours en ligne pour le moment" />}</Etat>
    </div>
  );
}

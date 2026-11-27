import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import { cn } from "@/lib/utils";
import { CarteCours } from "@/features/academy/AcademyPage";
import { EditeurCours, SuiviApprenants } from "@/features/academy/EditeurCours";
import type { CoursResume } from "@/features/academy/types";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

type CoursFormateur = { id: number; slug: string; titre: string; publie: boolean; inscrits: number; certifies: number };

function EspaceFormateur({ cours }: { cours: CoursFormateur[] }) {
  const notifier = useToast();
  const [ouvert, setOuvert] = useState<{ id: number; vue: "contenu" | "apprenants" } | null>(null);
  return (
    <section className="space-y-3" aria-label="Espace formateur">
      <h2 className="text-lg font-bold text-foreground">Espace formateur</h2>
      {cours.map((c) => (
        <Card key={c.id}>
          <CardHeader><CardTitle>{c.titre}</CardTitle><Badge className={cn(c.publie ? "bg-success/15 text-success" : "bg-surface-muted text-muted")}>{c.publie ? "Publié" : "Brouillon"}</Badge></CardHeader>
          <div className="space-y-3 px-5 pb-5">
            <p className="text-sm text-muted">{c.inscrits} inscrit(s) · {c.certifies} certifié(s)</p>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant={ouvert?.id === c.id && ouvert.vue === "contenu" ? "primary" : "outline"} onClick={() => setOuvert(ouvert?.id === c.id && ouvert.vue === "contenu" ? null : { id: c.id, vue: "contenu" })}>Contenu</Button>
              <Button size="sm" variant={ouvert?.id === c.id && ouvert.vue === "apprenants" ? "primary" : "outline"} onClick={() => setOuvert(ouvert?.id === c.id && ouvert.vue === "apprenants" ? null : { id: c.id, vue: "apprenants" })}>Apprenants</Button>
              {c.publie && <Button size="sm" variant="ghost" asChild><Link to={`/academy/${c.slug}`}>Voir le cours</Link></Button>}
            </div>
            {ouvert?.id === c.id && (ouvert.vue === "contenu" ? <EditeurCours id={c.id} notifier={(m) => notifier(m)} /> : <SuiviApprenants id={c.id} />)}
          </div>
        </Card>
      ))}
    </section>
  );
}

export default function AcademyEspacePage() {
  useTitre("Mes cours");
  const ouvert = useEspaceOuvert("academy");
  const mes = useQuery({ queryKey: ["academy", "mes-cours"], queryFn: ({ signal }) => api<CoursResume[]>("/academy/mes-cours/", { signal }), enabled: ouvert });
  const formateur = useQuery({ queryKey: ["academy", "formateur"], queryFn: ({ signal }) => api<CoursFormateur[]>("/academy/gestion/", { signal }), enabled: ouvert });
  if (!ouvert) return <EspaceFerme titre="Alliance Academy n'est pas encore ouverte">Vos cours en ligne apparaîtront ici.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <Etat requete={mes}>
        {(liste) => liste.length ? <div className="grid gap-4 sm:grid-cols-2">{liste.map((c) => <CarteCours key={c.slug} c={c} />)}</div>
          : <EmptyState title="Vous ne suivez aucun cours"><Link to="/academy" className="text-primary hover:underline">Découvrir Alliance Academy</Link></EmptyState>}
      </Etat>
      {formateur.data && formateur.data.length > 0 && <EspaceFormateur cours={formateur.data} />}
    </div>
  );
}

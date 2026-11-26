import { Link, useParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Partage } from "@/components/Partage";
import { TexteBrut } from "@/components/TexteBrut";
import { usePublic, useTitre } from "@/lib/queries";
import type { Page } from "@/lib/types";
import { formatDate } from "@/lib/utils";

export default function PageDetail() {
  const { slug = "" } = useParams();
  const requete = usePublic<Page>(["page", slug], `/pages/${encodeURIComponent(slug)}/`);
  useTitre(requete.data?.titre);
  return (
    <Etat requete={requete}>
      {(p) => (
        <article className="mx-auto max-w-3xl space-y-6">
          <nav aria-label="Fil d'Ariane" className="text-sm text-muted">
            <Link to="/decouvrir" className="hover:underline">
              Découvrir
            </Link>{" "}
            / <span className="text-foreground">{p.titre}</span>
          </nav>
          {p.image && <img src={p.image} alt="" className="max-h-96 w-full rounded-(--radius-card) object-cover" />}
          <header className="space-y-2">
            <h1 className="text-3xl font-bold text-foreground">{p.titre}</h1>
            {p.resume && <p className="text-lg text-muted">{p.resume}</p>}
          </header>
          <TexteBrut texte={p.contenu} />
          <p className="text-xs text-subtle">Mis à jour le {formatDate(p.mise_a_jour)}</p>
          <Partage titre={p.titre} chemin={`/decouvrir/${p.slug}`} />
        </article>
      )}
    </Etat>
  );
}

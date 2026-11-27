import { BookOpen, Download, FileText } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Partage } from "@/components/Partage";
import { TexteBrut } from "@/components/TexteBrut";
import { Button } from "@/components/ui/button";
import { Lecteur } from "@/features/predications/PredicationsPage";
import { useMediatheque, useTitre } from "@/lib/queries";
import type { ContenuMediaDetail } from "@/lib/types";
import { formatDate } from "@/lib/utils";
import { CarteMedia } from "./MediathequePage";
import { SynthesePredication } from "./Synthese";

export default function ContenuPage() {
  const { slug = "" } = useParams();
  const requete = useMediatheque<ContenuMediaDetail>(["contenu", slug], `/${encodeURIComponent(slug)}/`);
  useTitre(requete.data?.titre);
  const [debut, setDebut] = useState<number | undefined>(undefined);
  return (
    <Etat requete={requete}>
      {(m) => (
        <article className="mx-auto max-w-3xl space-y-6">
          <nav aria-label="Fil d'Ariane" className="text-sm text-muted">
            <Link to="/mediatheque" className="hover:underline">Médiathèque</Link>
            {m.serie && (
              <> / <Link to={`/mediatheque?serie=${encodeURIComponent(m.serie.slug)}`} className="hover:underline">{m.serie.titre}</Link></>
            )}{" "}
            / <span className="text-foreground">{m.titre}</span>
          </nav>
          {m.type === "video" && m.youtube_id && <Lecteur debut={debut} video={{ id: m.youtube_id, titre: m.titre, publie: m.date, miniature: m.miniature ?? "", description: "" }} />}
          <header className="space-y-2">
            <p className="text-sm font-semibold uppercase tracking-wide text-primary">{m.type_label}</p>
            <h1 className="text-3xl font-bold text-foreground">{m.titre}</h1>
            <p className="text-muted">{[m.orateur, m.date ? formatDate(m.date) : null, m.eglise?.nom].filter(Boolean).join(" · ")}</p>
            {m.references && (
              <p className="flex items-center gap-2 text-sm text-foreground"><BookOpen className="size-4 text-primary" aria-hidden /> {m.references}</p>
            )}
          </header>
          {m.type === "audio" && m.fichier && <audio controls preload="none" src={m.fichier} className="w-full" aria-label={`Écouter : ${m.titre}`} />}
          <div className="flex flex-wrap gap-2">
            {m.type === "document" && m.fichier && (
              <Button asChild><a href={m.fichier} target="_blank" rel="noopener noreferrer"><FileText /> Lire le document</a></Button>
            )}
            {m.telechargeable && m.fichier && (
              <Button variant="outline" asChild><a href={m.fichier} download><Download /> Télécharger</a></Button>
            )}
          </div>
          {m.description && <TexteBrut texte={m.description} />}
          <SynthesePredication slug={m.slug} onChapitre={m.type === "video" && m.youtube_id ? (t) => { setDebut(t); window.scrollTo({ top: 0, behavior: "smooth" }); } : undefined} />
          <Partage titre={m.titre} chemin={`/mediatheque/${m.slug}`} />
          {m.dans_la_serie.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-xl font-bold text-foreground">Dans la même série</h2>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{m.dans_la_serie.map((x) => <CarteMedia key={x.slug} m={x} />)}</div>
            </section>
          )}
        </article>
      )}
    </Etat>
  );
}

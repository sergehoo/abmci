import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { Blocs, cheminReference } from "@/features/eglise/Blocs";
import type { Bloc } from "@/features/eglise/types";
import { FONDS } from "@/features/partage/CarteContenu";
import { Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import { useTitre } from "@/lib/queries";

type Passage = { reference: string; texte: string; livre?: string; chapitre?: number; verset?: number; introuvable?: boolean };
type Theme = {
  id: number; niveau: "annuel" | "mensuel"; annee: number; periode: string; titre: string; sous_titre: string;
  references: string[]; fond: string; visuel: string | null; visuel_hd: string | null; passages: Passage[];
  exhortation: Bloc[]; credo: string[]; auteur: string; video_url: string;
};

/** Lien de partage d'un thème de la Vision spirituelle (`/portail/vision/:id`), lisible sans compte. */
export default function ThemeVisionPage() {
  const { id = "" } = useParams();
  const q = useQuery({ queryKey: ["vision-theme", id], queryFn: () => api<Theme>(`/portail/vision/${id}/`), enabled: /^\d+$/.test(id), retry: false });
  useTitre(q.data?.titre ?? "Vision spirituelle");
  if (q.isPending) return <Skeleton className="mx-auto h-72 w-full max-w-3xl" />;
  if (q.isError) return <ErrorState message="Ce thème n'est pas (ou plus) disponible." />;
  const t = q.data;
  const f = FONDS[t.fond] ?? FONDS.aube;
  const etiquette = t.niveau === "annuel" ? `Thème de l'année ${t.annee}` : `Thème du mois · ${t.periode}`;
  return (
    <article className="mx-auto max-w-3xl space-y-6">
      <header className="overflow-hidden rounded-3xl shadow-lg" style={{ background: f.fond, color: f.encre }}>
        {t.visuel_hd ? (
          <img src={t.visuel_hd} alt={`Visuel officiel : ${t.titre}`} className="w-full" />
        ) : (
          <div className="p-8">
            <p className="text-xs font-bold uppercase tracking-widest" style={{ color: f.accent }}>{etiquette}</p>
            <h1 className="mt-2 font-serif text-4xl font-bold">{t.titre}</h1>
            <p className="mt-1 font-semibold">{t.references.join(" · ")}</p>
          </div>
        )}
      </header>
      {t.visuel_hd && (
        <div>
          <p className="text-xs font-bold uppercase tracking-widest text-primary">{etiquette}</p>
          <h1 className="font-serif text-3xl font-bold">{t.titre}</h1>
          <p className="font-semibold text-primary">{t.references.join(" · ")}</p>
        </div>
      )}
      {t.sous_titre && <p className="text-lg text-muted">{t.sous_titre}</p>}
      {t.passages.map((p) => (
        <blockquote key={p.reference} className="rounded-2xl border-l-4 border-primary bg-surface p-5 shadow-sm">
          <p className="font-serif text-lg italic">{p.introuvable ? "Passage indisponible dans cette édition." : `« ${p.texte} »`}</p>
          {p.livre && p.chapitre && p.verset ? (
            <Link to={cheminReference({ livre: p.livre, chapitre: p.chapitre, verset: p.verset })} className="mt-2 inline-block font-semibold text-primary">{p.reference}</Link>
          ) : <p className="mt-2 font-semibold text-primary">{p.reference}</p>}
        </blockquote>
      ))}
      {t.exhortation.length > 0 && (
        <section className="space-y-2">
          <h2 className="text-xl font-bold">Exhortation</h2>
          {t.auteur && <p className="text-sm text-muted">{t.auteur}</p>}
          <Blocs blocs={t.exhortation} />
        </section>
      )}
      {t.credo.length > 0 && (
        <section className="rounded-2xl p-6" style={{ background: f.fond, color: f.encre }}>
          <h2 className="mb-3 text-sm font-bold uppercase tracking-widest" style={{ color: f.accent }}>Credo</h2>
          <ol className="space-y-2 font-serif text-lg">{t.credo.map((l, i) => <li key={i}>{l}</li>)}</ol>
        </section>
      )}
      <p className="text-center text-sm text-muted">Vision spirituelle · Alliance Connect · ABMCI</p>
    </article>
  );
}

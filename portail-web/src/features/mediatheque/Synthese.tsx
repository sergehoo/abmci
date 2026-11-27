import { useQuery } from "@tanstack/react-query";
import { BookOpen, Download, ListOrdered, Sparkles } from "lucide-react";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";

type Fiche = { titre?: string; verset_cle?: string; questions?: string[]; application?: string; priere?: string };
type SyntheseIA = {
  resume: string; mots_cles: string[]; fiche: Fiche; mention: string; sous_titres: boolean;
  chapitres: { debut_secondes: number | null; horodatage: string | null; titre: string; resume: string }[];
  versets: { reference: string; texte: string }[];
  traductions: { langue: string; label: string; resume: string; fiche: Fiche; sous_titres: boolean }[];
};

function FicheMeditation({ f }: { f: Fiche }) {
  if (!f.titre && !f.questions?.length) return null;
  return (
    <div className="space-y-2 rounded-(--radius-card) border border-border bg-surface p-4">
      <h3 className="font-semibold text-foreground">{f.titre ?? "Fiche de méditation"}</h3>
      {f.verset_cle && <p className="text-sm text-primary">{f.verset_cle}</p>}
      {f.questions && f.questions.length > 0 && <ol className="list-decimal space-y-1 pl-5 text-sm">{f.questions.map((q, i) => <li key={i}>{q}</li>)}</ol>}
      {f.application && <p className="text-sm"><strong>Pour la semaine :</strong> {f.application}</p>}
      {f.priere && <p className="text-sm italic text-muted">{f.priere}</p>}
    </div>
  );
}

/** Synthèse publiée d'une prédication (résumé, chapitres, versets, fiche, traductions). Rien si absente. */
export function SynthesePredication({ slug, onChapitre }: { slug: string; onChapitre?: (secondes: number) => void }) {
  const [langue, setLangue] = useState("fr");
  const q = useQuery({
    queryKey: ["public", "synthese", slug], queryFn: ({ signal }) => api<SyntheseIA>(`/ia/predications/${encodeURIComponent(slug)}/`, { signal }),
    retry: (n, e) => !(e instanceof ApiError && e.status === 404) && n < 2, staleTime: 300_000,
  });
  if (!q.data) return null;
  const s = q.data;
  const t = s.traductions.find((x) => x.langue === langue);
  return (
    <section aria-labelledby="synthese-titre" className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="synthese-titre" className="flex items-center gap-2 text-xl font-bold text-foreground"><Sparkles className="size-5 text-primary" aria-hidden /> Synthèse du message</h2>
        {s.traductions.length > 0 && (
          <div role="tablist" aria-label="Langue" className="ml-auto inline-flex rounded-lg border border-border p-0.5 text-sm">
            {[{ langue: "fr", label: "Français" }, ...s.traductions].map((x) => <button key={x.langue} type="button" role="tab" aria-selected={langue === x.langue} onClick={() => setLangue(x.langue)} className={cn("rounded-md px-2 py-1", langue === x.langue ? "bg-accent text-primary" : "text-muted")}>{x.label}</button>)}
          </div>
        )}
      </div>
      <p className="leading-relaxed text-foreground">{t ? t.resume : s.resume}</p>
      {langue === "fr" && s.chapitres.length > 0 && (
        <div className="space-y-1">
          <h3 className="flex items-center gap-2 font-semibold"><ListOrdered className="size-4" aria-hidden /> Chapitres</h3>
          <ol className="divide-y divide-border rounded-(--radius-card) border border-border bg-surface text-sm">
            {s.chapitres.map((c, i) => (
              <li key={i} className="flex gap-3 px-3 py-2">
                {c.debut_secondes !== null && onChapitre ? <button type="button" onClick={() => onChapitre(c.debut_secondes!)} className="w-14 shrink-0 font-semibold tabular-nums text-primary hover:underline" aria-label={`Lire à partir de ${c.horodatage}`}>{c.horodatage}</button>
                  : <span className="w-14 shrink-0 tabular-nums text-subtle">{c.horodatage ?? `${i + 1}.`}</span>}
                <span><span className="block font-medium">{c.titre}</span>{c.resume && <span className="block text-muted">{c.resume}</span>}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
      {s.versets.length > 0 && (
        <div className="space-y-1">
          <h3 className="flex items-center gap-2 font-semibold"><BookOpen className="size-4" aria-hidden /> Passages cités</h3>
          <ul className="space-y-1 text-sm">{s.versets.map((v, i) => <li key={i}><strong>{v.reference}</strong>{v.texte ? ` — ${v.texte}` : ""}</li>)}</ul>
        </div>
      )}
      <FicheMeditation f={t ? t.fiche : s.fiche} />
      {(langue === "fr" ? s.sous_titres : t?.sous_titres) && (
        <a href={`/api/v2/ia/predications/${encodeURIComponent(slug)}/sous-titres/${langue}.vtt`} download className="inline-flex items-center gap-1 text-sm text-primary hover:underline"><Download className="size-4" /> Sous-titres ({langue.toUpperCase()}, .vtt)</a>
      )}
      <p className="text-xs text-subtle">{s.mention}</p>
    </section>
  );
}

type Resultat = { slug: string; titre: string; orateur: string; extrait: string; resume: string };

/** Recherche dans les transcriptions des prédications publiées. */
export function RechercheTranscriptions({ q }: { q: string }) {
  const r = useQuery({ queryKey: ["public", "recherche-transcriptions", q], queryFn: ({ signal }) => api<Resultat[]>(`/ia/predications/recherche/?q=${encodeURIComponent(q)}`, { signal }), enabled: q.length >= 3, retry: false });
  if (!r.data?.length) return null;
  return (
    <section aria-label="Dans les prédications" className="space-y-2">
      <h2 className="text-lg font-bold text-foreground">Dans le contenu des prédications</h2>
      <ul className="space-y-2">{r.data.map((x) => (
        <li key={x.slug} className="rounded-(--radius-card) border border-border bg-surface p-3 text-sm">
          <a href={`/portail/mediatheque/${x.slug}`} className="font-medium text-primary hover:underline">{x.titre}</a>{x.orateur && <span className="text-muted"> — {x.orateur}</span>}
          <p className="text-muted">… {x.extrait} …</p>
        </li>
      ))}</ul>
    </section>
  );
}

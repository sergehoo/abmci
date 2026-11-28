import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Search } from "lucide-react";
import { useDeferredValue, useState } from "react";
import { Link } from "react-router";
import { Etat } from "@/components/Etat";
import { Input } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import { iconeDe } from "./Blocs";
import type { ContenuEglise, ResultatRecherche } from "./types";

export function useContenuEglise() {
  return useQuery({ queryKey: ["eglise"], queryFn: ({ signal }) => api<ContenuEglise>("/eglise/", { signal }), staleTime: 5 * 60_000 });
}

function Recherche() {
  const [q, setQ] = useState("");
  const differe = useDeferredValue(q.trim());
  const res = useQuery({
    queryKey: ["eglise", "recherche", differe],
    queryFn: ({ signal }) => api<{ resultats: ResultatRecherche[] }>(`/eglise/recherche/?q=${encodeURIComponent(differe)}`, { signal }),
    enabled: differe.length >= 2,
  });
  return (
    <div className="relative">
      <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" aria-hidden />
      <Input
        type="search"
        aria-label="Rechercher dans Connais ton Église"
        placeholder="Rechercher : doctrine, Saint-Esprit, jeunesse, cultes…"
        className="h-12 rounded-full pl-10 text-base"
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      {differe.length >= 2 && res.data && (
        <div role="region" aria-label="Résultats de recherche" className="mt-3 overflow-hidden rounded-(--radius-card) border border-border bg-surface">
          {res.data.resultats.length ? (
            <ul className="divide-y divide-border">
              {res.data.resultats.map((r, i) => (
                <li key={i}>
                  <Link to={`/eglise/${r.rubrique}${r.ancre ? `#${r.ancre}` : ""}`} className="block px-4 py-3 hover:bg-surface-muted">
                    <p className="font-medium text-foreground">{r.titre}</p>
                    <p className="line-clamp-2 text-sm text-muted">{r.extrait}</p>
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="px-4 py-3 text-sm text-muted">Aucun résultat pour « {differe} ».</p>
          )}
        </div>
      )}
    </div>
  );
}

export default function EglisePage() {
  useTitre("Connais ton Église");
  const requete = useContenuEglise();
  return (
    <Etat requete={requete}>
      {(c) => {
        const histoire = c.rubriques.find((r) => r.code === "histoire");
        return (
          <div className="space-y-10">
            <header className="relative overflow-hidden rounded-[2rem] bg-primary text-primary-fg">
              {histoire?.image && <img src={histoire.image} alt="" className="absolute inset-0 h-full w-full object-cover opacity-30" />}
              <div className="relative space-y-4 px-6 py-12 sm:px-10 sm:py-16">
                <p className="text-sm font-semibold tracking-[0.2em] uppercase opacity-90">Alliance Biblique Missionnaire</p>
                <h1 className="max-w-2xl text-3xl font-bold sm:text-5xl">Connais ton Église</h1>
                <p className="max-w-2xl text-lg opacity-95">
                  Notre histoire, notre vision, ce que nous croyons, nos dirigeants, nos ministères et nos assemblées.
                </p>
              </div>
            </header>
            <Recherche />
            <section aria-label="Rubriques" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {c.rubriques.map((r) => {
                const Icone = iconeDe(r.icone);
                return (
                  <Link
                    key={r.code}
                    to={`/eglise/${r.code}`}
                    className="group flex flex-col overflow-hidden rounded-(--radius-card) border border-border bg-surface transition hover:-translate-y-0.5 hover:shadow-lg"
                  >
                    {r.image ? (
                      <img src={r.image} alt="" loading="lazy" className="h-36 w-full object-cover" />
                    ) : (
                      <div className="grid h-36 place-items-center bg-accent">
                        <Icone className="size-12 text-primary" aria-hidden />
                      </div>
                    )}
                    <div className="flex flex-1 flex-col gap-1 p-5">
                      <h2 className="flex items-center gap-2 text-lg font-semibold text-foreground">
                        {r.image && <Icone className="size-5 text-primary" aria-hidden />}
                        {r.titre}
                      </h2>
                      {r.sous_titre && <p className="text-sm text-muted">{r.sous_titre}</p>}
                      <span className="mt-auto flex items-center gap-1 pt-3 text-sm font-medium text-primary">
                        Découvrir <ArrowRight className="size-4 transition group-hover:translate-x-0.5" aria-hidden />
                      </span>
                    </div>
                  </Link>
                );
              })}
            </section>
          </div>
        );
      }}
    </Etat>
  );
}

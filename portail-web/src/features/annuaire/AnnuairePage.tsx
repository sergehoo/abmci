import { useQuery } from "@tanstack/react-query";
import { LocateFixed, MapPin, Store } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Etat } from "@/components/Etat";
import { PageTitre } from "@/components/Section";
import { Button } from "@/components/ui/button";
import { Badge, Input, Select } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { api } from "@/lib/api";
import { useMembre, useTitre } from "@/lib/queries";
import type { Paginated } from "@/lib/types";
import type { Categories, Fiche } from "./types";

export function CarteFiche({ f }: { f: Fiche }) {
  return (
    <Link to={`/annuaire/${f.slug}`} className="flex gap-3 rounded-(--radius-card) border border-border bg-surface p-4 hover:shadow-md">
      {f.logo ? <img src={f.logo} alt="" loading="lazy" className="size-14 shrink-0 rounded-lg object-cover" /> : <span className="grid size-14 shrink-0 place-items-center rounded-lg bg-accent"><Store className="size-6 text-primary" aria-hidden /></span>}
      <span className="min-w-0 space-y-1">
        <span className="block font-semibold text-foreground">{f.nom}</span>
        <span className="block text-xs text-muted">{f.type_label}{f.activites.length ? ` · ${f.activites.slice(0, 3).join(", ")}` : ""}</span>
        <span className="flex items-center gap-1 text-xs text-subtle"><MapPin className="size-3.5" aria-hidden /> {f.ville || "—"}{f.distance_km !== null ? ` · ${f.distance_km} km` : ""}</span>
      </span>
    </Link>
  );
}

export default function AnnuairePage() {
  useTitre("Annuaire Alliance Business");
  const membre = useMembre().data;
  const [f, setF] = useState({ q: "", type: "", categorie: "", ville: "" });
  const [filtres, setFiltres] = useState<Record<string, string>>({});
  const [page, setPage] = useState(1);
  const categories = useQuery({ queryKey: ["public", "business-categories"], queryFn: ({ signal }) => api<Categories>("/business/categories/", { signal }), staleTime: 300_000 });
  const params = new URLSearchParams({ ...Object.fromEntries(Object.entries(filtres).filter(([, v]) => v)), page: String(page) });
  const q = useQuery({ queryKey: ["public", "annuaire", filtres, page], queryFn: ({ signal }) => api<Paginated<Fiche> & { next: string | null }>(`/business/entreprises/?${params}`, { signal }), staleTime: 60_000 });
  const pres = () => navigator.geolocation?.getCurrentPosition((p) => { setPage(1); setFiltres({ ...f, lat: p.coords.latitude.toFixed(4), lng: p.coords.longitude.toFixed(4), rayon: "30" }); });
  return (
    <div className="space-y-6">
      <PageTitre titre="Annuaire Alliance Business" sousTitre="Entreprises, entrepreneurs, artisans et professionnels du réseau ABMCI, vérifiés par l'administration.">
        {membre && <Button variant="outline" asChild><Link to="/espace/business"><Store /> Ma fiche professionnelle</Link></Button>}
      </PageTitre>
      <form className="grid gap-2 sm:grid-cols-5" onSubmit={(e) => { e.preventDefault(); setPage(1); setFiltres(f); }}>
        <Input aria-label="Rechercher" placeholder="Nom, service, activité…" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} className="sm:col-span-2" />
        <Select aria-label="Type" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>
          <option value="">Tous types</option>{categories.data?.types.map((t) => <option key={t.code} value={t.code}>{t.label}</option>)}
        </Select>
        <Select aria-label="Catégorie" value={f.categorie} onChange={(e) => setF({ ...f, categorie: e.target.value })}>
          <option value="">Toutes catégories</option>{categories.data?.categories.map((c) => <option key={c.nom} value={c.nom}>{c.nom}</option>)}
        </Select>
        <div className="flex gap-2">
          <Input aria-label="Ville" placeholder="Ville" value={f.ville} onChange={(e) => setF({ ...f, ville: e.target.value })} />
          <Button type="submit">Chercher</Button>
        </div>
      </form>
      <div className="flex flex-wrap items-center gap-2">
        {"geolocation" in navigator && <Button variant="ghost" size="sm" onClick={pres}><LocateFixed /> Près de moi</Button>}
        {categories.data?.categories.flatMap((c) => c.activites).slice(0, 12).map((a) => (
          <button key={a.id} type="button" onClick={() => { setPage(1); setFiltres({ activite: String(a.id) }); }} className="rounded-full border border-border px-3 py-1 text-xs text-muted hover:border-primary hover:text-primary">{a.nom} <Badge className="ml-1">{a.fiches}</Badge></button>
        ))}
      </div>
      <Etat requete={q}>
        {(l) => l.results.length ? (
          <>
            <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">{l.results.map((x) => <CarteFiche key={x.id} f={x} />)}</div>
            {(page > 1 || l.next) && <div className="flex justify-center gap-2">
              <Button variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)}>Précédents</Button>
              <Button variant="outline" disabled={!l.next} onClick={() => setPage(page + 1)}>Suivants</Button>
            </div>}
          </>
        ) : <EmptyState title="Aucune fiche ne correspond" />}
      </Etat>
    </div>
  );
}

import { Crosshair, MapPin, Search } from "lucide-react";
import { lazy, Suspense, useCallback, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router";
import { Etat } from "@/components/Etat";
import { PageTitre } from "@/components/Section";
import { Button } from "@/components/ui/button";
import { Input, Skeleton } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { usePublic, useTitre } from "@/lib/queries";
import type { Assemblee } from "@/lib/types";

const Carte = lazy(() => import("./Carte"));

export default function AssembleesPage() {
  useTitre("Trouver une assemblée");
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [saisie, setSaisie] = useState("");
  const [position, setPosition] = useState<{ lat: number; lng: number } | null>(null);
  const [geoErreur, setGeoErreur] = useState<string | null>(null);
  const params = new URLSearchParams(position ? { lat: position.lat.toFixed(4), lng: position.lng.toFixed(4) } : q ? { q } : {});
  const requete = usePublic<Assemblee[]>(["assemblees", params.toString()], `/assemblees/?${params}`);
  const points = useMemo(
    () => (requete.data ?? []).filter((a) => a.position).map((a) => ({ id: a.id, nom: a.nom, lat: a.position!.lat, lng: a.position!.lng })),
    [requete.data],
  );
  const ouvrir = useCallback((id: number) => navigate(`/assemblees/${id}`), [navigate]);

  const localiser = () => {
    setGeoErreur(null);
    if (!navigator.geolocation) return setGeoErreur("La localisation n'est pas disponible sur cet appareil.");
    navigator.geolocation.getCurrentPosition(
      (p) => setPosition({ lat: p.coords.latitude, lng: p.coords.longitude }),
      () => setGeoErreur("Localisation refusée : recherchez plutôt par ville."),
      { timeout: 10_000, maximumAge: 300_000 },
    );
  };

  return (
    <div className="space-y-6">
      <PageTitre titre="Trouver une assemblée" sousTitre="Toutes les assemblées ABMCI, sur la carte et par ville." />
      <div className="flex flex-wrap gap-2">
        <form
          role="search"
          className="flex flex-1 gap-2 sm:max-w-md"
          onSubmit={(e) => {
            e.preventDefault();
            setPosition(null);
            setQ(saisie.trim());
          }}
        >
          <Input aria-label="Rechercher une assemblée" placeholder="Nom, ville ou pasteur…" value={saisie} onChange={(e) => setSaisie(e.target.value)} />
          <Button type="submit" variant="outline" size="icon" aria-label="Rechercher">
            <Search />
          </Button>
        </form>
        <Button variant="subtle" onClick={localiser}>
          <Crosshair /> Près de moi
        </Button>
      </div>
      {geoErreur && <p role="alert" className="text-sm text-danger">{geoErreur}</p>}
      {position && <p className="text-sm text-muted">Assemblées les plus proches de votre position.</p>}

      <Suspense fallback={<Skeleton className="h-80 w-full" />}>
        <Carte points={points} onSelect={ouvrir} />
      </Suspense>

      <Etat requete={requete}>
        {(liste) =>
          liste.length ? (
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {liste.map((a) => (
                <li key={a.id}>
                  <Link to={`/assemblees/${a.id}`} className="flex h-full items-start gap-3 rounded-(--radius-card) border border-border bg-surface p-4 hover:shadow-md">
                    <MapPin className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden />
                    <span className="min-w-0">
                      <span className="block font-semibold text-foreground">{a.nom}</span>
                      <span className="block text-sm text-muted">
                        {[a.ville, a.distance_km !== null ? `${a.distance_km.toLocaleString("fr-FR")} km` : null].filter(Boolean).join(" · ")}
                      </span>
                      {a.pasteur && <span className="block text-sm text-subtle">Pasteur {a.pasteur}</span>}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title="Aucune assemblée trouvée">Essayez un autre nom de ville.</EmptyState>
          )
        }
      </Etat>
    </div>
  );
}

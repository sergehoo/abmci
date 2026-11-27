import { useQuery } from "@tanstack/react-query";
import { Briefcase, MapPin } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Etat } from "@/components/Etat";
import { PageTitre } from "@/components/Section";
import { Button } from "@/components/ui/button";
import { Badge, Input, Select } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { api } from "@/lib/api";
import { useMembre, useTitre } from "@/lib/queries";
import { formatDate } from "@/lib/utils";
import { CONTRATS, type ListeOffres, type Offre } from "./types";

export function CarteOffre({ o }: { o: Offre }) {
  return (
    <Link to={`/emploi/${o.id}`} className="block space-y-2 rounded-(--radius-card) border border-border bg-surface p-4 hover:shadow-md">
      <span className="flex flex-wrap items-center gap-2">
        <Badge>{o.type_contrat_label}</Badge>
        <span className="font-semibold text-foreground">{o.titre}</span>
        {o.ma_candidature && <Badge className="ml-auto bg-success/15 text-success">Candidature envoyée</Badge>}
      </span>
      <span className="block text-sm text-muted">{o.organisation}</span>
      <span className="flex flex-wrap items-center gap-3 text-xs text-subtle">
        <span className="flex items-center gap-1"><MapPin className="size-3.5" aria-hidden /> {o.localisation}{o.teletravail ? " · télétravail" : ""}</span>
        <span>{o.experience_min ? `${o.experience_min} an(s) d'expérience` : "Débutant accepté"}</span>
        {o.date_limite && <span>Jusqu'au {formatDate(o.date_limite)}</span>}
      </span>
    </Link>
  );
}

export default function EmploiPage() {
  useTitre("Alliance Emploi");
  const membre = useMembre().data;
  const [f, setF] = useState({ q: "", localisation: "", contrat: "", experience: "" });
  const [filtres, setFiltres] = useState(f);
  const [page, setPage] = useState(1);
  const params = new URLSearchParams({ ...Object.fromEntries(Object.entries(filtres).filter(([, v]) => v)), page: String(page) });
  const q = useQuery({ queryKey: ["public", "emploi", filtres, page], queryFn: ({ signal }) => api<ListeOffres>(`/emploi/offres/?${params}`, { signal }), staleTime: 60_000 });
  return (
    <div className="space-y-6">
      <PageTitre titre="Alliance Emploi" sousTitre="Offres d'emploi, stages et missions publiées par les membres et partenaires de l'ABMCI, vérifiées avant publication.">
        {membre && <Button variant="outline" asChild><Link to="/espace/emploi"><Briefcase /> Mon espace emploi</Link></Button>}
      </PageTitre>
      <form className="grid gap-2 sm:grid-cols-5" onSubmit={(e) => { e.preventDefault(); setPage(1); setFiltres(f); }}>
        <Input aria-label="Métier ou mot-clé" placeholder="Métier, compétence…" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} className="sm:col-span-2" />
        <Input aria-label="Lieu" placeholder="Ville" value={f.localisation} onChange={(e) => setF({ ...f, localisation: e.target.value })} />
        <Select aria-label="Type de contrat" value={f.contrat} onChange={(e) => setF({ ...f, contrat: e.target.value })}>
          <option value="">Tous contrats</option>{CONTRATS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </Select>
        <div className="flex gap-2">
          <Select aria-label="Mon expérience" value={f.experience} onChange={(e) => setF({ ...f, experience: e.target.value })} className="flex-1">
            <option value="">Expérience</option><option value="0">Débutant</option><option value="2">2 ans</option><option value="5">5 ans</option><option value="10">10 ans et +</option>
          </Select>
          <Button type="submit">Chercher</Button>
        </div>
      </form>
      <Etat requete={q}>
        {(l) => l.results.length ? (
          <>
            <p className="text-sm text-muted">{l.count} offre(s)</p>
            <div className="grid gap-3 md:grid-cols-2">{l.results.map((o) => <CarteOffre key={o.id} o={o} />)}</div>
            {(page > 1 || l.next) && <div className="flex justify-center gap-2">
              <Button variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)}>Précédentes</Button>
              <Button variant="outline" disabled={!l.next} onClick={() => setPage(page + 1)}>Suivantes</Button>
            </div>}
          </>
        ) : <EmptyState title="Aucune offre ne correspond">Créez une alerte depuis votre espace pour être prévenu(e).</EmptyState>}
      </Etat>
    </div>
  );
}

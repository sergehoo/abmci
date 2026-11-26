import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { EyeOff, Headphones, MessageCircle, Search, ShieldCheck } from "lucide-react";
import { useMemo, useState } from "react";
import { DataTable, type Page } from "@/components/data/DataTable";
import { preferredPageSize, useListParams } from "@/components/data/useListParams";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/field";
import { Badge, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import type { PriereDetail, PriereLigne, Ref } from "@/lib/types";
import { cn, formatDateTime } from "@/lib/utils";

type ListePrieres = Page<PriereLigne> & { types: { id: string; name: string }[]; categories: Ref[] };

/** Masquage réversible (motif obligatoire) ou rétablissement d'un contenu. */
function Moderation({ masque, cible, url, onDone }: { masque: boolean; cible: string; url: string; onDone: () => void }) {
  const toast = useToast();
  const [ouvert, setOuvert] = useState(false);
  const [motif, setMotif] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  if (masque) {
    return (
      <Button size="sm" variant="outline" onClick={async () => {
        try { await api(url, { method: "PATCH", body: { masque: false } }); toast.success(`${cible} rétabli(e).`); onDone(); }
        catch (e) { toast.error((e as Error).message); }
      }}><ShieldCheck /> Rétablir</Button>
    );
  }
  return (
    <>
      <Button size="sm" variant="ghost" className="text-danger" onClick={() => { setMotif(""); setErreur(null); setOuvert(true); }}><EyeOff /> Masquer</Button>
      <Dialog open={ouvert} onOpenChange={setOuvert} title={`Masquer — ${cible}`}
        description="Le contenu n'est plus visible dans l'application (sauf pour son auteur). Rien n'est supprimé : il peut être rétabli."
        footer={<><Button variant="outline" onClick={() => setOuvert(false)}>Annuler</Button><Button className="bg-danger text-white" onClick={async () => {
          try { await api(url, { method: "PATCH", body: { masque: true, motif } }); toast.success(`${cible} masqué(e).`); setOuvert(false); onDone(); }
          catch (e) { setErreur(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message); }
        }}>Masquer</Button></>}>
        <Field label="Motif" required error={erreur ?? undefined} hint="Ex. données personnelles, propos inappropriés, publicité">
          {(p) => <Textarea {...p} value={motif} onChange={(e) => setMotif(e.target.value)} />}
        </Field>
      </Dialog>
    </>
  );
}

function PriereDialog({ id, onClose }: { id: number; onClose: () => void }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["priere", id], queryFn: () => api<PriereDetail>(`/console/prieres/${id}/`) });
  const recharger = () => { qc.invalidateQueries({ queryKey: ["priere", id] }); qc.invalidateQueries({ queryKey: ["prieres"] }); };
  const p = q.data;
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-2xl" title={p?.titre ?? "Demande de prière"}
      description={p ? `${p.type}${p.categorie ? ` · ${p.categorie}` : ""} · ${p.anonyme ? "Anonyme" : p.auteur ?? ""} · ${formatDateTime(p.date)}` : undefined}>
      {q.isPending ? <Skeleton className="h-40" /> : q.isError ? <ErrorState message={q.error.message} /> : p && (
        <div className="space-y-4">
          {p.masque && <p className="rounded-lg bg-warning/10 px-3 py-2 text-sm text-warning">Masquée par {p.masque_par ?? "un modérateur"} : {p.masque_motif}</p>}
          <p className="text-sm whitespace-pre-line">{p.contenu}</p>
          {p.exaucee && (
            <div className="rounded-lg bg-success/10 px-3 py-2 text-sm">
              <p className="font-medium text-success">Prière exaucée</p>
              {p.temoignage && <p className="mt-1 whitespace-pre-line text-foreground">{p.temoignage}</p>}
            </div>
          )}
          {p.audio && <p className="flex items-center gap-1.5 text-xs text-subtle"><Headphones className="size-3.5" /> Note vocale jointe (écoute dans l'application)</p>}
          {p.droits.moderer && <div><Moderation masque={p.masque} cible="La demande" url={`/console/prieres/${p.id}/`} onDone={recharger} /></div>}
          <div>
            <h3 className="mb-2 text-sm font-semibold">Commentaires ({p.fil.length})</h3>
            {p.fil.length === 0 ? <p className="text-sm text-muted">Aucun commentaire.</p> : (
              <ul className="space-y-2">
                {p.fil.map((c) => (
                  <li key={c.id} className={cn("rounded-lg border border-border px-3 py-2", c.masque && "opacity-60")}>
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-xs text-subtle">{c.auteur} · {formatDateTime(c.date)}{c.masque && ` · masqué : ${c.masque_motif}`}</p>
                      {p.droits.moderer && <Moderation masque={c.masque} cible="Le commentaire" url={`/console/prieres/${p.id}/commentaires/${c.id}/`} onDone={recharger} />}
                    </div>
                    <p className="mt-1 text-sm">{c.contenu}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </Dialog>
  );
}

export function PrieresPage() {
  const list = useListParams({ ordering: "-date", pageSize: preferredPageSize() });
  const [ouverte, setOuverte] = useState<number | null>(null);
  const q = useQuery({
    queryKey: ["prieres", list.query.toString()],
    queryFn: ({ signal }) => api<ListePrieres>(`/console/prieres/?${list.query}`, { signal }),
    placeholderData: keepPreviousData,
  });
  const columns = useMemo<ColumnDef<PriereLigne, unknown>[]>(() => [
    {
      id: "titre", header: "Demande",
      cell: ({ row: { original: p } }) => (
        <div className="min-w-0">
          <p className={cn("truncate font-medium text-foreground", p.masque && "line-through opacity-60")}>{p.titre}</p>
          <p className="truncate text-xs text-subtle">{p.anonyme ? "Anonyme" : p.auteur}{p.eglise ? ` · ${p.eglise}` : ""}</p>
        </div>
      ),
    },
    { id: "type", header: "Type", meta: { hideBelow: "md" }, cell: ({ row }) => <Badge>{row.original.type}</Badge> },
    { id: "date", header: "Date", meta: { sortKey: "date", hideBelow: "md" }, cell: ({ row }) => formatDateTime(row.original.date) },
    { id: "commentaires", header: "Échanges", meta: { sortKey: "commentaires", align: "right" }, cell: ({ row }) => <span className="inline-flex items-center gap-1"><MessageCircle className="size-3.5 text-subtle" aria-hidden />{row.original.commentaires} · {row.original.soutiens} soutien(s)</span> },
    { id: "etat", header: "État", cell: ({ row }) => row.original.masque ? <Badge className="bg-warning/15 text-warning">Masquée</Badge> : row.original.exaucee ? <Badge className="bg-success/15 text-success">Exaucée</Badge> : <Badge>Publiée</Badge> },
  ], []);

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Prières — modération</h1>
        <p className="text-sm text-muted">Demandes publiées dans l'application par les fidèles de votre périmètre. Les auteurs anonymes ne sont jamais affichés.</p>
      </div>
      <div className="flex flex-wrap gap-2" role="search">
        <div className="relative min-w-56 flex-1 sm:max-w-xs">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" aria-hidden />
          <Input value={list.search} onChange={(e) => list.setSearch(e.target.value)} placeholder="Titre ou contenu…" aria-label="Rechercher une demande" className="h-9 pl-9" />
        </div>
        <Select aria-label="Type" value={list.get("type")} onChange={(e) => list.setFilter("type", e.target.value)}>
          <option value="">Tous les types</option>
          {q.data?.types.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </Select>
        <Select aria-label="Catégorie" value={list.get("categorie")} onChange={(e) => list.setFilter("categorie", e.target.value)}>
          <option value="">Toutes les catégories</option>
          {q.data?.categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
        <Select aria-label="État" value={list.get("masque")} onChange={(e) => list.setFilter("masque", e.target.value)}>
          <option value="">Publiées et masquées</option>
          <option value="0">Publiées</option>
          <option value="1">Masquées</option>
        </Select>
      </div>
      {q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : (
        <DataTable columns={columns} page={q.data} loading={q.isFetching} ordering={list.ordering} onOrdering={list.setOrdering}
          onPage={list.setPage} pageSize={list.pageSize} onPageSize={list.setPageSize}
          onRowClick={(p) => setOuverte(p.id)} rowLabel={(p) => `Ouvrir ${p.titre}`}
          empty={<EmptyState title="Aucune demande de prière" />} />
      )}
      {ouverte !== null && <PriereDialog id={ouverte} onClose={() => setOuverte(null)} />}
    </div>
  );
}

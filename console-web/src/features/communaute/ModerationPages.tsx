import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { EyeOff, Search, ShieldCheck, ShieldX } from "lucide-react";
import { useMemo, useState } from "react";
import { DataTable, type Page } from "@/components/data/DataTable";
import { preferredPageSize, useListParams } from "@/components/data/useListParams";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import type { PublicationModeration, SignalementLigne } from "@/lib/types";
import { cn, formatDateTime } from "@/lib/utils";

/** Boîte de saisie du motif (obligatoire pour masquer). */
function MotifDialog({ titre, open, onClose, onValider }: { titre: string; open: boolean; onClose: () => void; onValider: (motif: string) => Promise<void> }) {
  const [motif, setMotif] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) { onClose(); setMotif(""); setErreur(null); } }} title={titre}
      description="Le contenu n'est plus visible dans l'application (sauf pour son auteur). Il peut être rétabli."
      footer={<><Button variant="outline" onClick={onClose}>Annuler</Button><Button className="bg-danger text-white" onClick={async () => {
        try { await onValider(motif); setMotif(""); setErreur(null); }
        catch (e) { setErreur(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message); }
      }}>Masquer</Button></>}>
      <Field label="Motif" required error={erreur ?? undefined}>{(p) => <Textarea {...p} value={motif} onChange={(e) => setMotif(e.target.value)} />}</Field>
    </Dialog>
  );
}

const STATUTS = [["ouvert", "À traiter"], ["traite", "Contenus masqués"], ["rejete", "Sans suite"]] as const;
const LIBELLE_CIBLE = { publication: "Publication", commentaire: "Commentaire", utilisateur: "Compte", story: "Story", message: "Message privé" } as const;

export function SignalementsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const [statut, setStatut] = useState("ouvert");
  const [cible, setCible] = useState<SignalementLigne | null>(null);
  const q = useQuery({
    queryKey: ["mod-signalements", statut],
    queryFn: () => api<Page<SignalementLigne> & { ouverts: number }>(`/console/communaute/signalements/?statut=${statut}&page_size=50`),
    placeholderData: keepPreviousData,
  });
  const decider = async (s: SignalementLigne, decision: "masquer" | "rejeter", motif = "") => {
    await api(`/console/communaute/signalements/${s.id}/decision/`, { method: "POST", body: { decision, motif } });
    qc.invalidateQueries({ queryKey: ["mod-signalements"] });
    qc.invalidateQueries({ queryKey: ["mod-publications"] });
    toast.success(decision === "masquer" ? "Contenu masqué." : "Signalement classé sans suite.");
  };

  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Signalements</h1>
        <p className="text-sm text-muted">Contenus signalés par les membres de votre périmètre. Une décision clôt tous les signalements de la même cible.</p>
      </div>
      <div role="tablist" className="flex gap-1 border-b border-border">
        {STATUTS.map(([k, l]) => (
          <button key={k} role="tab" type="button" aria-selected={statut === k} onClick={() => setStatut(k)}
            className={cn("-mb-px border-b-2 px-3 py-2 text-sm", statut === k ? "border-primary font-medium text-primary" : "border-transparent text-muted")}>
            {l}{k === "ouvert" && q.data ? ` (${q.data.ouverts})` : ""}
          </button>
        ))}
      </div>
      {q.isPending ? <Skeleton className="h-48" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.results.length === 0 ? (
        <Card><EmptyState title={statut === "ouvert" ? "Aucun signalement à traiter" : "Aucun signalement"} /></Card>
      ) : (
        <ul className="space-y-3">
          {q.data.results.map((s) => (
            <li key={s.id}>
              <Card className="space-y-3 p-4">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <Badge className="bg-warning/15 text-warning">{s.motif}</Badge>
                  <span className="text-muted">{LIBELLE_CIBLE[s.cible.type]} de <strong>{s.cible.auteur ?? "—"}</strong></span>
                  <span className="text-xs text-subtle">· signalé par {s.signale_par ?? "un membre"} le {formatDateTime(s.created_at)}</span>
                </div>
                {s.cible.texte && <blockquote className="rounded-lg border-l-4 border-border bg-surface-muted px-3 py-2 text-sm whitespace-pre-line">{s.cible.texte}</blockquote>}
                {s.details && <p className="text-sm text-muted">Précision : {s.details}</p>}
                {s.statut !== "ouvert" && <p className="text-xs text-subtle">{s.statut_label}{s.traite_par ? ` par ${s.traite_par}` : ""}{s.decision ? ` — ${s.decision}` : ""}</p>}
                {s.decidable && (
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" variant="outline" onClick={() => decider(s, "rejeter").catch((e) => toast.error(e.message))}><ShieldCheck /> Sans suite</Button>
                    {s.cible.type !== "utilisateur" && (
                      <Button size="sm" className="bg-danger text-white" onClick={() => setCible(s)}>
                        <EyeOff /> {s.cible.type === "message" ? "Supprimer le message" : "Masquer le contenu"}
                      </Button>
                    )}
                  </div>
                )}
              </Card>
            </li>
          ))}
        </ul>
      )}
      <MotifDialog titre={cible?.cible.type === "message" ? "Supprimer le message signalé (définitif pour tous les participants)" : "Masquer le contenu signalé"} open={!!cible} onClose={() => setCible(null)}
        onValider={async (motif) => { await decider(cible!, "masquer", motif); setCible(null); }} />
    </div>
  );
}

export function PublicationsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const list = useListParams({ ordering: "-date", pageSize: preferredPageSize() });
  const [cible, setCible] = useState<PublicationModeration | null>(null);
  const q = useQuery({
    queryKey: ["mod-publications", list.query.toString()],
    queryFn: ({ signal }) => api<Page<PublicationModeration>>(`/console/communaute/publications/?${list.query}`, { signal }),
    placeholderData: keepPreviousData,
  });
  const moderer = async (p: PublicationModeration, masque: boolean, motif = "") => {
    await api(`/console/communaute/publications/${p.id}/`, { method: "PATCH", body: { masque, motif } });
    qc.invalidateQueries({ queryKey: ["mod-publications"] });
    toast.success(masque ? "Publication masquée." : "Publication rétablie.");
  };
  const columns = useMemo<ColumnDef<PublicationModeration, unknown>[]>(() => [
    {
      id: "texte", header: "Publication",
      cell: ({ row: { original: p } }) => (
        <div className="max-w-xl min-w-0">
          <p className={cn("line-clamp-2 text-foreground", p.masque && "line-through opacity-60")}>{p.texte || <em className="text-subtle">Photo(s) seule(s)</em>}</p>
          <p className="truncate text-xs text-subtle">{p.auteur}{p.groupe ? ` · ${p.groupe}` : ""}{p.eglise ? ` · ${p.eglise}` : ""}{p.images ? ` · ${p.images} photo(s)` : ""}</p>
        </div>
      ),
    },
    { id: "date", header: "Date", meta: { sortKey: "date", hideBelow: "md" }, cell: ({ row }) => formatDateTime(row.original.created_at) },
    { id: "signalements", header: "Signalements", meta: { sortKey: "signalements", align: "right" }, cell: ({ row }) => row.original.signalements },
    {
      id: "etat", header: "État",
      cell: ({ row: { original: p } }) => p.moderable ? (
        p.masque
          ? <Button size="sm" variant="outline" onClick={(e) => { e.stopPropagation(); moderer(p, false).catch((er) => toast.error(er.message)); }}><ShieldCheck /> Rétablir</Button>
          : <Button size="sm" variant="ghost" className="text-danger" onClick={(e) => { e.stopPropagation(); setCible(p); }}><ShieldX /> Masquer</Button>
      ) : <Badge>{p.masque ? "Masquée" : "Publiée"}</Badge>,
    },
  // eslint-disable-next-line react-hooks/exhaustive-deps
  ], []);
  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Publications</h1>
        <p className="text-sm text-muted">Fil communautaire de votre périmètre.</p>
      </div>
      <div className="flex flex-wrap gap-2" role="search">
        <div className="relative min-w-56 flex-1 sm:max-w-xs">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" aria-hidden />
          <Input value={list.search} onChange={(e) => list.setSearch(e.target.value)} placeholder="Texte ou auteur…" aria-label="Rechercher une publication" className="h-9 pl-9" />
        </div>
        <Select aria-label="État" value={list.get("masque")} onChange={(e) => list.setFilter("masque", e.target.value)}>
          <option value="">Publiées et masquées</option>
          <option value="0">Publiées</option>
          <option value="1">Masquées</option>
        </Select>
      </div>
      {q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : (
        <DataTable columns={columns} page={q.data} loading={q.isFetching} ordering={list.ordering} onOrdering={list.setOrdering}
          onPage={list.setPage} pageSize={list.pageSize} onPageSize={list.setPageSize} empty={<EmptyState title="Aucune publication" />} />
      )}
      <MotifDialog titre="Masquer la publication" open={!!cible} onClose={() => setCible(null)}
        onValider={async (motif) => { await moderer(cible!, true, motif); setCible(null); }} />
    </div>
  );
}

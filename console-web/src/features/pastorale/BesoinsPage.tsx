import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { AlertTriangle, Clock, Search, UserX } from "lucide-react";
import { useMemo, useState } from "react";
import { DataTable, type Page } from "@/components/data/DataTable";
import { FidelePicker } from "@/components/data/FidelePicker";
import { preferredPageSize, useListParams } from "@/components/data/useListParams";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/field";
import { Badge, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import type { Ref } from "@/lib/types";
import { cn, formatDateTime } from "@/lib/utils";

/** Signalements de besoins (décès, maladie, voyage, aide sociale, conseil) envoyés depuis l'application. */
type Personne = { id: number; name: string; eglise: string | null };
type BesoinLigne = {
  id: number; titre: string; categorie: string | null; gravite: string; gravite_label: string;
  statut: string; statut_label: string; eglise: string | null; auteur: Personne | null; assigne: Personne | null;
  echeance: string | null; en_retard: boolean; date: string; resolu_le: string | null;
};
type BesoinDetail = BesoinLigne & {
  description: string; notes: string; droits: { traiter: boolean };
  historique: { id: number; type: string; type_label: string; auteur: Personne | null; message: string; date: string }[];
};
type ListeBesoins = Page<BesoinLigne> & {
  compteurs: { ouverts: number; en_retard: number; critiques: number; non_assignes: number };
  statuts: Ref[]; gravites: { id: string; name: string }[]; categories: Ref[];
};

const STATUT_STYLE: Record<string, string> = {
  OPEN: "bg-univ-communaute/12 text-univ-communaute", WIP: "bg-univ-spirituel/12 text-univ-spirituel",
  HOLD: "bg-warning/15 text-warning", DONE: "bg-success/15 text-success", CANC: "bg-surface-muted text-muted",
};
const GRAVITE_STYLE: Record<string, string> = {
  LOW: "bg-surface-muted text-muted", MED: "bg-univ-communaute/12 text-univ-communaute",
  HIGH: "bg-univ-entraide/15 text-univ-entraide", CRIT: "bg-danger/15 text-danger",
};

function BesoinDialog({ id, onClose }: { id: number; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["besoin", id], queryFn: () => api<BesoinDetail>(`/console/besoins/${id}/`) });
  const [envoi, setEnvoi] = useState(false);
  const [statut, setStatut] = useState<string | null>(null);
  const [notes, setNotes] = useState<string | null>(null);
  const [commentaire, setCommentaire] = useState("");
  const [echeance, setEcheance] = useState<string | null>(null);
  const b = q.data;

  const enregistrer = async (corps: Record<string, unknown>, message: string) => {
    setEnvoi(true);
    try {
      await api(`/console/besoins/${id}/`, { method: "PATCH", body: corps });
      toast.success(message);
      setCommentaire("");
      qc.invalidateQueries({ queryKey: ["besoin", id] });
      qc.invalidateQueries({ queryKey: ["besoins"] });
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Enregistrement impossible.");
    } finally {
      setEnvoi(false);
    }
  };

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-2xl" title={b?.titre ?? "Signalement"}
      description={b ? `${b.categorie ?? "Sans catégorie"} · ${b.auteur?.name ?? ""}${b.eglise ? ` · ${b.eglise}` : ""} · ${formatDateTime(b.date)}` : undefined}>
      {q.isPending ? <Skeleton className="h-48" /> : q.isError ? <ErrorState message={q.error.message} /> : b && (
        <div className="space-y-5">
          <div className="flex flex-wrap gap-2">
            <Badge className={STATUT_STYLE[b.statut]}>{b.statut_label}</Badge>
            <Badge className={GRAVITE_STYLE[b.gravite]}>Gravité : {b.gravite_label}</Badge>
            {b.en_retard && <Badge className="bg-danger/15 text-danger">En retard</Badge>}
          </div>
          <p className="text-sm whitespace-pre-line">{b.description}</p>

          {b.droits.traiter ? (
            <div className="space-y-4 rounded-2xl border border-border bg-surface-muted/50 p-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Statut">
                  {(p) => (
                    <Select {...p} value={statut ?? b.statut} onChange={(e) => setStatut(e.target.value)} className="h-10 w-full">
                      {q.data && ["OPEN", "WIP", "HOLD", "DONE", "CANC"].map((s) => (
                        <option key={s} value={s}>{{ OPEN: "Ouvert", WIP: "En cours", HOLD: "En attente", DONE: "Résolu", CANC: "Annulé" }[s]}</option>
                      ))}
                    </Select>
                  )}
                </Field>
                <Field label="Échéance">
                  {(p) => <Input {...p} type="date" value={echeance ?? b.echeance ?? ""} onChange={(e) => setEcheance(e.target.value)} />}
                </Field>
              </div>
              <Field label="Notes de résolution">
                {(p) => <Textarea {...p} rows={3} value={notes ?? b.notes} onChange={(e) => setNotes(e.target.value)} placeholder="Ce qui a été fait, suite donnée…" />}
              </Field>
              <div className="flex justify-end">
                <Button disabled={envoi} onClick={() => enregistrer(
                  { statut: statut ?? b.statut, notes: notes ?? b.notes, echeance: (echeance ?? b.echeance) || null },
                  "Signalement mis à jour.")}>
                  Enregistrer
                </Button>
              </div>
              <FidelePicker label="Responsable du suivi" value={b.assigne ? { id: b.assigne.id, name: b.assigne.name } : null}
                onChange={(r) => enregistrer({ assigne: r ? r.id : null }, r ? `Assigné à ${r.name}.` : "Assignation retirée.")} />
              <div className="space-y-2">
                <Field label="Ajouter un commentaire">
                  {(p) => <Textarea {...p} rows={2} value={commentaire} onChange={(e) => setCommentaire(e.target.value)} />}
                </Field>
                <div className="flex justify-end">
                  <Button variant="outline" disabled={envoi || !commentaire.trim()} onClick={() => enregistrer({ commentaire }, "Commentaire ajouté.")}>
                    Commenter
                  </Button>
                </div>
              </div>
            </div>
          ) : (
            b.notes && <p className="rounded-lg bg-surface-muted px-3 py-2 text-sm whitespace-pre-line">{b.notes}</p>
          )}

          <div>
            <h3 className="mb-2 text-sm font-semibold">Historique</h3>
            {b.historique.length === 0 ? <p className="text-sm text-muted">Aucune action pour l'instant.</p> : (
              <ul className="space-y-2">
                {b.historique.map((a) => (
                  <li key={a.id} className="rounded-lg border border-border px-3 py-2">
                    <p className="text-xs text-subtle">{a.type_label} · {a.auteur?.name ?? "—"} · {formatDateTime(a.date)}</p>
                    {a.message && <p className="mt-1 text-sm whitespace-pre-line">{a.message}</p>}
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

function Compteur({ label, valeur, Icon, ton, actif, onClick }: {
  label: string; valeur?: number; Icon: typeof Clock; ton: string; actif: boolean; onClick: () => void;
}) {
  return (
    <button type="button" onClick={onClick} aria-pressed={actif}
      className={cn("flex items-center gap-3 rounded-(--radius-card) border border-border bg-surface p-4 text-left shadow-(--shadow-card) transition hover:border-ring",
        actif && "border-ring ring-2 ring-ring/30")}>
      <span className="grid size-10 place-items-center rounded-2xl" style={{ background: `color-mix(in srgb, ${ton} 14%, transparent)`, color: ton }}>
        <Icon className="size-5" aria-hidden />
      </span>
      <span>
        <span className="block text-2xl font-bold tabular-nums text-foreground">{valeur ?? "—"}</span>
        <span className="block text-xs text-muted">{label}</span>
      </span>
    </button>
  );
}

export function BesoinsPage() {
  const list = useListParams({ ordering: "-date", pageSize: preferredPageSize() });
  const [ouvert, setOuvert] = useState<number | null>(null);
  const q = useQuery({
    queryKey: ["besoins", list.query.toString()],
    queryFn: ({ signal }) => api<ListeBesoins>(`/console/besoins/?${list.query}`, { signal }),
    placeholderData: keepPreviousData,
  });
  const c = q.data?.compteurs;
  const raccourci = (cle: string, valeur: string) => () => list.setFilter(cle, list.get(cle) === valeur ? "" : valeur);

  const columns = useMemo<ColumnDef<BesoinLigne, unknown>[]>(() => [
    {
      id: "titre", header: "Signalement",
      cell: ({ row: { original: b } }) => (
        <div className="min-w-0">
          <p className="truncate font-medium text-foreground">{b.titre}</p>
          <p className="truncate text-xs text-subtle">{b.auteur?.name}{b.eglise ? ` · ${b.eglise}` : ""}{b.categorie ? ` · ${b.categorie}` : ""}</p>
        </div>
      ),
    },
    { id: "gravite", header: "Gravité", meta: { sortKey: "gravite", hideBelow: "md" }, cell: ({ row }) => <Badge className={GRAVITE_STYLE[row.original.gravite]}>{row.original.gravite_label}</Badge> },
    { id: "assigne", header: "Suivi par", meta: { hideBelow: "lg" }, cell: ({ row }) => row.original.assigne?.name ?? <span className="text-subtle">Non assigné</span> },
    {
      id: "echeance", header: "Échéance", meta: { sortKey: "echeance", hideBelow: "md" },
      cell: ({ row }) => row.original.echeance
        ? <span className={cn(row.original.en_retard && "font-medium text-danger")}>{new Date(row.original.echeance).toLocaleDateString("fr-FR")}</span>
        : "—",
    },
    { id: "date", header: "Reçu le", meta: { sortKey: "date", hideBelow: "lg" }, cell: ({ row }) => formatDateTime(row.original.date) },
    { id: "statut", header: "Statut", cell: ({ row }) => <Badge className={STATUT_STYLE[row.original.statut]}>{row.original.statut_label}</Badge> },
  ], []);

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><AlertTriangle className="size-5 text-primary" /> Signalements de besoins</h1>
        <p className="text-sm text-muted">Décès, maladie, voyage, aide sociale ou conseil signalés depuis l'application. Accès pastoral confidentiel.</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Compteur label="À traiter" valeur={c?.ouverts} Icon={Clock} ton="var(--color-univ-communaute)" actif={list.get("statut") === "ouverts"} onClick={raccourci("statut", "ouverts")} />
        <Compteur label="En retard" valeur={c?.en_retard} Icon={AlertTriangle} ton="var(--color-univ-entraide)" actif={list.get("retard") === "1"} onClick={raccourci("retard", "1")} />
        <Compteur label="Critiques ouverts" valeur={c?.critiques} Icon={AlertTriangle} ton="var(--color-danger)" actif={list.get("gravite") === "CRIT"} onClick={raccourci("gravite", "CRIT")} />
        <Compteur label="Sans responsable" valeur={c?.non_assignes} Icon={UserX} ton="var(--color-univ-spirituel)" actif={list.get("assigne") === "aucun"} onClick={raccourci("assigne", "aucun")} />
      </div>
      <div className="flex flex-wrap gap-2" role="search">
        <div className="relative min-w-56 flex-1 sm:max-w-xs">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" aria-hidden />
          <Input value={list.search} onChange={(e) => list.setSearch(e.target.value)} placeholder="Titre ou description…" aria-label="Rechercher un signalement" className="h-9 pl-9" />
        </div>
        <Select aria-label="Statut" value={list.get("statut")} onChange={(e) => list.setFilter("statut", e.target.value)}>
          <option value="">Tous les statuts</option>
          <option value="ouverts">À traiter (ouverts, en cours, en attente)</option>
          {q.data?.statuts.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select>
        <Select aria-label="Gravité" value={list.get("gravite")} onChange={(e) => list.setFilter("gravite", e.target.value)}>
          <option value="">Toutes gravités</option>
          {q.data?.gravites.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
        </Select>
        <Select aria-label="Catégorie" value={list.get("categorie")} onChange={(e) => list.setFilter("categorie", e.target.value)}>
          <option value="">Toutes les catégories</option>
          {q.data?.categories.map((cat) => <option key={cat.id} value={cat.id}>{cat.name}</option>)}
        </Select>
        <Select aria-label="Responsable" value={list.get("assigne")} onChange={(e) => list.setFilter("assigne", e.target.value)}>
          <option value="">Tous les responsables</option>
          <option value="moi">Suivis par moi</option>
          <option value="aucun">Sans responsable</option>
        </Select>
      </div>
      {q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : (
        <DataTable columns={columns} page={q.data} loading={q.isFetching} ordering={list.ordering} onOrdering={list.setOrdering}
          onPage={list.setPage} pageSize={list.pageSize} onPageSize={list.setPageSize}
          onRowClick={(b) => setOuvert(b.id)} rowLabel={(b) => `Ouvrir ${b.titre}`}
          empty={<EmptyState title="Aucun signalement">Les besoins signalés depuis l'application apparaîtront ici.</EmptyState>} />
      )}
      {ouvert !== null && <BesoinDialog id={ouvert} onClose={() => setOuvert(null)} />}
    </div>
  );
}

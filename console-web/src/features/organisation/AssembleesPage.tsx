import { zodResolver } from "@hookform/resolvers/zod";
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { MapPin, Plus, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { DataTable, type Page } from "@/components/data/DataTable";
import { preferredPageSize, useListParams } from "@/components/data/useListParams";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/features/auth/session";
import { api, ApiError } from "@/lib/api";
import type { AssembleeLigne } from "@/lib/types";
import { formatNumber } from "@/lib/utils";
import { z } from "@/lib/zod";

const coord = (min: number, max: number) =>
  z.string().trim().refine((v) => v === "" || (!Number.isNaN(Number(v)) && Number(v) >= min && Number(v) <= max), `Valeur entre ${min} et ${max}.`);
const schema = z
  .object({
    name: z.string().trim().min(2, "Le nom est obligatoire."),
    ville: z.string().trim(),
    pasteur: z.string().trim(),
    latitude: coord(-90, 90),
    longitude: coord(-180, 180),
  })
  .refine((v) => (v.latitude === "") === (v.longitude === ""), { message: "Latitude et longitude vont ensemble.", path: ["longitude"] });
type Valeurs = z.infer<typeof schema>;

function AssembleeDialog({ assemblee, open, onOpenChange }: { assemblee: AssembleeLigne | null; open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [erreur, setErreur] = useState<string | null>(null);
  const { register, handleSubmit, reset, formState } = useForm<Valeurs>({ resolver: zodResolver(schema) });
  useEffect(() => {
    if (open) {
      setErreur(null);
      reset({
        name: assemblee?.name ?? "", ville: assemblee?.ville ?? "", pasteur: assemblee?.pasteur ?? "",
        latitude: assemblee?.latitude?.toString() ?? "", longitude: assemblee?.longitude?.toString() ?? "",
      });
    }
  }, [open, assemblee, reset]);
  const e = formState.errors;

  const envoyer = handleSubmit(async (v) => {
    const body = { ...v, latitude: v.latitude === "" ? null : Number(v.latitude), longitude: v.longitude === "" ? null : Number(v.longitude) };
    try {
      await api(assemblee ? `/console/assemblees/${assemblee.id}/` : "/console/assemblees/", { method: assemblee ? "PATCH" : "POST", body });
      qc.invalidateQueries({ queryKey: ["assemblees"] });
      qc.invalidateQueries({ queryKey: ["referentiels"] });
      toast.success(assemblee ? "Assemblée enregistrée." : "Assemblée créée.");
      onOpenChange(false);
    } catch (err) {
      setErreur(err instanceof ApiError ? Object.values(err.fields)[0] ?? err.message : (err as Error).message);
    }
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={assemblee ? `Modifier — ${assemblee.name}` : "Nouvelle assemblée"}
      footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button onClick={envoyer} disabled={formState.isSubmitting}>Enregistrer</Button></>}>
      <form onSubmit={envoyer} className="grid gap-4 sm:grid-cols-2">
        <Field label="Nom" required error={e.name?.message} className="sm:col-span-2">{(p) => <Input {...p} {...register("name")} />}</Field>
        <Field label="Ville" error={e.ville?.message}>{(p) => <Input {...p} {...register("ville")} />}</Field>
        <Field label="Pasteur" error={e.pasteur?.message}>{(p) => <Input {...p} {...register("pasteur")} />}</Field>
        <Field label="Latitude" error={e.latitude?.message} hint="Ex. 5.3364">{(p) => <Input {...p} inputMode="decimal" {...register("latitude")} />}</Field>
        <Field label="Longitude" error={e.longitude?.message} hint="Ex. -4.0267">{(p) => <Input {...p} inputMode="decimal" {...register("longitude")} />}</Field>
        {erreur && <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger sm:col-span-2">{erreur}</p>}
      </form>
    </Dialog>
  );
}

export function AssembleesPage() {
  const { data: session } = useSession();
  const list = useListParams({ ordering: "name", pageSize: preferredPageSize() });
  const [edition, setEdition] = useState<{ open: boolean; assemblee: AssembleeLigne | null }>({ open: false, assemblee: null });
  const q = useQuery({
    queryKey: ["assemblees", list.query.toString()],
    queryFn: ({ signal }) => api<Page<AssembleeLigne>>(`/console/assemblees/?${list.query}`, { signal }),
    placeholderData: keepPreviousData,
  });
  const peutCreer = session?.permissions["organisation.create"] === "all";

  const columns = useMemo<ColumnDef<AssembleeLigne, unknown>[]>(() => [
    { id: "name", header: "Assemblée", meta: { sortKey: "name" }, cell: ({ row }) => <span className="font-medium text-foreground">{row.original.name}</span> },
    { id: "ville", header: "Ville", meta: { sortKey: "ville", hideBelow: "md" }, cell: ({ row }) => row.original.ville || "—" },
    { id: "pasteur", header: "Pasteur", meta: { hideBelow: "lg" }, cell: ({ row }) => row.original.pasteur || "—" },
    {
      id: "geo", header: "Carte", meta: { hideBelow: "md" },
      cell: ({ row }) => row.original.latitude !== null
        ? <span className="inline-flex items-center gap-1 text-success"><MapPin className="size-3.5" /> Localisée</span>
        : <span className="text-subtle">Non localisée</span>,
    },
    { id: "fideles", header: "Fidèles", meta: { sortKey: "fideles", align: "right" }, cell: ({ row }) => formatNumber(row.original.fideles) },
  ], []);

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Assemblées</h1>
          <p className="text-sm text-muted">Les assemblées de votre périmètre. Régions et districts viendront avec la structure organisationnelle validée.</p>
        </div>
        {peutCreer && <Button onClick={() => setEdition({ open: true, assemblee: null })}><Plus /> Nouvelle assemblée</Button>}
      </div>
      <div className="relative max-w-sm" role="search">
        <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" aria-hidden />
        <Input value={list.search} onChange={(e) => list.setSearch(e.target.value)} placeholder="Nom, ville, pasteur…" aria-label="Rechercher une assemblée" className="h-9 pl-9" />
      </div>
      {q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : (
        <DataTable columns={columns} page={q.data} loading={q.isFetching} ordering={list.ordering} onOrdering={list.setOrdering}
          onPage={list.setPage} pageSize={list.pageSize} onPageSize={list.setPageSize}
          onRowClick={(a) => a.droits.update && setEdition({ open: true, assemblee: a })}
          rowLabel={(a) => (a.droits.update ? `Modifier ${a.name}` : a.name)}
          empty={<EmptyState title="Aucune assemblée trouvée" />} />
      )}
      <AssembleeDialog open={edition.open} assemblee={edition.assemblee} onOpenChange={(o) => setEdition((s) => ({ ...s, open: o }))} />
    </div>
  );
}

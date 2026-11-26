import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Plus, Search, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { DataTable, type Page } from "@/components/data/DataTable";
import { preferredPageSize, useListParams } from "@/components/data/useListParams";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Badge, Input, Select } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/features/auth/session";
import { api } from "@/lib/api";
import { useReferentiels } from "@/lib/queries";
import type { Attribution, Role } from "@/lib/types";
import { formatDate } from "@/lib/utils";
import { usePeutGerer } from "./RolesPage";

type Utilisateur = { id: number; name: string; email: string; eglise: string | null };

function NouvelleAttribution({ open, onOpenChange, roles }: { open: boolean; onOpenChange: (o: boolean) => void; roles: Role[] }) {
  const qc = useQueryClient();
  const toast = useToast();
  const ref = useReferentiels();
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  const [user, setUser] = useState<Utilisateur | null>(null);
  const [roleId, setRoleId] = useState("");
  const [eglise, setEglise] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(q.trim()), 300);
    return () => clearTimeout(t);
  }, [q]);
  useEffect(() => {
    if (open) { setQ(""); setUser(null); setRoleId(""); setEglise(""); setErreur(null); }
  }, [open]);
  const users = useQuery({
    queryKey: ["utilisateurs", debounced],
    queryFn: () => api<Utilisateur[]>(`/console/parametres/utilisateurs/?q=${encodeURIComponent(debounced)}`),
    enabled: debounced.length >= 2 && !user,
  });
  const role = roles.find((r) => String(r.id) === roleId);

  const envoyer = async () => {
    setErreur(null);
    if (!user || !role) return setErreur("Choisissez la personne et le rôle.");
    if (role.portee === "assemblee" && !eglise) return setErreur("Ce rôle s'exerce sur une assemblée : choisissez-la.");
    try {
      await api("/console/parametres/attributions/", {
        method: "POST",
        body: { user: user.id, role: role.id, eglise: role.portee === "assemblee" ? Number(eglise) : null },
      });
      qc.invalidateQueries({ queryKey: ["attributions"] });
      qc.invalidateQueries({ queryKey: ["roles"] });
      toast.success(`${role.name} attribué à ${user.name}.`);
      onOpenChange(false);
    } catch (e) {
      setErreur((e as Error).message);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Attribuer un rôle"
      description="La personne doit déjà avoir un compte Alliance Connect. Vous ne pouvez pas modifier vos propres droits."
      footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button onClick={envoyer}>Attribuer</Button></>}>
      <div className="space-y-4">
        {user ? (
          <div className="flex items-center justify-between rounded-lg border border-border px-3 py-2 text-sm">
            <span><span className="font-medium">{user.name}</span> <span className="text-subtle">{user.email}</span></span>
            <button type="button" aria-label="Changer de personne" onClick={() => setUser(null)}><X className="size-4 text-subtle" /></button>
          </div>
        ) : (
          <Field label="Personne" required hint="Nom ou e-mail, 2 lettres minimum">
            {(p) => (
              <div className="relative">
                <Input {...p} value={q} onChange={(e) => setQ(e.target.value)} autoComplete="off" placeholder="Rechercher…" />
                {users.data && debounced.length >= 2 && (
                  <ul className="absolute z-10 mt-1 max-h-56 w-full overflow-y-auto rounded-lg border border-border bg-surface p-1 shadow-lg">
                    {users.data.length === 0 && <li className="px-3 py-2 text-sm text-muted">Aucun compte trouvé</li>}
                    {users.data.map((u) => (
                      <li key={u.id}>
                        <button type="button" className="w-full rounded-md px-3 py-1.5 text-left text-sm hover:bg-surface-muted" onClick={() => setUser(u)}>
                          {u.name} <span className="text-xs text-subtle">{u.email}{u.eglise ? ` · ${u.eglise}` : ""}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </Field>
        )}
        <Field label="Rôle" required>
          {(p) => (
            <Select {...p} className="h-10 w-full" value={roleId} onChange={(e) => setRoleId(e.target.value)}>
              <option value="">Choisir…</option>
              {roles.filter((r) => r.is_active).map((r) => <option key={r.id} value={r.id}>{r.name} ({r.portee === "national" ? "national" : "par assemblée"})</option>)}
            </Select>
          )}
        </Field>
        {role?.portee === "assemblee" && (
          <Field label="Assemblée" required>
            {(p) => (
              <Select {...p} className="h-10 w-full" value={eglise} onChange={(e) => setEglise(e.target.value)}>
                <option value="">Choisir…</option>
                {ref.data?.eglises.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
              </Select>
            )}
          </Field>
        )}
        {erreur && <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">{erreur}</p>}
      </div>
    </Dialog>
  );
}

export function AttributionsPage() {
  const gerer = usePeutGerer();
  const { data: session } = useSession();
  const qc = useQueryClient();
  const toast = useToast();
  const ref = useReferentiels();
  const list = useListParams({ ordering: "-created_at", pageSize: preferredPageSize() });
  const roles = useQuery({ queryKey: ["roles"], queryFn: () => api<Role[]>("/console/parametres/roles/") });
  const q = useQuery({
    queryKey: ["attributions", list.query.toString()],
    queryFn: ({ signal }) => api<Page<Attribution>>(`/console/parametres/attributions/?${list.query}`, { signal }),
    placeholderData: keepPreviousData,
  });
  const [creation, setCreation] = useState(false);
  const [bascule, setBascule] = useState<Attribution | null>(null);

  const columns = useMemo<ColumnDef<Attribution, unknown>[]>(() => [
    {
      id: "utilisateur", header: "Personne", meta: { sortKey: "utilisateur" },
      cell: ({ row: { original: a } }) => <div><p className="font-medium text-foreground">{a.utilisateur.name}</p><p className="text-xs text-subtle">{a.utilisateur.email}</p></div>,
    },
    { id: "role", header: "Rôle", meta: { sortKey: "role" }, cell: ({ row }) => row.original.role_nom },
    { id: "eglise", header: "Portée", meta: { sortKey: "eglise", hideBelow: "md" }, cell: ({ row }) => row.original.eglise_nom },
    {
      id: "etat", header: "État",
      cell: ({ row }) => row.original.is_active ? <Badge>Active</Badge> : <Badge className="bg-surface-muted text-subtle">Inactive</Badge>,
    },
    { id: "created_at", header: "Depuis", meta: { sortKey: "created_at", hideBelow: "lg" }, cell: ({ row }) => `${formatDate(row.original.created_at)}${row.original.cree_par ? ` · ${row.original.cree_par}` : ""}` },
    {
      id: "actions", header: () => <span className="sr-only">Actions</span>,
      cell: ({ row: { original: a } }) => gerer && a.utilisateur.id !== session?.user.id && (
        <Button size="sm" variant="ghost" onClick={(e) => { e.stopPropagation(); setBascule(a); }}>{a.is_active ? "Désactiver" : "Réactiver"}</Button>
      ),
    },
  ], [gerer, session?.user.id]);

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Attributions</h1>
          <p className="text-sm text-muted">Qui exerce quel rôle, et sur quelle assemblée.</p>
        </div>
        {gerer && roles.data && <Button onClick={() => setCreation(true)}><Plus /> Attribuer un rôle</Button>}
      </div>
      <div className="flex flex-wrap gap-2" role="search">
        <div className="relative min-w-56 flex-1 sm:max-w-xs">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" aria-hidden />
          <Input value={list.search} onChange={(e) => list.setSearch(e.target.value)} placeholder="Nom ou e-mail…" aria-label="Rechercher" className="h-9 pl-9" />
        </div>
        <Select aria-label="Rôle" value={list.get("role")} onChange={(e) => list.setFilter("role", e.target.value)}>
          <option value="">Tous les rôles</option>
          {roles.data?.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
        </Select>
        <Select aria-label="Assemblée" value={list.get("eglise")} onChange={(e) => list.setFilter("eglise", e.target.value)}>
          <option value="">Toutes les portées</option>
          {ref.data?.eglises.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
        </Select>
        <Select aria-label="État" value={list.get("actif")} onChange={(e) => list.setFilter("actif", e.target.value)}>
          <option value="">Actives et inactives</option>
          <option value="1">Actives</option>
          <option value="0">Inactives</option>
        </Select>
      </div>
      {q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : (
        <DataTable columns={columns} page={q.data} loading={q.isFetching} ordering={list.ordering} onOrdering={list.setOrdering}
          onPage={list.setPage} pageSize={list.pageSize} onPageSize={list.setPageSize}
          empty={<EmptyState title="Aucune attribution">Les comptes staff sans rôle utilisent l'accès transitoire.</EmptyState>} />
      )}
      {roles.data && <NouvelleAttribution open={creation} onOpenChange={setCreation} roles={roles.data} />}
      <ConfirmDialog
        open={!!bascule}
        onOpenChange={(o) => !o && setBascule(null)}
        danger={bascule?.is_active}
        title={bascule?.is_active ? "Désactiver cette attribution ?" : "Réactiver cette attribution ?"}
        message={bascule && <><strong>{bascule.utilisateur.name}</strong> — {bascule.role_nom} ({bascule.eglise_nom}). {bascule.is_active ? "Ses droits correspondants sont retirés immédiatement." : "Ses droits sont rétablis."}</>}
        confirmLabel={bascule?.is_active ? "Désactiver" : "Réactiver"}
        onConfirm={async () => {
          await api(`/console/parametres/attributions/${bascule!.id}/`, { method: "PATCH", body: { is_active: !bascule!.is_active } });
          qc.invalidateQueries({ queryKey: ["attributions"] });
          qc.invalidateQueries({ queryKey: ["roles"] });
          toast.success("Attribution mise à jour.");
        }}
      />
    </div>
  );
}

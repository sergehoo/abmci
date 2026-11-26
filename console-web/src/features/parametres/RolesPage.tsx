import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Switch, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/features/auth/session";
import { api, ApiError } from "@/lib/api";
import type { Role } from "@/lib/types";
import { cn } from "@/lib/utils";

type Catalogue = { modules: { code: string; label: string }[]; actions: { code: string; label: string }[] };

export function usePeutGerer() {
  const { data } = useSession();
  return data?.permissions["parametres.manage"] === "all";
}

function RoleDialog({ role, open, onOpenChange, catalogue }: { role: Role | null; open: boolean; onOpenChange: (o: boolean) => void; catalogue: Catalogue }) {
  const qc = useQueryClient();
  const toast = useToast();
  const gerer = usePeutGerer();
  const [form, setForm] = useState({ code: "", name: "", description: "", portee: "assemblee", is_active: true, permissions: new Set<string>() });
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  useEffect(() => {
    if (open) {
      setErreur(null);
      setForm({
        code: role?.code ?? "", name: role?.name ?? "", description: role?.description ?? "", portee: role?.portee ?? "assemblee",
        is_active: role?.is_active ?? true, permissions: new Set(role?.permissions ?? []),
      });
    }
  }, [open, role]);

  const basculer = (p: string) => setForm((f) => {
    const s = new Set(f.permissions);
    if (s.has(p)) s.delete(p); else s.add(p);
    return { ...f, permissions: s };
  });
  const ligne = (m: string) => {
    const toutes = catalogue.actions.every((a) => form.permissions.has(`${m}.${a.code}`));
    setForm((f) => {
      const s = new Set(f.permissions);
      catalogue.actions.forEach((a) => (toutes ? s.delete(`${m}.${a.code}`) : s.add(`${m}.${a.code}`)));
      return { ...f, permissions: s };
    });
  };

  const envoyer = async () => {
    setPending(true);
    setErreur(null);
    try {
      const body = { ...form, permissions: [...form.permissions] };
      await api(role ? `/console/parametres/roles/${role.id}/` : "/console/parametres/roles/", { method: role ? "PATCH" : "POST", body });
      qc.invalidateQueries({ queryKey: ["roles"] });
      qc.invalidateQueries({ queryKey: ["session"] });
      toast.success("Rôle enregistré.");
      onOpenChange(false);
    } catch (e) {
      setErreur(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message);
    } finally {
      setPending(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange} className="max-w-4xl" title={role ? `Rôle — ${role.name}` : "Nouveau rôle"}
      description="Chaque case autorise une action dans un module ; la portée limite le rôle à une assemblée ou au niveau national."
      footer={gerer ? <><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button onClick={envoyer} disabled={pending}>Enregistrer</Button></> : undefined}>
      <fieldset disabled={!gerer} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Nom" required>{(p) => <Input {...p} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}</Field>
          <Field label="Code" required hint={role ? "Non modifiable" : "Minuscules, sans espace"}>
            {(p) => <Input {...p} value={form.code} disabled={!!role} onChange={(e) => setForm({ ...form, code: e.target.value })} />}
          </Field>
          <Field label="Portée" hint={role && role.attributions > 0 ? "Fixée : rôle déjà attribué" : undefined}>
            {(p) => (
              <Select {...p} className="h-10 w-full" value={form.portee} disabled={!!role && role.attributions > 0} onChange={(e) => setForm({ ...form, portee: e.target.value })}>
                <option value="assemblee">Par assemblée</option>
                <option value="national">Nationale</option>
              </Select>
            )}
          </Field>
        </div>
        <Field label="Description">{(p) => <Textarea {...p} rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />}</Field>
        <div className="flex items-center gap-3 text-sm">
          <Switch checked={form.is_active} onChange={(v) => setForm({ ...form, is_active: v })} label="Rôle actif" disabled={!gerer} /> Rôle actif
        </div>
        <div className="overflow-x-auto rounded-lg border border-border">
          <table className="w-full text-sm">
            <caption className="sr-only">Permissions par module et par action</caption>
            <thead className="bg-surface-muted/60 text-xs text-subtle">
              <tr>
                <th scope="col" className="px-3 py-2 text-left font-medium">Module</th>
                {catalogue.actions.map((a) => <th key={a.code} scope="col" className="px-2 py-2 font-medium">{a.label}</th>)}
              </tr>
            </thead>
            <tbody>
              {catalogue.modules.map((m) => (
                <tr key={m.code} className="border-t border-border">
                  <th scope="row" className="px-3 py-1.5 text-left font-normal">
                    <button type="button" className="hover:text-primary" onClick={() => ligne(m.code)} title="Tout cocher / décocher">{m.label}</button>
                  </th>
                  {catalogue.actions.map((a) => {
                    const p = `${m.code}.${a.code}`;
                    return (
                      <td key={a.code} className="px-2 py-1.5 text-center">
                        <input type="checkbox" className="size-4 accent-(--primary)" checked={form.permissions.has(p)} onChange={() => basculer(p)}
                          aria-label={`${m.label} — ${a.label}`} />
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {form.permissions.has("pastorale.view") && form.portee === "national" && (
          <p className="text-xs text-warning">Attention : un accès pastoral national donne accès aux données confidentielles de toutes les assemblées.</p>
        )}
      </fieldset>
      {erreur && <p role="alert" className="mt-3 rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">{erreur}</p>}
    </Dialog>
  );
}

export function RolesPage() {
  const gerer = usePeutGerer();
  const roles = useQuery({ queryKey: ["roles"], queryFn: () => api<Role[]>("/console/parametres/roles/") });
  const catalogue = useQuery({ queryKey: ["catalogue"], queryFn: () => api<Catalogue>("/console/parametres/catalogue/"), staleTime: Infinity });
  const [edition, setEdition] = useState<{ open: boolean; role: Role | null }>({ open: false, role: null });

  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Rôles d'administration</h1>
          <p className="text-sm text-muted">Ensembles de permissions attribués aux responsables, par assemblée ou au niveau national.</p>
        </div>
        {gerer && <Button onClick={() => setEdition({ open: true, role: null })}><Plus /> Nouveau rôle</Button>}
      </div>
      {roles.isPending || catalogue.isPending ? <Skeleton className="h-64" /> : roles.isError ? (
        <ErrorState message={roles.error.message} onRetry={() => roles.refetch()} />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {roles.data.map((r) => (
            <Card key={r.id} className={cn("p-4", !r.is_active && "opacity-60")}>
              <button type="button" className="w-full text-left" onClick={() => setEdition({ open: true, role: r })} aria-label={`Ouvrir le rôle ${r.name}`}>
                <div className="flex items-start justify-between gap-2">
                  <p className="flex items-center gap-2 font-medium"><ShieldCheck className="size-4 text-primary" aria-hidden /> {r.name}</p>
                  <Badge>{r.portee === "national" ? "National" : "Par assemblée"}</Badge>
                </div>
                <p className="mt-1 line-clamp-2 text-sm text-muted">{r.description || "—"}</p>
                <p className="mt-2 text-xs text-subtle">
                  {r.permissions.length} permission{r.permissions.length > 1 ? "s" : ""} · {r.attributions} attribution{r.attributions > 1 ? "s" : ""} active{r.attributions > 1 ? "s" : ""}
                  {!r.is_active && " · désactivé"}
                </p>
              </button>
            </Card>
          ))}
        </div>
      )}
      {catalogue.data && <RoleDialog open={edition.open} role={edition.role} catalogue={catalogue.data} onOpenChange={(o) => setEdition((s) => ({ ...s, open: o }))} />}
    </div>
  );
}

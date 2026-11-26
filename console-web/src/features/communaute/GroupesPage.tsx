import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock, Plus, Users } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Switch, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/features/auth/session";
import { api, ApiError } from "@/lib/api";
import { can } from "@/lib/permissions";
import { useReferentiels } from "@/lib/queries";
import type { GroupeLigne } from "@/lib/types";
import { cn } from "@/lib/utils";

type Liste = { categories: { id: string; name: string }[]; results: GroupeLigne[] };
type Membre = { id: number; user: { id: number; name: string; email: string }; role: string; statut: string; created_at: string };

function GroupeDialog({ groupe, categories, open, onOpenChange }: { groupe: GroupeLigne | null; categories: { id: string; name: string }[]; open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const ref = useReferentiels();
  const { data: session } = useSession();
  const [g, setG] = useState({ nom: "", description: "", categorie: "autre", visibilite: "public", eglise: "", actif: true });
  const [erreur, setErreur] = useState<string | null>(null);
  useEffect(() => {
    if (open) {
      setErreur(null);
      setG({ nom: groupe?.nom ?? "", description: groupe?.description ?? "", categorie: groupe?.categorie ?? "autre", visibilite: groupe?.visibilite ?? "public",
        eglise: groupe?.eglise ? String(groupe.eglise.id) : (ref.data?.eglises_perimetre.length === 1 ? String(ref.data.eglises_perimetre[0].id) : ""), actif: groupe?.actif ?? true });
    }
  }, [open, groupe, ref.data]);
  const envoyer = async () => {
    if (g.nom.trim().length < 2) return setErreur("Le nom est obligatoire.");
    try {
      const body: Record<string, unknown> = { ...g, eglise: g.eglise ? Number(g.eglise) : null };
      if (groupe) delete body.eglise;
      await api(groupe ? `/console/communaute/groupes/${groupe.id}/` : "/console/communaute/groupes/", { method: groupe ? "PATCH" : "POST", body });
      qc.invalidateQueries({ queryKey: ["mod-groupes"] });
      toast.success(groupe ? "Groupe enregistré." : "Groupe créé.");
      onOpenChange(false);
    } catch (e) { setErreur(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message); }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={groupe ? `Groupe — ${groupe.nom}` : "Nouveau groupe"}
      footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button onClick={envoyer}>Enregistrer</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Nom" required className="sm:col-span-2">{(p) => <Input {...p} value={g.nom} onChange={(e) => setG({ ...g, nom: e.target.value })} />}</Field>
        <Field label="Catégorie">{(p) => <Select {...p} className="h-10 w-full" value={g.categorie} onChange={(e) => setG({ ...g, categorie: e.target.value })}>{categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>}</Field>
        <Field label="Adhésion">{(p) => <Select {...p} className="h-10 w-full" value={g.visibilite} onChange={(e) => setG({ ...g, visibilite: e.target.value })}><option value="public">Libre (groupe public)</option><option value="prive">Validée (groupe privé)</option></Select>}</Field>
        {!groupe && (
          <Field label="Portée" className="sm:col-span-2">
            {(p) => (
              <Select {...p} className="h-10 w-full" value={g.eglise} onChange={(e) => setG({ ...g, eglise: e.target.value })}>
                {session?.national && <option value="">Groupe national (toutes les assemblées)</option>}
                {ref.data?.eglises_perimetre.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
              </Select>
            )}
          </Field>
        )}
        <Field label="Description" className="sm:col-span-2">{(p) => <Textarea {...p} rows={3} value={g.description} onChange={(e) => setG({ ...g, description: e.target.value })} />}</Field>
        <div className="flex items-center gap-3 text-sm sm:col-span-2"><Switch checked={g.actif} onChange={(v) => setG({ ...g, actif: v })} label="Groupe actif" /> Groupe actif (visible dans l'application)</div>
        {erreur && <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger sm:col-span-2">{erreur}</p>}
      </div>
    </Dialog>
  );
}

function MembresDialog({ groupe, onClose }: { groupe: GroupeLigne; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["mod-membres", groupe.id], queryFn: () => api<Membre[]>(`/console/communaute/groupes/${groupe.id}/membres/`) });
  const maj = async (a: Membre, body: Record<string, unknown> | null) => {
    try {
      await api(`/console/communaute/adhesions/${a.id}/`, { method: body ? "PATCH" : "DELETE", body: body ?? undefined });
      qc.invalidateQueries({ queryKey: ["mod-membres", groupe.id] });
      qc.invalidateQueries({ queryKey: ["mod-groupes"] });
    } catch (e) { toast.error((e as Error).message); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={`Membres — ${groupe.nom}`} className="max-w-2xl">
      {q.isPending ? <Skeleton className="h-32" /> : q.isError ? <ErrorState message={q.error.message} /> : q.data.length === 0 ? <EmptyState title="Aucun membre" /> : (
        <ul className="divide-y divide-border">
          {q.data.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
              <span className="min-w-0 flex-1"><span className="font-medium">{a.user.name}</span> <span className="text-xs text-subtle">{a.user.email}</span></span>
              {a.statut === "en_attente" ? (
                <Button size="sm" onClick={() => maj(a, { statut: "actif" })}>Accepter</Button>
              ) : (
                <Select aria-label={`Rôle de ${a.user.name}`} value={a.role} onChange={(e) => maj(a, { role: e.target.value })}>
                  <option value="membre">Membre</option>
                  <option value="responsable">Responsable</option>
                </Select>
              )}
              <Button size="sm" variant="ghost" className="text-danger" onClick={() => maj(a, null)}>Retirer</Button>
            </li>
          ))}
        </ul>
      )}
    </Dialog>
  );
}

export function GroupesPage() {
  const { data: session } = useSession();
  const q = useQuery({ queryKey: ["mod-groupes"], queryFn: () => api<Liste>("/console/communaute/groupes/") });
  const [edition, setEdition] = useState<{ open: boolean; groupe: GroupeLigne | null }>({ open: false, groupe: null });
  const [membres, setMembres] = useState<GroupeLigne | null>(null);
  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Groupes</h1>
          <p className="text-sm text-muted">Communautés (jeunesse, femmes, chorale…) : adhésion libre ou validée, responsables, publications.</p>
        </div>
        {can(session ?? undefined, "communaute.create") && <Button onClick={() => setEdition({ open: true, groupe: null })}><Plus /> Nouveau groupe</Button>}
      </div>
      {q.isPending ? <Skeleton className="h-48" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.results.length === 0 ? (
        <Card><EmptyState title="Aucun groupe" /></Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {q.data.results.map((g) => (
            <Card key={g.id} className={cn("p-4", !g.actif && "opacity-60")}>
              <div className="flex items-start justify-between gap-2">
                <p className="flex items-center gap-1.5 font-medium">{g.visibilite === "prive" && <Lock className="size-3.5 text-subtle" aria-label="privé" />}{g.nom}</p>
                <Badge>{g.categorie_label}</Badge>
              </div>
              <p className="mt-1 line-clamp-2 text-sm text-muted">{g.description || "—"}</p>
              <p className="mt-2 text-xs text-subtle">{g.eglise?.name ?? "National"} · {g.membres ?? 0} membre(s){g.en_attente ? ` · ${g.en_attente} en attente` : ""}</p>
              <div className="mt-3 flex gap-2">
                <Button size="sm" variant="outline" onClick={() => setMembres(g)}><Users /> Membres</Button>
                <Button size="sm" variant="ghost" onClick={() => setEdition({ open: true, groupe: g })}>Modifier</Button>
              </div>
            </Card>
          ))}
        </div>
      )}
      {q.data && <GroupeDialog open={edition.open} groupe={edition.groupe} categories={q.data.categories} onOpenChange={(o) => setEdition((s) => ({ ...s, open: o }))} />}
      {membres && <MembresDialog groupe={membres} onClose={() => setMembres(null)} />}
    </div>
  );
}

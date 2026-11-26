import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Switch } from "@/components/ui/field";
import { Card, Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { useReferentiels } from "@/lib/queries";
import type { Flag } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";
import { usePeutGerer } from "./RolesPage";

function CiblesDialog({ flag, onClose }: { flag: Flag; onClose: () => void }) {
  const ref = useReferentiels();
  const qc = useQueryClient();
  const toast = useToast();
  const [cibles, setCibles] = useState(new Set(flag.eglises));
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={`${flag.label} — assemblées pilotes`}
      description="Sans assemblée cochée, la fonctionnalité s'applique partout où elle est activée."
      footer={<>
        <Button variant="outline" onClick={onClose}>Annuler</Button>
        <Button onClick={async () => {
          try {
            await api(`/console/parametres/flags/${flag.id}/`, { method: "PATCH", body: { eglises: [...cibles] } });
            qc.invalidateQueries({ queryKey: ["flags"] });
            toast.success("Assemblées pilotes enregistrées.");
            onClose();
          } catch (e) { toast.error((e as Error).message); }
        }}>Enregistrer</Button>
      </>}>
      <ul className="space-y-1">
        {ref.data?.eglises.map((e) => (
          <li key={e.id}>
            <label className="flex items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-surface-muted">
              <input type="checkbox" className="size-4 accent-(--primary)" checked={cibles.has(e.id)}
                onChange={() => setCibles((s) => { const n = new Set(s); if (n.has(e.id)) n.delete(e.id); else n.add(e.id); return n; })} />
              {e.name}
            </label>
          </li>
        ))}
      </ul>
    </Dialog>
  );
}

/** Feature flags (cahier §14) : contrôlés côté serveur, ne remplacent pas les permissions. */
export function FlagsPage() {
  const gerer = usePeutGerer();
  const qc = useQueryClient();
  const toast = useToast();
  const ref = useReferentiels();
  const flags = useQuery({ queryKey: ["flags"], queryFn: () => api<Flag[]>("/console/parametres/flags/") });
  const [cibles, setCibles] = useState<Flag | null>(null);
  const nom = (id: number) => ref.data?.eglises.find((e) => e.id === id)?.name ?? `#${id}`;

  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Fonctionnalités</h1>
        <p className="text-sm text-muted">Activation progressive des modules : partout, ou seulement dans des assemblées pilotes. Effet immédiat sur le web et le mobile.</p>
      </div>
      {flags.isPending ? <Skeleton className="h-64" /> : flags.isError ? <ErrorState message={flags.error.message} onRetry={() => flags.refetch()} /> : (
        <Card className="divide-y divide-border">
          {flags.data.map((f) => (
            <div key={f.id} className="flex flex-wrap items-center gap-4 px-5 py-3">
              <Switch
                checked={f.enabled}
                label={`${f.label} : ${f.enabled ? "activée" : "désactivée"}`}
                disabled={!gerer}
                onChange={async (v) => {
                  try {
                    await api(`/console/parametres/flags/${f.id}/`, { method: "PATCH", body: { enabled: v } });
                    qc.invalidateQueries({ queryKey: ["flags"] });
                    qc.invalidateQueries({ queryKey: ["session"] });
                    toast.success(`${f.label} ${v ? "activée" : "désactivée"}.`);
                  } catch (e) { toast.error((e as Error).message); }
                }}
              />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium">{f.label} <span className="text-xs font-normal text-subtle">({f.code})</span></p>
                <p className="text-xs text-subtle">
                  {f.eglises.length ? `Pilote : ${f.eglises.map(nom).join(", ")}` : "Toutes les assemblées"} · modifiée le {formatDateTime(f.updated_at)}
                </p>
              </div>
              {gerer && <Button size="sm" variant="ghost" onClick={() => setCibles(f)}>Assemblées pilotes</Button>}
            </div>
          ))}
        </Card>
      )}
      {cibles && <CiblesDialog flag={cibles} onClose={() => setCibles(null)} />}
    </div>
  );
}

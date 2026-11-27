import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ClipboardCheck, Pencil, UserPlus } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { FidelePicker } from "@/components/data/FidelePicker";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Badge, Card, CardHeader, CardTitle, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import type { DroitsFormation, InscriptionLigne, Ref, SessionLigne } from "@/lib/types";
import { formatDate, formatDateTime } from "@/lib/utils";
import { SessionDialog } from "./FormationPage";

type Module = { id: number; ordre: number; titre: string; description: string; date_seance: string | null; duree_minutes: number };
type SessionDetail = SessionLigne & {
  formation: { id: number; nom: string };
  modules: Module[];
  droits: DroitsFormation;
  inscriptions: InscriptionLigne[];
  statuts: { id: string; name: string }[];
};

function FeuillePresence({ session, module, onClose }: { session: SessionDetail; module: Module; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const actuels = useQuery({ queryKey: ["presences", session.id, module.id], queryFn: () => api<{ presents: number[] }>(`/console/sessions/${session.id}/modules/${module.id}/presences/`) });
  const [presents, setPresents] = useState<Set<number> | null>(null);
  useEffect(() => { if (actuels.data) setPresents(new Set(actuels.data.presents)); }, [actuels.data]);
  const modifiables = session.inscriptions.filter((i) => i.modifiable && i.statut !== "abandonne");
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={`Présences — ${module.ordre}. ${module.titre}`}
      description={module.date_seance ? formatDateTime(module.date_seance) : undefined}
      footer={<><Button variant="outline" onClick={onClose}>Annuler</Button><Button disabled={!presents} onClick={async () => {
        try {
          await api(`/console/sessions/${session.id}/modules/${module.id}/presences/`, { method: "PUT", body: { presents: [...presents!] } });
          qc.invalidateQueries({ queryKey: ["session", session.id] });
          qc.invalidateQueries({ queryKey: ["presences", session.id, module.id] });
          toast.success("Feuille de présence enregistrée.");
          onClose();
        } catch (e) { toast.error((e as Error).message); }
      }}>Enregistrer</Button></>}>
      {!presents ? <Skeleton className="h-32" /> : modifiables.length === 0 ? <EmptyState title="Aucun inscrit à pointer" /> : (
        <ul className="space-y-1">
          {modifiables.map((i) => (
            <li key={i.id}>
              <label className="flex items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-surface-muted">
                <input type="checkbox" className="size-4 accent-(--primary)" checked={presents.has(i.id)}
                  onChange={() => setPresents((s) => { const n = new Set(s); if (n.has(i.id)) n.delete(i.id); else n.add(i.id); return n; })} />
                {i.fidele.name} <span className="text-xs text-subtle">{i.eglise}</span>
              </label>
            </li>
          ))}
        </ul>
      )}
    </Dialog>
  );
}

export function SessionPage() {
  const id = Number(useParams().id);
  const qc = useQueryClient();
  const toast = useToast();
  const [ajout, setAjout] = useState(false);
  const [choix, setChoix] = useState<Ref | null>(null);
  const [edition, setEdition] = useState(false);
  const [feuille, setFeuille] = useState<Module | null>(null);
  const q = useQuery({ queryKey: ["session", id], queryFn: () => api<SessionDetail>(`/console/sessions/${id}/`) });

  if (q.isPending) return <Skeleton className="mx-auto h-64 max-w-5xl" />;
  if (q.isError) return <div className="mx-auto max-w-lg py-10"><ErrorState message={q.error.message} onRetry={() => q.refetch()} /></div>;
  const s = q.data;
  const majInscription = async (insc: InscriptionLigne, body: Record<string, unknown>) => {
    try {
      await api(`/console/inscriptions/${insc.id}/`, { method: "PATCH", body });
      qc.invalidateQueries({ queryKey: ["session", id] });
    } catch (e) { toast.error(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message); }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <Link to={`/formations/${s.formation.id}`} className="inline-flex items-center gap-1 text-sm text-muted hover:text-foreground"><ArrowLeft className="size-4" /> {s.formation.nom}</Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">{s.nom}</h1>
          <p className="mt-1 text-sm text-muted">{formatDate(s.date_debut)}{s.date_fin ? ` → ${formatDate(s.date_fin)}` : ""}{s.lieu ? ` · ${s.lieu}` : ""}{s.formateur ? ` · ${s.formateur}` : ""}</p>
          <div className="mt-2 flex flex-wrap gap-2 text-sm"><Badge>{s.statut_label}</Badge><span className="text-muted">{s.places_restantes} place(s) restante(s) sur {s.capacite_max}</span></div>
        </div>
        <div className="flex flex-wrap gap-2">
          {s.droits.catalogue && <Button variant="outline" onClick={() => setEdition(true)}><Pencil /> Modifier</Button>}
          {s.droits.inscrire && <Button onClick={() => { setChoix(null); setAjout(true); }} disabled={s.places_restantes <= 0}><UserPlus /> Inscrire</Button>}
        </div>
      </div>

      <Card>
        <CardHeader><CardTitle>Inscrits de votre périmètre ({s.inscriptions.length})</CardTitle></CardHeader>
        {s.inscriptions.length === 0 ? <EmptyState title="Aucun inscrit" /> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-y border-border bg-surface-muted/60 text-left text-xs text-subtle">
                <tr><th scope="col" className="px-4 py-2 font-medium">Fidèle</th><th scope="col" className="hidden px-4 py-2 font-medium md:table-cell">Assemblée</th><th scope="col" className="px-4 py-2 font-medium">Statut</th><th scope="col" className="px-4 py-2 font-medium">Présence</th><th scope="col" className="px-4 py-2 font-medium">Note /20</th></tr>
              </thead>
              <tbody>
                {s.inscriptions.map((i) => (
                  <tr key={i.id} className="border-b border-border last:border-0">
                    <td className="px-4 py-2"><Link to={`/fideles/${i.fidele.id}`} className="font-medium hover:underline">{i.fidele.name}</Link></td>
                    <td className="hidden px-4 py-2 text-muted md:table-cell">{i.eglise ?? "—"}</td>
                    <td className="px-4 py-2">
                      {i.modifiable ? (
                        <Select aria-label={`Statut de ${i.fidele.name}`} value={i.statut} onChange={(e) => majInscription(i, { statut: e.target.value })}>
                          {s.statuts.map((st) => <option key={st.id} value={st.id}>{st.name}</option>)}
                        </Select>
                      ) : i.statut_label}
                    </td>
                    <td className="px-4 py-2 tabular-nums">{i.taux_presence} %</td>
                    <td className="px-4 py-2">
                      {i.modifiable ? (
                        <Input aria-label={`Note de ${i.fidele.name}`} type="number" min={0} max={20} defaultValue={i.note_finale ?? ""} className="h-8 w-20"
                          onBlur={(e) => {
                            const v = e.target.value === "" ? null : Number(e.target.value);
                            if (v !== i.note_finale) majInscription(i, { note_finale: v });
                          }} />
                      ) : (i.note_finale ?? "—")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card>
        <CardHeader><CardTitle>Modules</CardTitle></CardHeader>
        {s.modules.length === 0 ? <EmptyState title="Aucun module">Les modules se définissent dans l'ancienne interface pour l'instant.</EmptyState> : (
          <ul className="divide-y divide-border">
            {s.modules.map((m) => (
              <li key={m.id} className="flex flex-wrap items-center gap-3 px-5 py-2.5 text-sm">
                <span className="flex-1"><span className="font-medium">{m.ordre}. {m.titre}</span><span className="ml-2 text-xs text-subtle">{m.date_seance ? formatDateTime(m.date_seance) : "Date à fixer"} · {m.duree_minutes} min</span></span>
                {s.droits.inscrire && <Button size="sm" variant="outline" onClick={() => setFeuille(m)}><ClipboardCheck /> Présences</Button>}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Dialog open={ajout} onOpenChange={setAjout} title="Inscrire un fidèle"
        footer={<><Button variant="outline" onClick={() => setAjout(false)}>Annuler</Button><Button disabled={!choix} onClick={async () => {
          try {
            await api(`/console/sessions/${s.id}/inscriptions/`, { method: "POST", body: { fidele: choix!.id } });
            qc.invalidateQueries({ queryKey: ["session", id] });
            qc.invalidateQueries({ queryKey: ["formations"] });
            toast.success(`${choix!.name} est inscrit(e).`);
            setAjout(false);
          } catch (e) { toast.error(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message); }
        }}>Inscrire</Button></>}>
        <FidelePicker label="Fidèle" value={choix} onChange={setChoix} required />
      </Dialog>
      <SessionDialog open={edition} onOpenChange={setEdition} formationId={s.formation.id} session={s} />
      {feuille && <FeuillePresence session={s} module={feuille} onClose={() => setFeuille(null)} />}
    </div>
  );
}

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Heart, Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { FidelePicker } from "@/components/data/FidelePicker";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import type { FiancaillesLigne, Ref } from "@/lib/types";
import { cn, formatDate } from "@/lib/utils";

type ListeFiancailles = { statuts: string[]; results: FiancaillesLigne[]; creer: boolean };
type Mariage = { id: number; couple: { id: number; name: string; eglise: string | null }[]; date_mariage: string; lieu_mariage: string; officiant: string | null; numero_acte: string; temoins: number; notes: string };

function FiancaillesDialog({ item, statuts, open, onOpenChange }: { item: FiancaillesLigne | null; statuts: string[]; open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [homme, setHomme] = useState<Ref | null>(null);
  const [femme, setFemme] = useState<Ref | null>(null);
  const [f, setF] = useState({ date_demande: "", date_ceremonie: "", lieu_ceremonie: "", sessions_conseil: "3", sessions_terminees: "0", statut: "En cours" });
  const [erreur, setErreur] = useState<string | null>(null);
  useEffect(() => {
    if (open) {
      setErreur(null);
      setHomme(item ? { id: item.homme.id, name: item.homme.name } : null);
      setFemme(item ? { id: item.femme.id, name: item.femme.name } : null);
      setF({ date_demande: item?.date_demande ?? "", date_ceremonie: item?.date_ceremonie ?? "", lieu_ceremonie: item?.lieu_ceremonie ?? "",
        sessions_conseil: String(item?.sessions_conseil ?? 3), sessions_terminees: String(item?.sessions_terminees ?? 0), statut: item?.statut ?? "En cours" });
    }
  }, [open, item]);
  const envoyer = async () => {
    if (!item && (!homme || !femme)) return setErreur("Choisissez les deux fiancés.");
    if (!f.date_demande || !f.date_ceremonie || !f.lieu_ceremonie.trim()) return setErreur("Dates et lieu de la cérémonie obligatoires.");
    try {
      const body = { ...f, sessions_conseil: Number(f.sessions_conseil), sessions_terminees: Number(f.sessions_terminees), ...(item ? {} : { homme: homme!.id, femme: femme!.id }) };
      await api(item ? `/console/eden/fiancailles/${item.id}/` : "/console/eden/fiancailles/", { method: item ? "PATCH" : "POST", body });
      qc.invalidateQueries({ queryKey: ["fiancailles"] });
      toast.success(item ? "Parcours mis à jour." : "Fiançailles enregistrées.");
      onOpenChange(false);
    } catch (e) { setErreur(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message); }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={item ? `${item.homme.name} & ${item.femme.name}` : "Nouvelles fiançailles"}
      footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button onClick={envoyer}>Enregistrer</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        {!item && <><FidelePicker label="Fiancé" value={homme} onChange={setHomme} required exclure={femme?.id} /><FidelePicker label="Fiancée" value={femme} onChange={setFemme} required exclure={homme?.id} /></>}
        <Field label="Date de la demande" required>{(p) => <Input {...p} type="date" value={f.date_demande} onChange={(e) => setF({ ...f, date_demande: e.target.value })} />}</Field>
        <Field label="Date de la cérémonie" required>{(p) => <Input {...p} type="date" value={f.date_ceremonie} onChange={(e) => setF({ ...f, date_ceremonie: e.target.value })} />}</Field>
        <Field label="Lieu de la cérémonie" required className="sm:col-span-2">{(p) => <Input {...p} value={f.lieu_ceremonie} onChange={(e) => setF({ ...f, lieu_ceremonie: e.target.value })} />}</Field>
        <Field label="Sessions de conseil prévues">{(p) => <Input {...p} type="number" min={0} value={f.sessions_conseil} onChange={(e) => setF({ ...f, sessions_conseil: e.target.value })} />}</Field>
        <Field label="Sessions effectuées">{(p) => <Input {...p} type="number" min={0} value={f.sessions_terminees} onChange={(e) => setF({ ...f, sessions_terminees: e.target.value })} />}</Field>
        <Field label="Statut">{(p) => <Select {...p} className="h-10 w-full" value={f.statut} onChange={(e) => setF({ ...f, statut: e.target.value })}>{statuts.map((s) => <option key={s} value={s}>{s}</option>)}</Select>}</Field>
        {erreur && <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger sm:col-span-2">{erreur}</p>}
      </div>
    </Dialog>
  );
}

export function EdenPage() {
  const [onglet, setOnglet] = useState<"fiancailles" | "mariages">("fiancailles");
  const [statut, setStatut] = useState("");
  const [edition, setEdition] = useState<{ open: boolean; item: FiancaillesLigne | null }>({ open: false, item: null });
  const fi = useQuery({ queryKey: ["fiancailles", statut], queryFn: () => api<ListeFiancailles>(`/console/eden/fiancailles/${statut ? `?statut=${encodeURIComponent(statut)}` : ""}`) });
  const ma = useQuery({ queryKey: ["mariages"], queryFn: () => api<{ results: Mariage[] }>("/console/eden/mariages/"), enabled: onglet === "mariages" });

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Eden</h1>
          <p className="text-sm text-muted">Accompagnement des fiancés et registre des mariages (données pastorales confidentielles).</p>
        </div>
        {onglet === "fiancailles" && fi.data?.creer && <Button onClick={() => setEdition({ open: true, item: null })}><Plus /> Nouvelles fiançailles</Button>}
      </div>
      <div role="tablist" className="flex gap-1 border-b border-border">
        {([["fiancailles", "Fiançailles"], ["mariages", "Mariages"]] as const).map(([k, l]) => (
          <button key={k} role="tab" type="button" aria-selected={onglet === k} onClick={() => setOnglet(k)}
            className={cn("-mb-px border-b-2 px-3 py-2 text-sm", onglet === k ? "border-primary font-medium text-primary" : "border-transparent text-muted")}>{l}</button>
        ))}
      </div>
      {onglet === "fiancailles" ? (
        <>
          <Select aria-label="Statut" value={statut} onChange={(e) => setStatut(e.target.value)}>
            <option value="">Tous les statuts</option>
            {fi.data?.statuts.map((s) => <option key={s} value={s}>{s}</option>)}
          </Select>
          {fi.isPending ? <Skeleton className="h-48" /> : fi.isError ? <ErrorState message={fi.error.message} onRetry={() => fi.refetch()} /> : fi.data.results.length === 0 ? <Card><EmptyState title="Aucun parcours de fiançailles" /></Card> : (
            <div className="grid gap-3 md:grid-cols-2">
              {fi.data.results.map((x) => (
                <Card key={x.id} className="p-4">
                  <button type="button" disabled={!x.modifiable} onClick={() => setEdition({ open: true, item: x })} className="w-full text-left disabled:cursor-default">
                    <div className="flex items-start justify-between gap-2">
                      <p className="flex items-center gap-1.5 font-medium"><Heart className="size-4 text-primary" aria-hidden /> {x.homme.name} & {x.femme.name}</p>
                      <Badge>{x.statut}</Badge>
                    </div>
                    <p className="mt-1 text-sm text-muted">Cérémonie le {formatDate(x.date_ceremonie)} · {x.lieu_ceremonie}</p>
                    <div className="mt-3 flex items-center gap-2 text-xs text-subtle">
                      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-muted" role="progressbar" aria-valuemin={0} aria-valuemax={x.sessions_conseil} aria-valuenow={x.sessions_terminees} aria-label="Sessions de conseil">
                        <div className="h-full rounded-full bg-chart" style={{ width: `${x.sessions_conseil ? Math.min(100, (x.sessions_terminees / x.sessions_conseil) * 100) : 0}%` }} />
                      </div>
                      {x.sessions_terminees}/{x.sessions_conseil} sessions{x.conseiller ? ` · ${x.conseiller}` : ""}
                    </div>
                  </button>
                </Card>
              ))}
            </div>
          )}
        </>
      ) : ma.isPending ? <Skeleton className="h-48" /> : ma.isError ? <ErrorState message={ma.error.message} onRetry={() => ma.refetch()} /> : ma.data.results.length === 0 ? <Card><EmptyState title="Aucun mariage enregistré" /></Card> : (
        <Card className="divide-y divide-border">
          {ma.data.results.map((m) => (
            <div key={m.id} className="px-5 py-3 text-sm">
              <p className="font-medium">{m.couple.map((c) => c.name).join(" & ")}</p>
              <p className="text-xs text-subtle">{formatDate(m.date_mariage)} · {m.lieu_mariage}{m.officiant ? ` · officiant : ${m.officiant}` : ""}{m.numero_acte ? ` · acte n° ${m.numero_acte}` : ""} · {m.temoins} témoin(s)</p>
            </div>
          ))}
        </Card>
      )}
      {fi.data && <FiancaillesDialog open={edition.open} item={edition.item} statuts={fi.data.statuts} onOpenChange={(o) => setEdition((s) => ({ ...s, open: o }))} />}
    </div>
  );
}

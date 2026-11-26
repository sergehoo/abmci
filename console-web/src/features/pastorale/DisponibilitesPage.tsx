import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarPlus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useSession } from "@/features/auth/session";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Badge, Card, CardHeader, CardTitle, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import { can } from "@/lib/permissions";
import type { Creneau, ModeEntretien } from "@/lib/types";
import { depuisSaisieLocale } from "@/lib/utils";

const MODES: [ModeEntretien, string][] = [["sur_place", "Sur place"], ["telephone", "Téléphone"], ["visio", "Visio"]];
type Liste = { count: number; results: Creneau[] };

export function DisponibilitesPage() {
  const session = useSession().data ?? undefined;
  const qc = useQueryClient();
  const toast = useToast();
  const eglises = (session?.eglises ?? []).filter((e) => can(session, "pastorale.create", e.id));
  const q = useQuery({ queryKey: ["creneaux"], queryFn: () => api<Liste>("/console/pastorale/creneaux/?page_size=100") });
  const [f, setF] = useState({ eglise: "", debut: "", duree: "60", lieu: "", repetition: "0", modes: ["sur_place"] as ModeEntretien[] });
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const [envoi, setEnvoi] = useState(false);
  const eglise = f.eglise || (eglises.length === 1 ? String(eglises[0].id) : "");

  const creer = async () => {
    setEnvoi(true);
    setErreurs({});
    try {
      const debut = depuisSaisieLocale(f.debut);
      if (!debut) throw new ApiError(400, "", { debut: "Indiquez le début." });
      const fin = new Date(new Date(debut).getTime() + Number(f.duree) * 60_000).toISOString();
      const r = await api<{ crees: number; ignores: number }>("/console/pastorale/creneaux/", {
        method: "POST",
        body: { eglise: Number(eglise), debut, fin, modes: f.modes, lieu: f.lieu, repetition_semaines: Number(f.repetition) },
      });
      toast.success(`${r.crees} créneau(x) publié(s)${r.ignores ? ` — ${r.ignores} ignoré(s) car en chevauchement` : ""}.`);
      qc.invalidateQueries({ queryKey: ["creneaux"] });
    } catch (e) {
      setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message });
    } finally {
      setEnvoi(false);
    }
  };
  const supprimer = async (c: Creneau) => {
    try {
      await api(`/console/pastorale/creneaux/${c.id}/`, { method: "DELETE" });
      qc.invalidateQueries({ queryKey: ["creneaux"] });
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><CalendarPlus className="size-5 text-primary" /> Disponibilités</h1>
        <p className="text-sm text-muted">Créneaux proposés aux fidèles pour un rendez-vous pastoral. Une réservation sur un créneau est confirmée immédiatement.</p>
      </div>
      {eglises.length > 0 && (
        <Card>
          <CardHeader><CardTitle>Publier des créneaux</CardTitle></CardHeader>
          <div className="grid gap-4 px-5 pb-5 sm:grid-cols-3">
            {eglises.length > 1 && (
              <Field label="Assemblée" error={erreurs.eglise}>{(p) => <Select {...p} className="h-10 w-full" value={eglise} onChange={(e) => setF({ ...f, eglise: e.target.value })}><option value="">Choisir…</option>{eglises.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</Select>}</Field>
            )}
            <Field label="Début" error={erreurs.debut}>{(p) => <Input {...p} type="datetime-local" value={f.debut} onChange={(e) => setF({ ...f, debut: e.target.value })} />}</Field>
            <Field label="Durée">{(p) => <Select {...p} className="h-10 w-full" value={f.duree} onChange={(e) => setF({ ...f, duree: e.target.value })}>{["30", "45", "60", "90", "120"].map((d) => <option key={d} value={d}>{d} min</option>)}</Select>}</Field>
            <Field label="Répéter chaque semaine" hint="Nombre de semaines suivantes (12 au plus)">{(p) => <Select {...p} className="h-10 w-full" value={f.repetition} onChange={(e) => setF({ ...f, repetition: e.target.value })}>{Array.from({ length: 13 }, (_, i) => <option key={i} value={i}>{i === 0 ? "Non" : `${i} semaine${i > 1 ? "s" : ""}`}</option>)}</Select>}</Field>
            <Field label="Lieu" className="sm:col-span-2">{(p) => <Input {...p} maxLength={200} placeholder="Bureau pastoral…" value={f.lieu} onChange={(e) => setF({ ...f, lieu: e.target.value })} />}</Field>
            <fieldset className="space-y-1.5 sm:col-span-3">
              <legend className="text-sm font-medium">Modes proposés</legend>
              <div className="flex flex-wrap gap-4">
                {MODES.map(([m, l]) => (
                  <label key={m} className="flex items-center gap-2 text-sm">
                    <input type="checkbox" className="size-4 accent-(--primary)" checked={f.modes.includes(m)}
                      onChange={(e) => setF({ ...f, modes: e.target.checked ? [...f.modes, m] : f.modes.filter((x) => x !== m) })} /> {l}
                  </label>
                ))}
              </div>
              {erreurs.modes && <p className="text-xs text-danger">{erreurs.modes}</p>}
            </fieldset>
            {(erreurs.detail || erreurs.fin || erreurs.pasteur) && <p role="alert" className="text-sm text-danger sm:col-span-3">{erreurs.detail || erreurs.fin || erreurs.pasteur}</p>}
            <div className="sm:col-span-3"><Button onClick={creer} disabled={envoi || !eglise || !f.modes.length}><CalendarPlus /> Publier</Button></div>
          </div>
        </Card>
      )}
      <Card>
        <CardHeader><CardTitle>Créneaux à venir</CardTitle></CardHeader>
        {q.isPending ? <Skeleton className="m-5 h-24" /> : q.isError ? <ErrorState message={q.error.message} /> : q.data.results.length ? (
          <ul className="divide-y divide-border">
            {q.data.results.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{c.quand}</span>
                  <span className="block text-xs text-subtle">{c.pasteur.nom} · {c.modes.map((m) => MODES.find(([x]) => x === m)?.[1]).join(", ")}{c.lieu ? ` · ${c.lieu}` : ""} · {c.eglise.name}</span>
                </span>
                {c.reserve_par ? <Badge>Réservé par {c.reserve_par}</Badge> : <Badge className="bg-surface-muted text-muted">Libre</Badge>}
                {!c.reserve_par && can(session, "pastorale.delete", c.eglise.id) && (
                  <Button variant="ghost" size="icon" aria-label={`Supprimer le créneau du ${c.quand}`} onClick={() => supprimer(c)}><Trash2 /></Button>
                )}
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucun créneau publié" />}
      </Card>
    </div>
  );
}

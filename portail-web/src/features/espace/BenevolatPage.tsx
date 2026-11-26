import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarDays, MapPin, Users } from "lucide-react";
import { useEffect, useState } from "react";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle, Input, Label } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { MissionBenevole, ProfilBenevole } from "@/lib/types";
import { cn, formatPlage } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

const BASE = "/portail/benevolat";
const JOURS = [["lun", "Lun"], ["mar", "Mar"], ["mer", "Mer"], ["jeu", "Jeu"], ["ven", "Ven"], ["sam", "Sam"], ["dim", "Dim"]] as const;

function Profil() {
  const notifier = useToast();
  const q = useQuery({ queryKey: ["profil-benevole"], queryFn: () => api<ProfilBenevole>(`${BASE}/profil/`) });
  const [p, setP] = useState<ProfilBenevole | null>(null);
  useEffect(() => { if (q.data) setP(q.data); }, [q.data]);
  const enregistrer = useMutation({
    mutationFn: async () => { await ensureCsrf(); return api<ProfilBenevole>(`${BASE}/profil/`, { method: "PUT", body: p }); },
    onSuccess: () => notifier("Profil bénévole enregistré"),
  });
  if (!p) return null;
  return (
    <form className="space-y-3 px-5 pb-5" onSubmit={(e) => { e.preventDefault(); enregistrer.mutate(); }}>
      <div className="space-y-1"><Label htmlFor="b-comp">Compétences</Label><Input id="b-comp" maxLength={300} placeholder="Infirmière, cuisine, sonorisation…" value={p.competences} onChange={(e) => setP({ ...p, competences: e.target.value })} /></div>
      <fieldset className="space-y-1">
        <legend className="text-sm font-medium">Jours disponibles</legend>
        <div className="flex flex-wrap gap-2">
          {JOURS.map(([v, l]) => (
            <button key={v} type="button" aria-pressed={p.disponibilites.includes(v)} onClick={() => setP({ ...p, disponibilites: p.disponibilites.includes(v) ? p.disponibilites.filter((x) => x !== v) : [...p.disponibilites, v] })}
              className={cn("rounded-full border px-3 py-1 text-sm", p.disponibilites.includes(v) ? "border-primary bg-accent text-primary" : "border-border text-muted")}>{l}</button>
          ))}
        </div>
      </fieldset>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-(--primary)" checked={p.accepte_sollicitations} onChange={(e) => setP({ ...p, accepte_sollicitations: e.target.checked })} /> J'accepte d'être sollicité(e) pour des missions</label>
      <Button type="submit" variant="outline" disabled={enregistrer.isPending}>Enregistrer mon profil</Button>
    </form>
  );
}

export default function BenevolatPage() {
  useTitre("Bénévolat");
  const ouvert = useEspaceOuvert("benevolat");
  const qc = useQueryClient();
  const notifier = useToast();
  const missions = useQuery({ queryKey: ["missions"], queryFn: () => api<MissionBenevole[]>(`${BASE}/missions/`), enabled: ouvert });
  const engager = useMutation({
    mutationFn: async ({ m, venir }: { m: MissionBenevole; venir: boolean }) => { await ensureCsrf(); return api(`${BASE}/missions/${m.id}/engagement/`, { method: venir ? "POST" : "DELETE" }); },
    onSuccess: (_r, { venir }) => { qc.invalidateQueries({ queryKey: ["missions"] }); if (venir) notifier("Merci ! Le responsable de la mission est prévenu"); },
    onError: (e) => notifier((e as Error).message),
  });
  if (!ouvert) return <EspaceFerme titre="Le bénévolat n'est pas encore ouvert">Les missions seront proposées ici dès leur ouverture.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Etat requete={missions} lignes={3}>
        {(liste) => liste.length ? (
          <ul className="space-y-3">
            {liste.map((m) => (
              <li key={m.id}>
                <Card className="space-y-2 p-4">
                  <div className="flex flex-wrap items-center gap-2"><Badge>{m.type_label}</Badge><h2 className="font-semibold text-foreground">{m.titre}</h2>{m.mon_statut_label && <Badge className="ml-auto bg-success/15 text-success">{m.mon_statut_label}</Badge>}</div>
                  <p className="flex items-center gap-1.5 text-sm text-muted"><CalendarDays className="size-4" aria-hidden /> {formatPlage(m.debut, m.fin)}</p>
                  {(m.lieu || m.eglise) && <p className="flex items-center gap-1.5 text-sm text-muted"><MapPin className="size-4" aria-hidden /> {[m.lieu, m.eglise].filter(Boolean).join(" · ")}</p>}
                  {m.description && <p className="whitespace-pre-line text-sm text-foreground">{m.description}</p>}
                  {m.competences && <p className="text-xs text-subtle">Compétences souhaitées : {m.competences}</p>}
                  <div className="flex flex-wrap items-center gap-2">
                    {m.mon_statut && m.mon_statut !== "annule" ? (
                      <Button variant="ghost" size="sm" onClick={() => engager.mutate({ m, venir: false })}>Me désister</Button>
                    ) : (
                      <Button onClick={() => engager.mutate({ m, venir: true })} disabled={m.places_restantes === 0 || engager.isPending}>Je m'engage</Button>
                    )}
                    <span className="ml-auto flex items-center gap-1 text-xs text-subtle"><Users className="size-3.5" aria-hidden /> {m.places_restantes} place(s) restante(s)</span>
                  </div>
                </Card>
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucune mission proposée pour le moment" />}
      </Etat>
      <Card><CardHeader><CardTitle>Mon profil bénévole</CardTitle></CardHeader><Profil /></Card>
    </div>
  );
}

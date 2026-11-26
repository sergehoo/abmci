import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { HandHeart } from "lucide-react";
import { useState } from "react";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle, Input, Label, Select } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { DemandeSolidarite } from "@/lib/types";
import { formatDate } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

type Donnees = { types: { id: string; nom: string }[]; demandes: DemandeSolidarite[] };

export default function SolidaritePage() {
  useTitre("Solidarité");
  const ouvert = useEspaceOuvert("solidarite");
  const qc = useQueryClient();
  const notifier = useToast();
  const q = useQuery({ queryKey: ["solidarite"], queryFn: () => api<Donnees>("/portail/solidarite/demandes/"), enabled: ouvert });
  const vide = { type: "", situation: "", personnes_foyer: "", montant_demande: "", urgence: false, consentement_temoignage: false };
  const [f, setF] = useState(vide);
  const [erreur, setErreur] = useState<string | null>(null);
  const envoyer = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api("/portail/solidarite/demandes/", { method: "POST", body: { ...f, personnes_foyer: f.personnes_foyer ? Number(f.personnes_foyer) : null, montant_demande: f.montant_demande ? Number(f.montant_demande) : null } });
    },
    onSuccess: () => {
      setF(vide);
      qc.invalidateQueries({ queryKey: ["solidarite"] });
      notifier("Demande déposée : le comité de solidarité de votre assemblée va l'étudier");
    },
    onError: (e) => setErreur(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message),
  });
  if (!ouvert) return <EspaceFerme titre="Alliance Solidarité n'est pas encore ouverte">Rattachez votre compte à une assemblée ; le service sera disponible ici dès son ouverture.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Etat requete={q} lignes={2}>
        {(d) => (
          <>
            <Card>
              <CardHeader><CardTitle className="flex items-center gap-2"><HandHeart className="size-4 text-primary" aria-hidden /> Demander une aide</CardTitle></CardHeader>
              <form className="space-y-4 px-5 pb-5" onSubmit={(e) => { e.preventDefault(); setErreur(null); envoyer.mutate(); }}>
                <p className="text-sm text-muted">Votre demande est étudiée en toute confidentialité par le comité de solidarité de votre assemblée.</p>
                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="space-y-1">
                    <Label htmlFor="s-type">Besoin</Label>
                    <Select id="s-type" required className="h-10 w-full" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>
                      <option value="">Choisir…</option>
                      {d.types.map((t) => <option key={t.id} value={t.id}>{t.nom}</option>)}
                    </Select>
                  </div>
                  <div className="space-y-1"><Label htmlFor="s-foyer">Personnes au foyer</Label><Input id="s-foyer" type="number" min={1} value={f.personnes_foyer} onChange={(e) => setF({ ...f, personnes_foyer: e.target.value })} /></div>
                  <div className="space-y-1"><Label htmlFor="s-montant">Montant estimé (facultatif)</Label><Input id="s-montant" type="number" min={0} value={f.montant_demande} onChange={(e) => setF({ ...f, montant_demande: e.target.value })} /></div>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="s-situation">Votre situation</Label>
                  <textarea id="s-situation" required rows={4} maxLength={5000} value={f.situation} onChange={(e) => setF({ ...f, situation: e.target.value })} className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-foreground" />
                </div>
                <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-(--primary)" checked={f.urgence} onChange={(e) => setF({ ...f, urgence: e.target.checked })} /> C'est urgent</label>
                <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-(--primary)" checked={f.consentement_temoignage} onChange={(e) => setF({ ...f, consentement_temoignage: e.target.checked })} /> J'accepte qu'un témoignage anonymisé soit partagé (facultatif)</label>
                {erreur && <p role="alert" className="text-sm text-danger">{erreur}</p>}
                <Button type="submit" disabled={envoyer.isPending}>Déposer ma demande</Button>
              </form>
            </Card>
            <Card>
              <CardHeader><CardTitle>Mes demandes</CardTitle></CardHeader>
              {d.demandes.length ? (
                <ul className="divide-y divide-border px-5 pb-3">
                  {d.demandes.map((x) => (
                    <li key={x.id} className="space-y-1 py-3 text-sm">
                      <div className="flex flex-wrap items-center gap-2"><span className="font-medium">{x.numero} — {x.type_label}</span><Badge className="ml-auto">{x.statut_label}</Badge></div>
                      <p className="text-xs text-subtle">Déposée le {formatDate(x.created_at)}</p>
                      {x.aide_accordee && <p>Aide accordée : {x.aide_accordee}</p>}
                      {x.message && <p className="rounded-lg bg-surface-muted px-3 py-2">{x.message}</p>}
                      {x.remises.map((r, i) => <p key={i} className="text-success">Remise le {formatDate(r.date)} : {r.nature}</p>)}
                    </li>
                  ))}
                </ul>
              ) : <EmptyState title="Aucune demande" />}
            </Card>
          </>
        )}
      </Etat>
    </div>
  );
}

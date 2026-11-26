import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarCheck, Phone, Video, XCircle } from "lucide-react";
import { useState } from "react";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle, Input, Label, Select } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { CreneauRdv, ModeRdv, RendezVous } from "@/lib/types";
import { cn } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

const BASE = "/portail/rendez-vous";
const MOTIFS = [
  ["ecoute", "Besoin d'écoute"],
  ["conseil", "Conseil spirituel"],
  ["priere", "Prière"],
  ["famille", "Couple et famille"],
  ["deuil", "Deuil ou épreuve"],
  ["sacrement", "Baptême, mariage, présentation"],
  ["autre", "Autre"],
] as const;
const MODES: Record<ModeRdv, string> = { sur_place: "Sur place", telephone: "Par téléphone", visio: "En visio" };
const TEINTES: Record<string, string> = { demande: "bg-warning/15 text-warning", confirme: "bg-success/15 text-success", honore: "bg-surface-muted text-muted" };

function MesRendezVous({ liste }: { liste: RendezVous[] }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const annuler = useMutation({
    mutationFn: async (id: number) => {
      await ensureCsrf();
      return api<RendezVous>(`${BASE}/${id}/annuler/`, { method: "POST" });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["rendez-vous"] });
      qc.invalidateQueries({ queryKey: ["creneaux"] });
      notifier("Rendez-vous annulé");
    },
  });
  if (!liste.length) return <EmptyState title="Aucun rendez-vous" />;
  return (
    <ul className="divide-y divide-border px-5 pb-3">
      {liste.map((r) => (
        <li key={r.id} className="space-y-1 py-3 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium text-foreground">{r.motif_label}</span>
            <Badge className={cn("ml-auto", TEINTES[r.statut] ?? "bg-surface-muted text-muted")}>{r.statut_label}</Badge>
          </div>
          <p className="flex items-center gap-1.5 text-muted">
            {r.mode === "visio" ? <Video className="size-4" aria-hidden /> : r.mode === "telephone" ? <Phone className="size-4" aria-hidden /> : <CalendarCheck className="size-4" aria-hidden />}
            {r.mode_label} · {r.quand}{r.pasteur ? ` · ${r.pasteur}` : ""}{r.lieu ? ` · ${r.lieu}` : ""}
          </p>
          {r.note_pasteur && <p className="rounded-lg bg-surface-muted px-3 py-2 text-foreground">Message de votre pasteur : {r.note_pasteur}</p>}
          {r.lien_visio && /^https:\/\//.test(r.lien_visio) && (
            <a href={r.lien_visio} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-medium text-primary hover:underline">
              <Video className="size-4" aria-hidden /> Rejoindre la visio
            </a>
          )}
          {r.annulable && (
            <Button variant="ghost" size="sm" className="text-danger" onClick={() => annuler.mutate(r.id)} disabled={annuler.isPending}>
              <XCircle /> Annuler
            </Button>
          )}
        </li>
      ))}
    </ul>
  );
}

function Reservation({ creneaux }: { creneaux: CreneauRdv[] }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const [creneau, setCreneau] = useState<number | "libre" | null>(null);
  const [f, setF] = useState({ motif: "ecoute", mode: "sur_place" as ModeRdv, message: "", telephone: "" });
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const choisi = typeof creneau === "number" ? creneaux.find((c) => c.id === creneau) : null;
  const modes = choisi ? choisi.modes : (Object.keys(MODES) as ModeRdv[]);
  const mode = modes.includes(f.mode) ? f.mode : modes[0];
  const envoyer = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api<RendezVous>(`${BASE}/`, { method: "POST", body: { ...f, mode, creneau: typeof creneau === "number" ? creneau : null } });
    },
    onSuccess: (r) => {
      setCreneau(null);
      setF({ ...f, message: "" });
      setErreurs({});
      qc.invalidateQueries({ queryKey: ["rendez-vous"] });
      qc.invalidateQueries({ queryKey: ["creneaux"] });
      notifier(r.statut === "confirme" ? "Rendez-vous confirmé" : "Demande envoyée : votre pasteur vous proposera un horaire");
    },
    onError: (e) => setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message }),
  });
  return (
    <form className="space-y-4 px-5 pb-5" onSubmit={(e) => { e.preventDefault(); envoyer.mutate(); }}>
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium text-foreground">Choisissez un créneau</legend>
        {creneaux.length ? (
          <div className="grid gap-2 sm:grid-cols-2">
            {creneaux.map((c) => (
              <label key={c.id} className={cn("flex cursor-pointer items-start gap-2 rounded-lg border px-3 py-2 text-sm", creneau === c.id ? "border-primary bg-accent" : "border-border")}>
                <input type="radio" name="creneau" className="mt-1 accent-(--primary)" checked={creneau === c.id} onChange={() => setCreneau(c.id)} />
                <span>
                  <span className="block font-medium text-foreground first-letter:uppercase">{c.quand}</span>
                  <span className="block text-xs text-subtle">{c.pasteur}{c.lieu ? ` · ${c.lieu}` : ""} · {c.modes.map((m) => MODES[m].toLowerCase()).join(", ")}</span>
                </span>
              </label>
            ))}
          </div>
        ) : (
          <p className="text-sm text-muted">Aucun créneau publié pour le moment.</p>
        )}
        <label className={cn("flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm", creneau === "libre" ? "border-primary bg-accent" : "border-border")}>
          <input type="radio" name="creneau" className="accent-(--primary)" checked={creneau === "libre"} onChange={() => setCreneau("libre")} />
          Aucun créneau ne me convient : je demande un rendez-vous, mon pasteur me proposera un horaire
        </label>
        {erreurs.creneau && <p className="text-xs text-danger">{erreurs.creneau}</p>}
      </fieldset>
      {creneau !== null && (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1">
              <Label htmlFor="r-motif">Motif</Label>
              <Select id="r-motif" className="h-10 w-full" value={f.motif} onChange={(e) => setF({ ...f, motif: e.target.value })}>
                {MOTIFS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </Select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="r-mode">Entretien</Label>
              <Select id="r-mode" className="h-10 w-full" value={mode} onChange={(e) => setF({ ...f, mode: e.target.value as ModeRdv })}>
                {modes.map((m) => <option key={m} value={m}>{MODES[m]}</option>)}
              </Select>
              {erreurs.mode && <p className="text-xs text-danger">{erreurs.mode}</p>}
            </div>
          </div>
          {mode === "telephone" && (
            <div className="space-y-1">
              <Label htmlFor="r-tel">Numéro où vous joindre</Label>
              <Input id="r-tel" type="tel" maxLength={30} value={f.telephone} onChange={(e) => setF({ ...f, telephone: e.target.value })} placeholder="Laisser vide pour utiliser le numéro de votre profil" />
              {erreurs.telephone && <p className="text-xs text-danger">{erreurs.telephone}</p>}
            </div>
          )}
          <div className="space-y-1">
            <Label htmlFor="r-message">Précisions (facultatif, confidentiel)</Label>
            <textarea id="r-message" rows={3} maxLength={2000} value={f.message} onChange={(e) => setF({ ...f, message: e.target.value })}
              className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-foreground" />
            <p className="text-xs text-subtle">Seuls vous et les pasteurs de votre assemblée pouvez lire ce message.</p>
          </div>
          {erreurs.detail && <p role="alert" className="text-sm text-danger">{erreurs.detail}</p>}
          <Button type="submit" disabled={envoyer.isPending}>
            <CalendarCheck /> {typeof creneau === "number" ? "Réserver ce créneau" : "Envoyer ma demande"}
          </Button>
        </>
      )}
    </form>
  );
}

export default function RendezVousPage() {
  useTitre("Rendez-vous pastoral");
  const ouvert = useEspaceOuvert("rendez_vous");
  const mes = useQuery({ queryKey: ["rendez-vous"], queryFn: () => api<RendezVous[]>(`${BASE}/`), enabled: ouvert });
  const creneaux = useQuery({ queryKey: ["creneaux"], queryFn: () => api<CreneauRdv[]>(`${BASE}/creneaux/`), enabled: ouvert });
  if (!ouvert) return <EspaceFerme titre="Les rendez-vous pastoraux ne sont pas encore ouverts">Ils seront disponibles ici dès leur ouverture pour votre assemblée.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Card>
        <CardHeader><CardTitle>Prendre rendez-vous avec un pasteur</CardTitle></CardHeader>
        <Etat requete={creneaux} lignes={2}>{(cs) => <Reservation creneaux={cs} />}</Etat>
      </Card>
      <Card>
        <CardHeader><CardTitle>Mes rendez-vous</CardTitle></CardHeader>
        <Etat requete={mes} lignes={2}>{(liste) => <MesRendezVous liste={liste} />}</Etat>
      </Card>
    </div>
  );
}

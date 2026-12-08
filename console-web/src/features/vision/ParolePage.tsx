import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpenText, CheckCircle2, ChevronLeft, ChevronRight, History, Trash2 } from "lucide-react";
import { useState } from "react";
import { EditeurTexte } from "@/features/communication/eglise/EditeurTexte";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Switch } from "@/components/ui/field";
import { Badge, Card, Input, Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, apiForm, ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";
import { type Codes, dateFr, fond, MOIS, type Parole, SOURCES } from "./vision";

type Jour = {
  date: string;
  fete: string | null;
  saison: string | null;
  temps_forts: string[];
  programme: { id: number; statut: string; reference: string } | null;
  parole: Parole | null;
  passe: boolean;
  aujourdhui: boolean;
};
type Calendrier = { annee: number; mois: number; jours: Jour[] };
type Programme = { id: number; date: string; reference: string; texte: string; meditation: string; statut: string; audio: string | null; valide_par: string | null };

/** Carte de la Parole telle qu'elle apparaît dans l'application (fond circonstanciel). */
export function CarteParole({ p }: { p: Parole }) {
  const f = fond(p.fond);
  return (
    <div className="rounded-2xl p-5 shadow-md" style={{ background: f.fond, color: f.encre }}>
      <p className="text-[11px] font-semibold uppercase tracking-widest" style={{ color: f.accent }}>{p.contexte || "Parole du jour"}</p>
      <p className="mt-2 font-serif text-lg leading-snug">« {p.texte} »</p>
      <p className="mt-2 text-sm font-semibold" style={{ color: f.accent }}>{p.reference}</p>
    </div>
  );
}

function PanneauJour({ jour, codes, onClose }: { jour: Jour; codes: Codes; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const programmes = useQuery({ queryKey: ["vision-programmes"], queryFn: () => api<Programme[]>("/console/vision/programmes/") });
  const existant = programmes.data?.find((p) => p.date === jour.date);
  const [f, setF] = useState<{ reference: string; meditation: string; valider: boolean } | null>(null);
  const [audio, setAudio] = useState<File | null>(null);
  const [erreur, setErreur] = useState("");
  const valeurs = f ?? { reference: existant?.reference ?? "", meditation: existant?.meditation ?? "", valider: codes.droits.manage };
  const modifiable = !jour.passe && !(jour.aujourdhui && jour.parole?.enregistree);
  const rafraichir = () => {
    qc.invalidateQueries({ queryKey: ["vision-programmes"] });
    qc.invalidateQueries({ queryKey: ["vision-calendrier"] });
  };
  const programmer = async () => {
    setErreur("");
    const form = new FormData();
    form.append("date", jour.date);
    form.append("reference", valeurs.reference);
    form.append("meditation", valeurs.meditation);
    form.append("valider", String(valeurs.valider));
    if (audio) form.append("audio", audio);
    try {
      await apiForm("/console/vision/programmes/", form);
      rafraichir();
      toast.success("Parole programmée.");
      onClose();
    } catch (e) {
      setErreur(e instanceof ApiError && Object.keys(e.fields).length ? Object.values(e.fields).join(" ") : (e as Error).message);
    }
  };
  const valider = async () => {
    await api(`/console/vision/programmes/${existant!.id}/`, { method: "POST" });
    rafraichir();
    toast.success("Parole validée pastoralement.");
  };
  const supprimer = async () => {
    await api(`/console/vision/programmes/${existant!.id}/`, { method: "DELETE" });
    rafraichir();
    toast.success("Programmation retirée : le moteur choisira la parole du jour.");
    onClose();
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-3xl" title={`Parole du ${dateFr(jour.date)}`}
      description="Priorité : verset officiel programmé et validé > célébration chrétienne > temps fort ABMCI > thème spirituel > sélection quotidienne."
      footer={<><Button variant="outline" onClick={onClose}>Fermer</Button>{modifiable && codes.droits.create && <Button onClick={programmer} disabled={!valeurs.reference.trim()}>Programmer</Button>}</>}>
      <div className="grid gap-5 md:grid-cols-2">
        <div className="space-y-3">
          <p className="text-xs font-medium text-muted">{jour.parole?.enregistree ? "Parole diffusée" : "Aperçu (décision prévisionnelle)"}</p>
          {jour.parole ? <CarteParole p={jour.parole} /> : <p className="text-sm text-muted">Aucune édition biblique disponible.</p>}
          {jour.parole && <Badge className={SOURCES[jour.parole.source]}>{jour.parole.source_libelle}</Badge>}
          <ul className="space-y-1 text-xs text-muted">
            {jour.fete && <li>Fête : {jour.fete}</li>}
            {jour.saison && <li>Temps liturgique : {jour.saison}</li>}
            {jour.temps_forts.map((t) => <li key={t}>Temps fort : {t}</li>)}
          </ul>
        </div>
        <div className="space-y-3">
          {existant && (
            <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border p-3 text-sm">
              <span className="flex-1">Programmé : <strong>{existant.reference}</strong></span>
              <Badge className={existant.statut === "valide" ? "bg-emerald-100 text-emerald-900" : "bg-amber-100 text-amber-900"}>{existant.statut === "valide" ? "Validé" : "Brouillon (non diffusé)"}</Badge>
              {existant.statut !== "valide" && codes.droits.manage && <Button size="sm" onClick={valider}><CheckCircle2 /> Valider</Button>}
              {modifiable && codes.droits.delete && <Button size="sm" variant="ghost" aria-label="Retirer la programmation" onClick={supprimer}><Trash2 /></Button>}
            </div>
          )}
          {modifiable && codes.droits.create ? (
            <>
              {erreur && <p role="alert" className="rounded-lg bg-red-50 p-2 text-sm text-red-800">{erreur}</p>}
              <Field label="Verset officiel" hint="Ex. : Jean 3:16-18 (texte lu dans l'édition LSG)">{(p) => <Input {...p} value={valeurs.reference} onChange={(e) => setF({ ...valeurs, reference: e.target.value })} />}</Field>
              <Field label="Méditation (facultative)">{(p) => <EditeurTexte id={p.id} valeur={valeurs.meditation} onChange={(v) => setF({ ...valeurs, meditation: v })} medias={[]} lignes={5} apercuUrl="/console/vision/apercu/" />}</Field>
              <Field label="Audio (facultatif)">{(p) => <input {...p} type="file" accept="audio/*" className="block w-full text-sm" onChange={(e) => setAudio(e.target.files?.[0] ?? null)} />}</Field>
              {codes.droits.manage && <label className="flex items-center gap-2 text-sm"><Switch checked={valeurs.valider} onChange={(v) => setF({ ...valeurs, valider: v })} label="Valider" /> Valider pastoralement dès l'enregistrement</label>}
            </>
          ) : <p className="text-sm text-muted">{jour.passe || jour.parole?.enregistree ? "Parole déjà diffusée : l'historique n'est pas modifiable." : "Programmation réservée aux rédacteurs."}</p>}
        </div>
      </div>
    </Dialog>
  );
}

export function VisionParolePage() {
  const now = new Date();
  const [m, setM] = useState({ annee: now.getFullYear(), mois: now.getMonth() + 1 });
  const [vue, setVue] = useState<"calendrier" | "historique">("calendrier");
  const [jour, setJour] = useState<Jour | null>(null);
  const codes = useQuery({ queryKey: ["vision-codes"], queryFn: () => api<Codes>("/console/vision/codes/") });
  const cal = useQuery({ queryKey: ["vision-calendrier", m], queryFn: () => api<Calendrier>(`/console/vision/calendrier/?annee=${m.annee}&mois=${m.mois}`), enabled: vue === "calendrier" });
  const hist = useQuery({ queryKey: ["vision-historique"], queryFn: () => api<(Parole & { date: string })[]>("/console/vision/historique/?jours=90"), enabled: vue === "historique" });
  const decaler = (n: number) => setM(({ annee, mois }) => { const d = new Date(annee, mois - 1 + n, 1); return { annee: d.getFullYear(), mois: d.getMonth() + 1 }; });
  const premier = cal.data ? (new Date(`${cal.data.jours[0].date}T12:00:00`).getDay() + 6) % 7 : 0;
  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><BookOpenText className="size-5 text-primary" /> Parole du jour</h1>
          <p className="text-sm text-muted">Calendrier annuel : fêtes chrétiennes calculées, temps forts, thèmes et versets officiels programmés. Génération quotidienne à 00:07 (Abidjan), notification à l'heure choisie par chacun (06:00 par défaut).</p>
        </div>
        <div className="flex gap-2">
          <Button variant={vue === "calendrier" ? "subtle" : "outline"} onClick={() => setVue("calendrier")}>Calendrier</Button>
          <Button variant={vue === "historique" ? "subtle" : "outline"} onClick={() => setVue("historique")}><History /> Historique</Button>
        </div>
      </div>
      {vue === "calendrier" ? (
        <Card className="p-4">
          <div className="mb-3 flex items-center justify-between">
            <Button variant="ghost" size="icon" aria-label="Mois précédent" onClick={() => decaler(-1)}><ChevronLeft /></Button>
            <h2 className="text-base font-semibold capitalize">{MOIS[m.mois - 1]} {m.annee}</h2>
            <Button variant="ghost" size="icon" aria-label="Mois suivant" onClick={() => decaler(1)}><ChevronRight /></Button>
          </div>
          {cal.isPending ? <Skeleton className="h-96" /> : cal.isError ? <ErrorState message={cal.error.message} onRetry={() => cal.refetch()} /> : (
            <div className="grid grid-cols-7 gap-1.5 text-xs">
              {["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"].map((d) => <div key={d} className="px-1 text-center font-medium text-subtle">{d}</div>)}
              {Array.from({ length: premier }, (_, i) => <div key={`v${i}`} />)}
              {cal.data.jours.map((j) => (
                <button key={j.date} type="button" onClick={() => setJour(j)}
                  className={cn("flex min-h-28 flex-col gap-1 rounded-lg border p-1.5 text-left hover:border-primary", j.aujourdhui ? "border-primary ring-1 ring-primary" : "border-border", j.passe && "opacity-70")}>
                  <span className="flex items-center justify-between"><span className="font-semibold">{Number(j.date.slice(8))}</span>{j.programme && <span title="Verset programmé" className={cn("size-2 rounded-full", j.programme.statut === "valide" ? "bg-indigo-600" : "bg-amber-500")} />}</span>
                  {j.fete && <span className="truncate font-medium text-amber-800">{j.fete}</span>}
                  {j.temps_forts[0] && <span className="truncate text-emerald-800">{j.temps_forts[0]}</span>}
                  {j.parole && <span className="truncate text-foreground">{j.parole.reference}</span>}
                  {j.parole && <span className={cn("mt-auto w-fit rounded px-1 py-0.5 text-[10px]", SOURCES[j.parole.source])}>{j.parole.source_libelle}</span>}
                </button>
              ))}
            </div>
          )}
        </Card>
      ) : (
        <Card>
          {hist.isPending ? <Skeleton className="m-5 h-40" /> : hist.isError ? <ErrorState message={hist.error.message} /> : (
            <ul className="divide-y divide-border">
              {hist.data.map((p) => (
                <li key={p.date} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                  <span className="w-36 shrink-0 text-subtle">{dateFr(p.date)}</span>
                  <span className="min-w-0 flex-1"><strong>{p.reference}</strong> <span className="text-muted">— {p.contexte}</span></span>
                  <Badge className={SOURCES[p.source]}>{p.source_libelle}</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
      {jour && codes.data && <PanneauJour jour={jour} codes={codes.data} onClose={() => setJour(null)} />}
    </div>
  );
}

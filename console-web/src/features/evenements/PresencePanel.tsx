import "leaflet/dist/leaflet.css";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import L from "leaflet";
import { Download, MapPinned, Printer, QrCode, Radar, Save, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Switch } from "@/components/ui/field";
import { Badge, Card, CardHeader, CardTitle, Input, Skeleton } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";

type Zone = {
  existe: boolean; herite: boolean; actif: boolean; latitude: number | null; longitude: number | null; rayon_m: number;
  libelle_lieu: string; ouverture_min: number; fermeture_min: number; rappels: number[]; intervalle_min: number;
  qr_dynamique: boolean; ouverture?: string; fermeture?: string; planning?: number[]; source_position?: string | null;
};
type Supervision = {
  pointage: "inactif" | "a_venir" | "ouvert" | "ferme" | null; horodatage: string;
  compteurs: { detectes: number; en_attente: number; sortis: number; confirmes_apres_detection: number; confirmes_total: number; refus: number; taux_confirmation: number | null };
  personnes: { nom: string; etat: string; premiere_entree: string | null; derniere_position: string | null; derniere_sortie: string | null; distance_m: number | null; entrees: number }[];
};

const ABIDJAN: [number, number] = [5.345, -4.024];
const ETATS: Record<string, [string, string]> = {
  dans_zone: ["En attente du scan", "bg-amber-100 text-amber-900"],
  hors_zone: ["Sorti de la zone", "bg-surface-muted text-muted"],
  confirmee: ["Présence confirmée", "bg-emerald-100 text-emerald-900"],
  refusee: ["Ne participe pas", "bg-red-50 text-red-800"],
};
const POINTAGE: Record<string, string> = { inactif: "Désactivé", a_venir: "Pointage à venir", ouvert: "Pointage ouvert", ferme: "Pointage fermé" };
const heure = (iso: string | null) => (iso ? new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) : "—");

/** Carte : clic ou glisser le repère pour placer la zone ; le cercle montre le rayon. */
function CarteZone({ lat, lng, rayon, modifiable, onChange }: { lat: number | null; lng: number | null; rayon: number; modifiable: boolean; onChange: (lat: number, lng: number) => void }) {
  const conteneur = useRef<HTMLDivElement>(null);
  const carte = useRef<L.Map | null>(null);
  const repere = useRef<L.Marker | null>(null);
  const cercle = useRef<L.Circle | null>(null);
  const rappel = useRef(onChange);
  rappel.current = onChange;

  useEffect(() => {
    if (!conteneur.current) return;
    const m = L.map(conteneur.current, { scrollWheelZoom: false }).setView(lat !== null && lng !== null ? [lat, lng] : ABIDJAN, lat !== null ? 16 : 11);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' }).addTo(m);
    if (modifiable) m.on("click", (e: L.LeafletMouseEvent) => rappel.current(e.latlng.lat, e.latlng.lng));
    carte.current = m;
    return () => { m.remove(); carte.current = null; repere.current = null; cercle.current = null; };
  }, [modifiable]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const m = carte.current;
    if (!m || lat === null || lng === null) return;
    if (!repere.current) {
      const icone = L.divIcon({ className: "", html: '<div style="width:18px;height:18px;border-radius:9999px;background:#4f46e5;border:3px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.4)"></div>', iconSize: [18, 18], iconAnchor: [9, 9] });
      repere.current = L.marker([lat, lng], { draggable: modifiable, icon: icone, keyboard: false }).addTo(m);
      repere.current.on("dragend", () => { const p = repere.current!.getLatLng(); rappel.current(p.lat, p.lng); });
      cercle.current = L.circle([lat, lng], { radius: rayon, color: "#4f46e5", weight: 2, fillOpacity: 0.12 }).addTo(m);
      m.setView([lat, lng], 16);
    } else {
      repere.current.setLatLng([lat, lng]);
      cercle.current?.setLatLng([lat, lng]);
    }
    cercle.current?.setRadius(rayon);
  }, [lat, lng, rayon, modifiable]);

  return <div ref={conteneur} role="region" aria-label="Carte de la zone de présence" className="relative isolate z-0 h-72 w-full overflow-hidden rounded-lg border border-border" />;
}

function QrDynamique({ id, onClose }: { id: number; onClose: () => void }) {
  const q = useQuery({ queryKey: ["qr-dynamique", id], queryFn: () => api<{ svg: string; expire_dans: number }>(`/console/evenements/${id}/presence/qr/`), refetchInterval: 10_000 });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-xl" title="QR code dynamique"
      description="À projeter ou afficher sur un écran sur place : il change toutes les 30 secondes, une photo transmise ne suffit donc pas pour pointer à distance.">
      {q.data ? <img src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(q.data.svg)}`} alt="QR code de présence dynamique" className="mx-auto aspect-square w-full max-w-sm bg-white p-2" /> : <Skeleton className="mx-auto aspect-square w-full max-w-sm" />}
    </Dialog>
  );
}

export function PresencePanel({ id, modifiable }: { id: number; modifiable: boolean }) {
  const qc = useQueryClient();
  const toast = useToast();
  const zone = useQuery({ queryKey: ["presence-zone", id], queryFn: () => api<Zone>(`/console/evenements/${id}/presence/`) });
  const [f, setF] = useState<Zone | null>(null);
  const [rappelsTexte, setRappelsTexte] = useState("");
  const [erreur, setErreur] = useState("");
  const [qr, setQr] = useState(false);
  useEffect(() => {
    if (zone.data) { setF(zone.data); setRappelsTexte(zone.data.rappels.join(", ")); }
  }, [zone.data]);
  const supervision = useQuery({
    queryKey: ["presence-supervision", id], queryFn: () => api<Supervision>(`/console/evenements/${id}/presence/supervision/`),
    enabled: !!zone.data?.existe, refetchInterval: (q) => (q.state.data?.pointage === "ouvert" || q.state.data?.pointage === "a_venir" ? 10_000 : false),
  });

  if (zone.isError) return <Card><CardHeader><CardTitle className="flex items-center gap-2"><Radar className="size-4 text-primary" /> Présence intelligente</CardTitle></CardHeader><p className="px-5 pb-5 text-sm text-danger">Configuration indisponible : {zone.error.message}</p></Card>;
  if (zone.isPending || !f) return <Card><Skeleton className="m-5 h-40" /></Card>;
  const enregistrer = async () => {
    setErreur("");
    const rappels = rappelsTexte.split(/[,;\s]+/).filter(Boolean).map(Number);
    if (rappels.some((n) => !Number.isInteger(n) || n < 1 || n > 240)) { setErreur("Rappels : minutes entières de 1 à 240, séparées par des virgules."); return; }
    if (f.latitude === null || f.longitude === null) { setErreur("Placez la zone sur la carte."); return; }
    try {
      const r = await api<Zone>(`/console/evenements/${id}/presence/`, { method: "PUT", body: { ...f, rappels } });
      qc.setQueryData(["presence-zone", id], r);
      qc.invalidateQueries({ queryKey: ["presence-supervision", id] });
      toast.success(r.actif ? "Présence intelligente activée : les téléphones rechargent leurs zones." : "Présence intelligente désactivée.");
    } catch (e) {
      setErreur(e instanceof ApiError && Object.keys(e.fields).length ? Object.entries(e.fields).map(([k, v]) => `${k} : ${v}`).join(" · ") : (e as Error).message);
    }
  };
  const supprimer = async () => {
    const r = await api<Zone>(`/console/evenements/${id}/presence/`, { method: "DELETE" });
    qc.setQueryData(["presence-zone", id], r);
    toast.success("Zone supprimée : rappels annulés sur les téléphones.");
  };
  const s = supervision.data;
  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center gap-2">
        <CardTitle className="flex flex-1 items-center gap-2"><Radar className="size-4 text-primary" /> Présence intelligente</CardTitle>
        {zone.data?.existe && <Badge className={zone.data.actif ? "bg-emerald-100 text-emerald-900" : "bg-surface-muted text-muted"}>{zone.data.actif ? "Activée" : "Désactivée"}</Badge>}
        {s?.pointage && <Badge>{POINTAGE[s.pointage]}</Badge>}
      </CardHeader>
      <div className="grid gap-5 px-5 pb-5 lg:grid-cols-[1fr_320px]">
        <div className="space-y-3">
          <p className="text-sm text-muted">Les fidèles présents dans la zone (géorepérage de leur téléphone, avec leur accord) sont invités à scanner le QR code ; la présence n'est jamais validée sans scan. Rappels jusqu'au scan, au refus, à la sortie de la zone ou à la fermeture du pointage.</p>
          {zone.data?.herite && <p className="rounded-lg bg-accent px-3 py-2 text-xs text-primary">Zone de l'événement d'origine de la série : la modifier ici la modifie pour toutes les dates.</p>}
          <CarteZone lat={f.latitude} lng={f.longitude} rayon={f.rayon_m} modifiable={modifiable} onChange={(lat, lng) => setF({ ...f, latitude: Number(lat.toFixed(6)), longitude: Number(lng.toFixed(6)) })} />
          {modifiable && <p className="text-xs text-subtle"><MapPinned className="mr-1 inline size-3.5" />Cliquez sur la carte ou faites glisser le repère.{f.source_position === "assemblee" && !zone.data?.existe ? " Position proposée : celle de l'assemblée." : ""}</p>}
        </div>
        <fieldset disabled={!modifiable} className="space-y-3">
          <label className="flex items-center gap-2 text-sm"><Switch checked={f.actif} onChange={(v) => setF({ ...f, actif: v })} label="Activer" /> Activer la présence intelligente</label>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Latitude">{(p) => <Input {...p} type="number" step="0.000001" value={f.latitude ?? ""} onChange={(e) => setF({ ...f, latitude: e.target.value === "" ? null : Number(e.target.value) })} />}</Field>
            <Field label="Longitude">{(p) => <Input {...p} type="number" step="0.000001" value={f.longitude ?? ""} onChange={(e) => setF({ ...f, longitude: e.target.value === "" ? null : Number(e.target.value) })} />}</Field>
          </div>
          <Field label={`Rayon : ${f.rayon_m} m`} hint="30 à 2 000 m ; 100 à 200 m conviennent à un lieu de culte">
            {(p) => <input {...p} type="range" min={30} max={2000} step={10} value={f.rayon_m} onChange={(e) => setF({ ...f, rayon_m: Number(e.target.value) })} className="w-full accent-(--primary)" />}
          </Field>
          <Field label="Lieu externe (facultatif)">{(p) => <Input {...p} maxLength={160} value={f.libelle_lieu} onChange={(e) => setF({ ...f, libelle_lieu: e.target.value })} />}</Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Ouverture (min avant)">{(p) => <Input {...p} type="number" min={0} max={240} value={f.ouverture_min} onChange={(e) => setF({ ...f, ouverture_min: Number(e.target.value) })} />}</Field>
            <Field label="Fermeture (min après le début)">{(p) => <Input {...p} type="number" min={0} max={1440} value={f.fermeture_min} onChange={(e) => setF({ ...f, fermeture_min: Number(e.target.value) })} />}</Field>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Rappels (min)" hint="Après la détection">{(p) => <Input {...p} value={rappelsTexte} onChange={(e) => setRappelsTexte(e.target.value)} />}</Field>
            <Field label="Puis toutes les (min)">{(p) => <Input {...p} type="number" min={5} max={120} value={f.intervalle_min} onChange={(e) => setF({ ...f, intervalle_min: Number(e.target.value) })} />}</Field>
          </div>
          <label className="flex items-center gap-2 text-sm"><Switch checked={f.qr_dynamique} onChange={(v) => setF({ ...f, qr_dynamique: v })} label="QR dynamique" /> Exiger le QR dynamique (écran sur place)</label>
          {erreur && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-800">{erreur}</p>}
          {modifiable && (
            <div className="flex flex-wrap gap-2">
              <Button type="button" onClick={enregistrer}><Save /> Enregistrer</Button>
              {zone.data?.existe && !zone.data.herite && <Button type="button" variant="ghost" onClick={supprimer}><Trash2 /> Supprimer</Button>}
            </div>
          )}
          {zone.data?.existe && zone.data.planning && zone.data.planning.length > 0 && (
            <p className="text-xs text-subtle">Exemple pour une détection à l'ouverture : rappels à {zone.data.planning.slice(0, 6).join(", ")} min…</p>
          )}
          {zone.data?.existe && zone.data.qr_dynamique && <Button type="button" variant="outline" onClick={() => setQr(true)}><QrCode /> Afficher le QR dynamique</Button>}
        </fieldset>
      </div>
      {zone.data?.existe && (
        <div className="border-t border-border px-5 py-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold">Supervision en temps réel</h3>
            {s && <span className="text-xs text-subtle">Mise à jour {heure(s.horodatage)}{s.pointage === "ouvert" ? " · toutes les 10 s" : ""}</span>}
          </div>
          {!s ? <Skeleton className="h-20" /> : (
            <>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
                {[["Détectés", s.compteurs.detectes], ["En attente", s.compteurs.en_attente], ["Confirmés", s.compteurs.confirmes_apres_detection], ["Sortis", s.compteurs.sortis],
                  ["Taux de confirmation", s.compteurs.taux_confirmation === null ? "—" : `${s.compteurs.taux_confirmation} %`]].map(([l, v]) => (
                  <div key={String(l)} className="rounded-lg border border-border p-3"><p className="text-xs text-muted">{l}</p><p className="text-xl font-semibold">{v}</p></div>
                ))}
              </div>
              <p className="mt-2 text-xs text-subtle">{s.compteurs.confirmes_total} présence(s) confirmée(s) au total (avec ou sans détection) · {s.compteurs.refus} refus.</p>
              {s.personnes.length > 0 && (
                <ul className="mt-3 max-h-64 divide-y divide-border overflow-y-auto rounded-lg border border-border text-sm">
                  {s.personnes.map((p, i) => (
                    <li key={i} className="flex flex-wrap items-center gap-2 px-3 py-2">
                      <span className="min-w-0 flex-1 truncate">{p.nom}</span>
                      <span className="text-xs text-subtle">détecté {heure(p.premiere_entree)}{p.entrees > 1 ? ` · ${p.entrees} entrées` : ""}{p.distance_m !== null ? ` · ${p.distance_m} m` : ""}</span>
                      <Badge className={cn(ETATS[p.etat]?.[1])}>{ETATS[p.etat]?.[0] ?? p.etat}</Badge>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </div>
      )}
      {qr && <QrDynamique id={id} onClose={() => setQr(false)} />}
    </Card>
  );
}

/** Affiche A4 « Confirmez votre présence » générée par le serveur : aperçu, téléchargement, impression. */
export function AffichePresence({ id, titre, onClose }: { id: number; titre: string; onClose: () => void }) {
  const cadre = useRef<HTMLIFrameElement>(null);
  const zone = useQuery({ queryKey: ["presence-zone", id], queryFn: () => api<Zone>(`/console/evenements/${id}/presence/`) });
  const url = `/api/v2/console/evenements/${id}/affiche-presence.pdf`;
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-4xl" title={`Affiche de présence — ${titre}`}
      description="PDF A4 portrait prêt à imprimer, généré à partir des données de l'événement (QR code de présence vectoriel)."
      footer={<>
        <Button variant="outline" asChild><a href={`${url}?telecharger=1`}><Download /> Télécharger</a></Button>
        <Button onClick={() => cadre.current?.contentWindow?.print()}><Printer /> Imprimer</Button>
      </>}>
      {zone.data?.existe && zone.data.actif && zone.data.qr_dynamique && (
        <p role="alert" className="mb-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">Le QR dynamique est exigé pour cet événement : le QR imprimé ne sera pas accepté tant que cette option est activée.</p>
      )}
      <iframe ref={cadre} src={url} title="Aperçu de l'affiche A4" className="h-[70vh] w-full rounded-lg border border-border bg-white" />
    </Dialog>
  );
}

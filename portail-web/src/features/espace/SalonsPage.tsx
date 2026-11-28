import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Mic, Plus, Users } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, Input, Label } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { Salon } from "@/lib/types";
import { formatDateTime, formatHeure } from "@/lib/utils";
import { useSalleOptionnelle } from "@/features/salons/salle";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

export default function SalonsPage() {
  useTitre("Salons de prière");
  const ouvert = useEspaceOuvert("salons_priere");
  const qc = useQueryClient();
  const notifier = useToast();
  const seance = useSalleOptionnelle();
  const enSeance = (s: Salon) => !!seance?.room && seance.salon?.id === s.id && seance.etat !== "deconnecte";
  const salons = useQuery({ queryKey: ["salons"], queryFn: () => api<Salon[]>("/portail/salons-priere/"), enabled: ouvert, refetchInterval: 60_000 });
  const inscription = useMutation({
    mutationFn: async ({ s, venir }: { s: Salon; venir: boolean }) => {
      await ensureCsrf();
      return api(`/portail/salons-priere/${s.id}/inscription/`, { method: venir ? "POST" : "DELETE" });
    },
    onSuccess: (_r, { venir }) => {
      qc.invalidateQueries({ queryKey: ["salons"] });
      if (venir) notifier("Inscription enregistrée : vous serez prévenu avant le début");
    },
  });
  if (!ouvert) return <EspaceFerme titre="Les salons de prière ne sont pas encore ouverts">Ils seront disponibles ici dès leur ouverture.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Organiser />
      <Etat requete={salons} lignes={3}>
        {(liste) => liste.length ? (
          <ul className="space-y-3">
            {liste.map((s) => (
              <li key={s.id}>
                <Card className="space-y-2 p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <Mic className="size-4 text-primary" aria-hidden />
                    <h2 className="font-semibold text-foreground"><Link to={`/espace/salons/${s.id}`} className="hover:underline">{s.titre}</Link></h2>
                    {(s.statut === "en_direct" || s.en_cours) && <Badge className="bg-success/15 text-success">En cours</Badge>}
                    {s.mon_statut === "invite" && <Badge>Invitation</Badge>}
                    {s.mode === "integre" && <Badge className="bg-surface-muted text-muted">Salle intégrée</Badge>}
                  </div>
                  <p className="text-sm text-muted">{formatDateTime(s.debut)} – {formatHeure(s.fin)}{s.eglise ? ` · ${s.eglise}` : ""}</p>
                  {s.moderateurs.length > 0 && <p className="text-xs text-subtle">Animé par {s.moderateurs.join(", ")}</p>}
                  {s.sujets && <p className="whitespace-pre-line rounded-lg bg-surface-muted px-3 py-2 text-sm text-foreground">{s.sujets}</p>}
                  <div className="flex flex-wrap items-center gap-2">
                    {s.mode === "integre" && (s.salle_ouverte || s.animateur) && <Button asChild><Link to={`/espace/salons/${s.id}`}><Mic /> {enSeance(s) ? "Revenir à la salle" : "Entrer"}</Link></Button>}
                    {s.mode !== "integre" && s.lien && /^https:\/\//.test(s.lien) && (
                      <Button asChild><a href={s.lien} target="_blank" rel="noopener noreferrer"><Mic /> Rejoindre le salon</a></Button>
                    )}
                    {s.inscrit ? (
                      <>
                        {!s.lien && <span className="text-sm text-muted">Le lien sera disponible à {formatHeure(s.ouverture)}.</span>}
                        <Button variant="ghost" size="sm" onClick={() => inscription.mutate({ s, venir: false })}>Me désinscrire</Button>
                      </>
                    ) : (
                      <Button variant="subtle" onClick={() => inscription.mutate({ s, venir: true })} disabled={inscription.isPending}>Je participe</Button>
                    )}
                    {s.inscrits !== null && <span className="ml-auto flex items-center gap-1 text-xs text-subtle"><Users className="size-3.5" aria-hidden /> {s.inscrits}</span>}
                  </div>
                </Card>
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucun salon de prière programmé" />}
      </Etat>
    </div>
  );
}

/** Organiser un salon : immédiat ou programmé, privé (sur invitation) ou ouvert ; audio d'abord. */
function Organiser() {
  const qc = useQueryClient();
  const notifier = useToast();
  const naviguer = useNavigate();
  const [ouvert, setOuvert] = useState(false);
  const [f, setF] = useState({ titre: "", sujets: "", debut: "", visibilite: "prive", duree: "60", invites: "", video: false, parole: true });
  const creer = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api<Salon>("/portail/salons-priere/", { method: "POST", body: {
        titre: f.titre, sujets: f.sujets, debut: f.debut ? new Date(f.debut).toISOString() : null, visibilite: f.visibilite,
        duree_minutes: Number(f.duree), video: f.video, parole_libre: f.parole,
        invites: f.invites.split(/[\s,;]+/).filter((x) => x.includes("@")),
      } });
    },
    onSuccess: (s) => { qc.invalidateQueries({ queryKey: ["salons"] }); naviguer(`/espace/salons/${s.id}`); },
    onError: (e) => notifier((e as Error).message),
  });
  if (!ouvert) return <Button onClick={() => setOuvert(true)}><Plus /> Organiser un salon</Button>;
  return (
    <Card className="space-y-3 p-4">
      <h2 className="font-semibold">Organiser un salon de prière</h2>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1 sm:col-span-2"><Label htmlFor="salon-titre">Titre</Label><Input id="salon-titre" maxLength={160} value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} /></div>
        <div className="space-y-1 sm:col-span-2"><Label htmlFor="salon-sujets">Sujets de prière</Label><Input id="salon-sujets" value={f.sujets} onChange={(e) => setF({ ...f, sujets: e.target.value })} /></div>
        <div className="space-y-1"><Label htmlFor="salon-debut">Début (vide : maintenant)</Label><Input id="salon-debut" type="datetime-local" value={f.debut} onChange={(e) => setF({ ...f, debut: e.target.value })} /></div>
        <div className="space-y-1"><Label htmlFor="salon-duree">Durée</Label>
          <select id="salon-duree" className="h-10 w-full rounded-lg border border-border bg-background px-2" value={f.duree} onChange={(e) => setF({ ...f, duree: e.target.value })}>
            {[30, 45, 60, 90, 120].map((d) => <option key={d} value={d}>{d} min</option>)}
          </select></div>
        <div className="space-y-1"><Label htmlFor="salon-visibilite">Qui peut rejoindre ?</Label>
          <select id="salon-visibilite" className="h-10 w-full rounded-lg border border-border bg-background px-2" value={f.visibilite} onChange={(e) => setF({ ...f, visibilite: e.target.value })}>
            <option value="prive">Privé (sur invitation)</option><option value="tous">Toute la communauté</option><option value="assemblee">Mon assemblée</option>
          </select></div>
        <div className="space-y-1"><Label htmlFor="salon-invites">Inviter (e-mails)</Label><Input id="salon-invites" value={f.invites} onChange={(e) => setF({ ...f, invites: e.target.value })} /></div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.parole} onChange={(e) => setF({ ...f, parole: e.target.checked })} /> Micros ouverts à tous</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.video} onChange={(e) => setF({ ...f, video: e.target.checked })} /> Autoriser la vidéo</label>
      </div>
      <p className="text-xs text-subtle">Aucun enregistrement. Personne ne peut activer votre micro ou votre caméra à votre place.</p>
      <div className="flex gap-2"><Button onClick={() => creer.mutate()} disabled={!f.titre.trim() || creer.isPending}>{f.debut ? "Programmer" : "Ouvrir le salon"}</Button><Button variant="ghost" onClick={() => setOuvert(false)}>Annuler</Button></div>
    </Card>
  );
}

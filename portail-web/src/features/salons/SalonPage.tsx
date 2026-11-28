import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, CalendarClock, Check, Headphones, LogOut, Mic, ShieldCheck, UserPlus, Users, Video, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, Input } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { AccesSalle, Salon } from "@/lib/types";
import { cn, formatDateTime, formatHeure, initiales } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "@/features/espace/EspaceLayout";
import { SalleImmersive } from "./SalleImmersive";
import { useSalle } from "./salle";

export { peutPublier } from "./salle";

async function ecrire<T>(chemin: string, method: "POST" | "DELETE" | "PATCH", body?: unknown) {
  await ensureCsrf();
  return api<T>(chemin, { method, body });
}

const STATUTS: Record<string, string> = { invite: "invité", accepte: "a accepté", decline: "a décliné", inscrit: "inscrit" };

export default function SalonPage() {
  const { id } = useParams();
  const ouvert = useEspaceOuvert("salons_priere");
  const qc = useQueryClient();
  const notifier = useToast();
  const seance = useSalle();
  const salon = useQuery({ queryKey: ["salon", id], queryFn: () => api<Salon>(`/portail/salons-priere/${id}/`), enabled: ouvert });
  useTitre(salon.data?.titre ?? "Salon de prière");
  const [emails, setEmails] = useState("");
  const rafraichir = () => qc.invalidateQueries({ queryKey: ["salon", id] });
  const dansCeSalon = !!seance.room && seance.salon?.id === Number(id) && seance.etat !== "deconnecte";
  // à la sortie de la salle : fiche à jour (présences, statut)
  const avant = useRef(dansCeSalon);
  useEffect(() => {
    if (avant.current && !dansCeSalon) {
      qc.invalidateQueries({ queryKey: ["salon", id] });
      if (seance.erreur) notifier(seance.erreur);
    }
    avant.current = dansCeSalon;
  }, [dansCeSalon, id, qc, seance.erreur, notifier]);
  const entrer = useMutation({
    mutationFn: () => ecrire<AccesSalle>(`/portail/salons-priere/${id}/jeton/`, "POST"),
    onSuccess: (acces) => salon.data && seance.rejoindre(salon.data, acces),
    onError: (e) => notifier((e as Error).message),
  });
  const action = useMutation({
    mutationFn: ({ chemin, method = "POST", body }: { chemin: string; method?: "POST" | "DELETE"; body?: unknown }) => ecrire(`/portail/salons-priere/${id}/${chemin}`, method, body),
    onSuccess: () => rafraichir(),
    onError: (e) => notifier((e as Error).message),
  });
  if (!ouvert) return <EspaceFerme titre="Les salons de prière ne sont pas encore ouverts">Ils seront disponibles ici dès leur ouverture.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <Etat requete={salon} lignes={3}>
        {(s) => dansCeSalon ? <SalleImmersive /> : (
          <Card className="overflow-hidden p-0">
            <div className="relative bg-gradient-to-br from-indigo-700 via-violet-700 to-fuchsia-700 px-5 pb-5 pt-6 text-white sm:px-7">
              <div aria-hidden className="pointer-events-none absolute -right-10 -top-16 size-56 rounded-full bg-white/10 blur-2xl" />
              <div className="relative flex flex-wrap items-center gap-2">
                {s.statut === "en_direct" && <span className="flex items-center gap-1 rounded-full bg-red-600 px-2.5 py-0.5 text-[11px] font-bold tracking-wide"><span className="size-1.5 rounded-full bg-white animate-[salle-direct_1.6s_ease-in-out_infinite]" />EN DIRECT</span>}
                {s.mon_statut === "invite" && <Badge className="bg-white/20 text-white">Invitation</Badge>}
                <Badge className="bg-white/15 text-white">{s.visibilite === "prive" ? "Sur invitation" : s.visibilite === "assemblee" ? "Mon assemblée" : "Ouvert à la communauté"}</Badge>
              </div>
              <h1 className="relative mt-3 text-2xl font-bold leading-tight sm:text-3xl">{s.titre}</h1>
              <p className="relative mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-white/85">
                <span className="flex items-center gap-1.5"><CalendarClock className="size-4" aria-hidden />{formatDateTime(s.debut)} – {formatHeure(s.fin)}</span>
                {s.organisateur && <span>organisé par {s.organisateur}</span>}
                {s.eglise && <span>{s.eglise}</span>}
              </p>
            </div>
            <div className="space-y-4 p-5 sm:p-7">
              {s.sujets && (
                <div>
                  <h2 className="mb-1 text-xs font-semibold uppercase tracking-wide text-subtle">Sujets de prière</h2>
                  <p className="whitespace-pre-line rounded-xl bg-surface-muted px-4 py-3 text-sm leading-relaxed">{s.sujets}</p>
                </div>
              )}
              {s.mode === "integre" && (
                <ul className="grid gap-2 text-sm sm:grid-cols-3">
                  <li className="flex items-center gap-2 rounded-xl bg-surface-muted px-3 py-2"><Headphones className="size-4 text-primary" aria-hidden />Audio d'abord{s.video ? ", vidéo facultative" : ""}</li>
                  <li className="flex items-center gap-2 rounded-xl bg-surface-muted px-3 py-2"><BookOpen className="size-4 text-violet-600" aria-hidden />Bible collaborative</li>
                  <li className="flex items-center gap-2 rounded-xl bg-surface-muted px-3 py-2"><ShieldCheck className="size-4 text-success" aria-hidden />Aucun enregistrement</li>
                </ul>
              )}
              <div className="flex flex-wrap items-center gap-2">
                {s.mode === "integre" && (s.salle_ouverte || s.animateur) && (
                  <Button className="h-11 px-5 text-base" onClick={() => entrer.mutate()} disabled={entrer.isPending || seance.etat === "connexion"}>
                    <Mic /> Rejoindre la salle
                  </Button>
                )}
                {s.mode === "integre" && !s.salle_ouverte && !s.animateur && <span className="text-sm text-muted">La salle ouvre à {formatHeure(s.ouverture)}.</span>}
                {s.mode !== "integre" && s.lien && <Button asChild><a href={s.lien} target="_blank" rel="noopener noreferrer"><Mic /> Rejoindre le salon</a></Button>}
                {s.mon_statut === "invite" && <>
                  <Button variant="subtle" onClick={() => action.mutate({ chemin: "reponse/", body: { accepter: true } })}><Check /> Accepter</Button>
                  <Button variant="ghost" onClick={() => action.mutate({ chemin: "reponse/", body: { accepter: false } })}><X /> Décliner</Button>
                </>}
                {!s.animateur && s.mon_statut !== "invite" && (s.inscrit
                  ? <Button variant="ghost" onClick={() => action.mutate({ chemin: "inscription/", method: "DELETE" })}><LogOut /> Me désinscrire</Button>
                  : <Button variant="subtle" onClick={() => action.mutate({ chemin: "inscription/" })}>Je participe</Button>)}
                {s.animateur && <Button variant="ghost" className="ml-auto text-danger" onClick={() => window.confirm("Annuler ce salon pour tous les inscrits ?") && action.mutate({ chemin: "", method: "DELETE" })}>Annuler le salon</Button>}
              </div>
              <p className="text-xs text-subtle">{s.mode === "integre" ? "Salle ouverte 15 minutes avant le début. Micro et caméra restent coupés tant que vous ne les activez pas. Vous pouvez naviguer dans le portail sans quitter la séance." : "Lien externe communiqué aux inscrits 15 minutes avant le début."}</p>
              {s.animateur && (
                <section className="space-y-3 border-t border-border pt-4">
                  <h2 className="flex items-center gap-2 text-sm font-semibold"><Users className="size-4" aria-hidden /> Invités et inscrits ({s.participants?.length ?? 0})</h2>
                  <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); action.mutate({ chemin: "inviter/", body: { emails: emails.split(/[\s,;]+/).filter((x) => x.includes("@")) } }); setEmails(""); }}>
                    <Input aria-label="Inviter par e-mail" value={emails} onChange={(e) => setEmails(e.target.value)} placeholder="Adresses e-mail (virgules)" />
                    <Button type="submit" variant="outline"><UserPlus /> Inviter</Button>
                  </form>
                  <ul className="grid gap-2 sm:grid-cols-2">
                    {(s.participants ?? []).map((p) => (
                      <li key={p.id} className="flex items-center gap-2.5 rounded-xl border border-border px-3 py-2 text-sm">
                        {p.photo ? <img src={p.photo} alt="" className="size-8 rounded-full object-cover" /> : <span aria-hidden className="grid size-8 place-items-center rounded-full bg-accent text-xs font-semibold text-primary">{initiales(p.nom)}</span>}
                        <span className="min-w-0 flex-1">
                          <span className="block truncate font-medium">{p.nom}{p.moderateur ? " · co-organisateur" : ""}</span>
                          <span className={cn("text-xs", p.exclu ? "text-danger" : "text-subtle")}>{STATUTS[p.statut] ?? p.statut}{p.exclu ? " · exclu" : ""}</span>
                        </span>
                        {p.connecte && <span className="flex items-center gap-1 text-xs text-success"><span className="size-1.5 rounded-full bg-success" />en salle</span>}
                      </li>
                    ))}
                  </ul>
                  {s.video && <p className="flex items-center gap-1.5 text-xs text-subtle"><Video className="size-3.5" aria-hidden /> Vidéo autorisée pour ce salon.</p>}
                </section>
              )}
            </div>
          </Card>
        )}
      </Etat>
    </div>
  );
}

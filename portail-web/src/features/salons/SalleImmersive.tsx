import type { Participant, Track } from "livekit-client";
import {
  BookOpen, ChevronDown, Hand, LayoutGrid, Loader2, MessageCircle, Mic, MicOff, Monitor, MoreHorizontal, MoreVertical, PhoneOff,
  Presentation, Projector, Send, ShieldOff, Signal, SignalLow, SignalMedium, SignalZero, Smile, Users, Video, VideoOff, WifiOff, X,
} from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "react-router";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { cn, initiales } from "@/lib/utils";
import { LiveBiblePanel } from "./LiveBiblePanel";
import { CarteContenuPartage } from "@/features/partage/CarteContenu";
import { chrono, photoDe, roleDe, uid, useSalle, type ModeAffichage } from "./salle";

export const REACTIONS = ["🙏", "🙌", "❤️", "🔥", "Amen"];
const GAP = 12;

function useTaille<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [taille, setTaille] = useState({ l: 0, h: 0 });
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const maj = () => setTaille({ l: el.clientWidth, h: el.clientHeight });
    maj();
    if (typeof ResizeObserver === "undefined") return;
    const o = new ResizeObserver(maj);
    o.observe(el);
    return () => o.disconnect();
  }, []);
  return [ref, taille] as const;
}

/** Nombre de colonnes qui donne les plus grandes cartes (format 16/10) dans l'espace disponible */
function colonnes(n: number, l: number, h: number) {
  if (!l || !h) return Math.min(n, 2) || 1;
  let meilleur = 1, aire = 0;
  for (let c = 1; c <= Math.min(n, 6); c++) {
    const r = Math.ceil(n / c);
    const tl = (l - (c - 1) * GAP) / c, th = (h - (r - 1) * GAP) / r;
    const a = Math.min(tl, (th * 16) / 10) * Math.min(th, (tl * 10) / 16);
    if (a > aire) { aire = a; meilleur = c; }
  }
  return meilleur;
}

export function AvatarSalle({ nom, photo, taille, parle = false, niveau = 0 }: { nom: string; photo?: string; taille: number; parle?: boolean; niveau?: number }) {
  return (
    <span className="relative inline-grid shrink-0 place-items-center" style={{ width: taille, height: taille }}>
      {parle && <span aria-hidden className="absolute inset-0 rounded-full bg-emerald-400/60 animate-[salle-halo_1.3s_ease-out_infinite]" style={{ animationDuration: `${1.5 - Math.min(niveau, 1) * 0.6}s` }} />}
      {photo ? (
        <img src={photo} alt="" className="relative size-full rounded-full object-cover shadow-lg ring-2 ring-white/10" />
      ) : (
        <span aria-hidden className="relative grid size-full place-items-center rounded-full bg-gradient-to-br from-indigo-500 via-violet-500 to-fuchsia-500 font-semibold text-white shadow-lg" style={{ fontSize: Math.max(12, taille * 0.36) }}>
          {initiales(nom) || "?"}
        </span>
      )}
    </span>
  );
}

/** Barres animées tant que le serveur LiveKit signale la parole ; amplitude selon le niveau audio réel. */
export function IndicateurVocal({ p }: { p: Participant }) {
  if (!p.isMicrophoneEnabled) return <MicOff aria-label="Micro coupé" className="size-3.5 shrink-0 text-red-500 dark:text-red-400" />;
  if (!p.isSpeaking) return <Mic aria-label="Micro ouvert" className="size-3.5 shrink-0 text-emerald-600 dark:text-emerald-400" />;
  const amp = 0.45 + Math.min(p.audioLevel ?? 0, 1) * 0.55;
  return (
    <span aria-label="Parle" className="flex h-3.5 shrink-0 items-end gap-[2px]">
      {[0, 0.18, 0.36].map((d) => (
        <span key={d} className="w-[3px] origin-bottom rounded-full bg-emerald-500 dark:bg-emerald-400 animate-[salle-vocal_0.8s_ease-in-out_infinite]" style={{ height: `${amp * 100}%`, animationDelay: `${d}s` }} />
      ))}
    </span>
  );
}

function VideoPiste({ piste, miroir, contenir }: { piste: Track; miroir?: boolean; contenir?: boolean }) {
  const ref = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    piste.attach(el);
    return () => { piste.detach(el); };
  }, [piste]);
  return <video ref={ref} autoPlay playsInline muted className={cn("absolute inset-0 size-full bg-black", contenir ? "object-contain" : "object-cover", miroir && "-scale-x-100")} />;
}

const ROLES: Record<string, { libelle: string; classe: string }> = {
  organisateur: { libelle: "Organisateur", classe: "bg-amber-400 text-black" },
  moderateur: { libelle: "Co-organisateur", classe: "bg-indigo-500 text-white" },
};

export function CarteParticipant({ p, local, hauteur, compact = false, lecteur = false, onClick }: {
  p: Participant; local: boolean; hauteur: number; compact?: boolean; lecteur?: boolean; onClick?: () => void;
}) {
  const { economie } = useSalle();
  const nom = local ? "Vous" : p.name || "Participant";
  const niveau = Math.min(p.audioLevel ?? 0, 1);
  const parle = p.isSpeaking && p.isMicrophoneEnabled;
  const cam = [...p.videoTrackPublications.values()].find((t) => t.source === "camera" && t.track && !t.isMuted);
  const ecran = [...p.videoTrackPublications.values()].find((t) => t.source === "screen_share" && t.track && !t.isMuted);
  // écran partagé prioritaire et toujours reçu ; caméra masquée en économie de données (sauf la sienne)
  const piste = ecran?.track ?? (cam && (local || !economie) ? cam.track : undefined);
  const video = !!piste;
  const role = ROLES[roleDe(p)];
  const main = p.attributes?.main === "1";
  const faible = p.connectionQuality === "poor" || p.connectionQuality === "lost";
  const avatar = Math.round(Math.max(28, Math.min(hauteur * (compact ? 0.42 : 0.4), 132)));
  return (
    <div
      role="group" aria-label={`${nom}${parle ? ", parle" : ""}${main ? ", main levée" : ""}`}
      onClick={onClick}
      className={cn(
        "relative isolate size-full overflow-hidden rounded-2xl border border-foreground/10 bg-gradient-to-br from-surface-muted to-surface transition-[box-shadow,transform] duration-200",
        onClick && "cursor-pointer hover:border-foreground/25",
      )}
      style={{ boxShadow: parle ? `0 0 0 ${2 + niveau * 3}px rgb(52 211 153 / .95), 0 0 ${14 + niveau * 32}px rgb(52 211 153 / .35)` : undefined }}
    >
      {video && piste ? <VideoPiste piste={piste} miroir={local && !ecran} contenir={!!ecran} /> : (
        <div className="absolute inset-0 grid place-items-center">
          <AvatarSalle nom={p.name || "?"} photo={photoDe(p)} taille={avatar} parle={parle} niveau={niveau} />
        </div>
      )}
      <div className={cn("absolute inset-x-0 bottom-0 flex items-center gap-1.5 bg-gradient-to-t to-transparent",
        video ? "from-black/75 text-white" : "from-surface via-surface/70 text-foreground", compact ? "px-2 pb-1.5 pt-4 text-[11px]" : "px-3 pb-2 pt-6 text-sm")}>
        <IndicateurVocal p={p} />
        <span className="min-w-0 truncate font-medium">{compact ? nom.split(" ")[0] : nom}</span>
        {role && !compact && <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold", role.classe)}>{role.libelle}</span>}
        {lecteur && <span className="shrink-0 rounded-full bg-amber-400/90 px-1.5 py-0.5 text-[10px] font-bold text-black">Lecteur</span>}
        {!video && cam === undefined && !compact && p.videoTrackPublications.size > 0 && <VideoOff className="size-3.5 shrink-0 opacity-70" aria-hidden />}
      </div>
      <div className="absolute right-2 top-2 flex gap-1">
        {main && <span aria-hidden className="rounded-full bg-amber-400 px-1.5 py-0.5 text-sm shadow">✋</span>}
        {faible && <span title="Connexion faible" className="rounded-full bg-black/50 p-1"><SignalLow className="size-3.5 text-amber-300" aria-label="Connexion faible" /></span>}
        {role && compact && <span className={cn("size-2.5 rounded-full", roleDe(p) === "organisateur" ? "bg-amber-400" : "bg-indigo-400")} aria-label={role.libelle} />}
      </div>
    </div>
  );
}

function Galerie({ liste, onClic }: { liste: Participant[]; onClic: (p: Participant) => void }) {
  const { room } = useSalle();
  const [ref, taille] = useTaille<HTMLDivElement>();
  // marge intérieure : le halo de l'intervenant n'est jamais rogné par le défilement
  const l = Math.max(0, taille.l - 12), h = Math.max(0, taille.h - 12);
  const n = liste.length;
  const c = colonnes(n, l, h);
  const r = Math.ceil(n / c);
  const th = Math.max(110, h ? (h - (r - 1) * GAP) / r : 180);
  return (
    <div ref={ref} className="flex size-full flex-wrap content-center justify-center overflow-y-auto p-1.5" style={{ gap: GAP }}>
      {liste.map((p) => (
        <div key={p.identity} style={{ width: `calc((100% - ${(c - 1) * GAP}px) / ${c})`, height: th }}>
          <CarteParticipant p={p} local={p === room?.localParticipant} hauteur={th} onClick={() => onClic(p)} />
        </div>
      ))}
    </div>
  );
}

function Bande({ liste, lecteur, vertical = false }: { liste: Participant[]; lecteur?: number | null; vertical?: boolean }) {
  const { room } = useSalle();
  if (!liste.length) return null;
  return (
    <ul aria-label="Participants en miniature" className={cn("flex shrink-0 gap-2 overflow-auto p-1", vertical ? "flex-col" : "mx-auto h-[76px] w-max max-w-full sm:h-[92px]")}>
      {liste.map((p) => (
        <li key={p.identity} className={cn("shrink-0", vertical ? "h-24 w-full" : "h-full w-28 sm:w-36")}>
          <CarteParticipant p={p} local={p === room?.localParticipant} hauteur={88} compact lecteur={lecteur != null && uid(p.identity) === lecteur} />
        </li>
      ))}
    </ul>
  );
}

function Intervenant({ liste, epingle, onClic }: { liste: Participant[]; epingle: string | null; onClic: (p: Participant) => void }) {
  const { room, intervenant } = useSalle();
  const [ref, { h }] = useTaille<HTMLDivElement>();
  const principal = liste.find((p) => p.identity === epingle) ?? intervenant ?? liste[0];
  return (
    <div className="flex size-full flex-col gap-3">
      <div ref={ref} className="min-h-0 flex-1">
        {principal && <CarteParticipant p={principal} local={principal === room?.localParticipant} hauteur={h || 300} />}
      </div>
      <ul aria-label="Autres participants" className="mx-auto flex h-[92px] w-max max-w-full shrink-0 gap-2 overflow-x-auto p-1">
        {liste.filter((p) => p !== principal).map((p) => (
          <li key={p.identity} className="h-full w-36 shrink-0"><CarteParticipant p={p} local={p === room?.localParticipant} hauteur={88} compact onClick={() => onClic(p)} /></li>
        ))}
      </ul>
    </div>
  );
}

function Conference({ liste, onClic }: { liste: Participant[]; onClic: (p: Participant) => void }) {
  const scene = liste.filter((p) => roleDe(p) !== "participant" || p.isMicrophoneEnabled || p.isSpeaking);
  const auditoire = liste.filter((p) => !scene.includes(p));
  return (
    <div className="flex size-full flex-col gap-3">
      <div className="min-h-0 flex-1"><Galerie liste={scene.length ? scene : liste.slice(0, 1)} onClic={onClic} /></div>
      {auditoire.length > 0 && (
        <section aria-label="Auditoire" className="shrink-0 rounded-2xl border border-foreground/10 bg-surface/60 px-3 py-2">
          <p className="mb-1.5 text-xs font-medium text-muted">Auditoire · {auditoire.length}</p>
          <ul className="flex gap-3 overflow-x-auto pb-1">
            {auditoire.map((p) => (
              <li key={p.identity} className="flex w-14 shrink-0 flex-col items-center gap-1 text-center">
                <AvatarSalle nom={p.name || "?"} photo={photoDe(p)} taille={40} />
                <span className="w-full truncate text-[11px] text-muted">{p.name}{p.attributes?.main === "1" ? " ✋" : ""}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function Reactions() {
  const { reactions } = useSalle();
  return (
    <div aria-live="polite" className="pointer-events-none absolute bottom-4 right-6 z-10 h-64 w-40">
      {reactions.map((r) => (
        <span key={r.id} className="absolute bottom-0 flex flex-col items-center animate-[salle-monter_3.5s_ease-out_forwards]" style={{ left: `${(r.id * 37) % 70}%` }}>
          <span className={cn("drop-shadow-lg", r.texte.length > 2 ? "rounded-full bg-amber-400 px-3 py-1 text-sm font-bold text-black" : "text-4xl")}>{r.texte}</span>
          <span className="mt-0.5 rounded-full bg-black/60 px-2 text-[10px] text-white">{r.auteur}</span>
        </span>
      ))}
    </div>
  );
}

/** Menu flottant léger (Échap ou clic extérieur pour fermer) */
function Flottant({ ouvert, onFermer, children, className, label }: { ouvert: boolean; onFermer: () => void; children: ReactNode; className?: string; label: string }) {
  useEffect(() => {
    if (!ouvert) return;
    const f = (e: KeyboardEvent) => e.key === "Escape" && onFermer();
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [ouvert, onFermer]);
  if (!ouvert) return null;
  return (
    <>
      <div className="fixed inset-0 z-30" onClick={onFermer} aria-hidden />
      <div role="menu" aria-label={label} className={cn("absolute z-40 rounded-2xl border border-foreground/10 bg-surface p-2 text-foreground shadow-2xl", className)}>{children}</div>
    </>
  );
}

export function BoutonSalle({ icone, libelle, label, onClick, variante = "neutre", actif, disabled, badge, ...rest }: {
  icone: ReactNode; libelle: string; label?: string; onClick?: () => void; variante?: "neutre" | "allume" | "coupe" | "danger" | "bible";
  actif?: boolean; disabled?: boolean; badge?: number | string; "aria-haspopup"?: "menu"; "aria-expanded"?: boolean;
}) {
  const styles = {
    neutre: "bg-foreground/10 text-foreground group-hover:bg-foreground/15",
    allume: "bg-primary text-primary-fg group-hover:opacity-90",
    coupe: "bg-foreground/10 text-red-500 dark:text-red-400 group-hover:bg-foreground/15",
    danger: "bg-red-600 text-white group-hover:bg-red-500",
    bible: actif ? "bg-violet-500 text-white ring-2 ring-violet-300/60" : "bg-violet-600/90 text-white group-hover:bg-violet-500",
  }[variante];
  return (
    <button type="button" aria-label={label ?? libelle} aria-pressed={actif} disabled={disabled} onClick={onClick} title={label ?? libelle} {...rest}
      className="group relative flex min-w-0 max-w-[78px] flex-1 flex-col items-center gap-1 rounded-xl px-0.5 py-1 text-[11px] font-medium text-muted outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-40">
      <span className={cn("grid size-11 place-items-center rounded-full transition [&_svg]:size-5 sm:size-12", styles)}>{icone}</span>
      <span className="max-w-full truncate">{libelle}</span>
      {badge ? <span className="absolute right-1/2 top-0 translate-x-6 rounded-full bg-red-500 px-1.5 text-[10px] font-bold leading-4 text-white">{badge}</span> : null}
    </button>
  );
}

function IconeQualite({ q }: { q: string }) {
  const [Icone, couleur, texte]: [typeof Signal, string, string] = ({
    excellent: [Signal, "text-emerald-400", "Réseau excellent"],
    good: [SignalMedium, "text-emerald-400", "Réseau correct"],
    poor: [SignalLow, "text-amber-400", "Réseau faible"],
    lost: [SignalZero, "text-red-400", "Réseau perdu"],
  } as Record<string, [typeof Signal, string, string]>)[q] ?? [Signal, "text-subtle", "Qualité réseau inconnue"];
  return <span title={texte} className="flex items-center"><Icone className={cn("size-4", couleur)} aria-label={texte} /></span>;
}

/** Salle immersive : plein écran, sombre par défaut (thème clair au choix), aucune fonction décorative. */
export function SalleImmersive() {
  const s = useSalle();
  const notifier = useToast();
  const naviguer = useNavigate();
  const [panneau, setPanneau] = useState<null | "participants" | "discussion">(null);
  const [menu, setMenu] = useState<null | "reactions" | "plus">(null);
  const [epingle, setEpingle] = useState<string | null>(null);
  const salon = s.salon!;
  const acces = s.acces!;
  const lp = s.room?.localParticipant;
  // rôle LiveKit en direct (une promotion en co-organisateur prend effet sans rejoindre)
  const animateur = (lp ? roleDe(lp) : acces.role) !== "participant" || acces.role !== "participant";
  const e = s.lb.etat;
  const mains = s.participants.filter((p) => p.attributes?.main === "1");
  const cle = e?.position ? `${e.position.livre}-${e.position.chapitre}` : null;
  const derniere = useRef<string | null>(null);
  const { basculerBible, lireMessages } = s;

  // Affichage automatique : la Bible s'ouvre quand le lecteur ouvre un passage ou vous confie la lecture
  useEffect(() => {
    if (cle && cle !== derniere.current) { derniere.current = cle; basculerBible(true); }
  }, [cle, basculerBible]);
  useEffect(() => { if (s.lb.demandePar) basculerBible(true); }, [s.lb.demandePar, basculerBible]);
  useEffect(() => { if (panneau === "discussion") lireMessages(); }, [panneau, s.messages.length, lireMessages]);

  const erreur = (m: string | null) => m && notifier(m);
  const moderer = async (action: string, cible?: number) => {
    try { await s.moderer(action, cible); notifier("Action effectuée."); } catch (x) { notifier((x as Error).message); }
  };
  const clicCarte = (p: Participant) => { if (s.mode === "intervenant") setEpingle(p.identity); else setPanneau("participants"); };
  const micro = !!lp?.isMicrophoneEnabled;
  const camera = !!lp?.isCameraEnabled;
  const debut = s.debut ? Date.now() - s.debut : 0;
  const direct = salon.statut === "en_direct" || salon.en_cours;

  return (
    <div className={s.sombre ? "dark" : "clair"}>
      <div role="region" aria-label={`Salle : ${salon.titre}`} className="salle-fond fixed inset-0 z-40 flex flex-col text-foreground">
        <header className="flex h-16 shrink-0 items-center gap-2 border-b border-foreground/10 px-2 sm:gap-3 sm:px-5">
          <button type="button" onClick={() => naviguer("/espace/salons")} aria-label="Réduire (la séance continue)" title="Réduire (la séance continue)"
            className="grid size-10 shrink-0 place-items-center rounded-full hover:bg-foreground/10"><ChevronDown className="size-5" /></button>
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <h1 className="truncate text-sm font-semibold sm:text-base">{salon.titre}</h1>
              {direct && <span className="flex shrink-0 items-center gap-1 rounded-full bg-red-600 px-2 py-0.5 text-[10px] font-bold tracking-wide text-white"><span className="size-1.5 rounded-full bg-white animate-[salle-direct_1.6s_ease-in-out_infinite]" />EN DIRECT</span>}
            </div>
            <p className="truncate text-xs text-muted">
              <span className="font-mono tabular-nums" aria-label="Durée de la séance">{chrono(debut)}</span>
              {salon.eglise ? ` · ${salon.eglise}` : salon.organisateur ? ` · ${salon.organisateur}` : ""} · aucun enregistrement
            </p>
          </div>
          <IconeQualite q={s.qualite} />
          <button type="button" onClick={() => setPanneau(panneau === "participants" ? null : "participants")} aria-label={`Participants (${s.participants.length})`}
            className="flex h-9 shrink-0 items-center gap-1.5 rounded-full bg-foreground/10 px-3 text-sm font-medium hover:bg-foreground/15">
            <Users className="size-4" aria-hidden />{s.participants.length}
            {mains.length > 0 && <span className="rounded-full bg-amber-400 px-1.5 text-xs text-black">✋ {mains.length}</span>}
          </button>
        </header>
        {s.etat !== "connecte" && (
          <p role="status" className={cn("flex items-center justify-center gap-2 px-3 py-1.5 text-center text-xs font-medium",
            s.etat === "deconnecte" ? "bg-red-600 text-white" : "bg-amber-400 text-black")}>
            {s.etat === "deconnecte" ? <WifiOff className="size-3.5" /> : <Loader2 className="size-3.5 animate-spin" />}
            {s.etat === "connexion" ? "Connexion à la salle…" : s.etat === "reconnexion" ? "Connexion instable — reconnexion en cours, votre place est gardée…" : s.erreur ?? "Déconnecté de la salle."}
          </p>
        )}
        {s.economie && <p className="bg-sky-500/15 px-3 py-1 text-center text-[11px] text-sky-700 dark:text-sky-300">Économie de données : vidéos des autres participants en pause, audio conservé.</p>}

        <div className="relative flex min-h-0 flex-1">
          <div className="relative flex min-w-0 flex-1 flex-col p-2 sm:p-4">
            {s.bibleOuverte ? (
              <div className="flex min-h-0 flex-1 flex-col gap-3 xl:flex-row-reverse">
                <div className="xl:hidden"><Bande liste={s.participants} lecteur={e?.lecteur} /></div>
                <div className="hidden w-48 shrink-0 xl:block"><Bande liste={s.participants} lecteur={e?.lecteur} vertical /></div>
                <section className="min-h-0 flex-1 overflow-hidden rounded-2xl border border-foreground/10 bg-surface/90 p-3 shadow-xl sm:p-4">
                  <LiveBiblePanel lb={s.lb} onPartager={(t) => s.envoyer(t, true)}
                    participants={s.participants.filter((p) => p !== lp).map((p) => ({ uid: uid(p.identity) ?? 0, nom: p.name || "Participant", photo: photoDe(p) })).filter((p) => p.uid)} />
                </section>
              </div>
            ) : s.mode === "intervenant" ? <Intervenant liste={s.participants} epingle={epingle} onClic={clicCarte} />
              : s.mode === "conference" ? <Conference liste={s.participants} onClic={clicCarte} />
              : <Galerie liste={s.participants} onClic={clicCarte} />}
            <Reactions />
          </div>
          {panneau && (
            <aside aria-label={panneau === "participants" ? "Panneau des participants" : "Panneau de discussion"}
              className="absolute inset-0 z-20 flex flex-col border-foreground/10 bg-surface lg:static lg:w-[360px] lg:border-l">
              <div className="flex shrink-0 items-center gap-1 border-b border-foreground/10 p-2">
                {(["participants", "discussion"] as const).map((x) => (
                  <button key={x} type="button" onClick={() => setPanneau(x)} aria-pressed={panneau === x}
                    className={cn("rounded-full px-3 py-1.5 text-sm font-medium", panneau === x ? "bg-primary text-primary-fg" : "text-muted hover:bg-foreground/10")}>
                    {x === "participants" ? `Participants (${s.participants.length})` : "Discussion"}
                  </button>
                ))}
                <button type="button" aria-label="Fermer le panneau" onClick={() => setPanneau(null)} className="ml-auto grid size-9 place-items-center rounded-full hover:bg-foreground/10"><X className="size-4" /></button>
              </div>
              {panneau === "participants" ? <PanneauParticipants animateur={animateur} mains={mains} moderer={moderer} /> : <PanneauDiscussion />}
            </aside>
          )}
        </div>

        <footer className="relative shrink-0 border-t border-foreground/10 bg-surface/70 px-1 pb-[max(env(safe-area-inset-bottom),6px)] pt-1.5 backdrop-blur sm:px-4">
          <div className="mx-auto flex max-w-3xl items-start justify-center gap-0.5 sm:gap-2">
            <BoutonSalle icone={micro ? <Mic /> : <MicOff />} libelle="Micro" label={micro ? "Couper mon micro" : "Activer mon micro"} actif={micro}
              variante={micro ? "allume" : "coupe"} disabled={!s.peut("microphone")} onClick={async () => erreur(await s.basculerMicro())} />
            {salon.video && <BoutonSalle icone={camera ? <Video /> : <VideoOff />} libelle="Caméra" label={camera ? "Couper ma caméra" : "Activer ma caméra"} actif={camera}
              variante={camera ? "allume" : "neutre"} disabled={!s.peut("camera")} onClick={async () => erreur(await s.basculerCamera())} />}
            <BoutonSalle icone={<Hand />} libelle="Parole" label={s.mainLevee ? "Baisser la main" : "Lever la main"} actif={s.mainLevee}
              variante={s.mainLevee ? "allume" : "neutre"} onClick={s.leverMain} />
            <div className="relative flex min-w-0 max-w-[78px] flex-1 justify-center">
              <BoutonSalle icone={<Smile />} libelle="Réagir" aria-haspopup="menu" aria-expanded={menu === "reactions"} onClick={() => setMenu(menu === "reactions" ? null : "reactions")} />
              <Flottant label="Réactions" ouvert={menu === "reactions"} onFermer={() => setMenu(null)} className="bottom-full mb-2 flex gap-1">
                {REACTIONS.map((r) => (
                  <button key={r} type="button" role="menuitem" aria-label={`Réagir ${r}`} onClick={() => { s.reagir(r); setMenu(null); }}
                    className={cn("grid h-11 min-w-11 place-items-center rounded-xl px-2 hover:bg-foreground/10", r.length > 2 ? "text-sm font-bold" : "text-2xl")}>{r}</button>
                ))}
              </Flottant>
            </div>
            <BoutonSalle icone={<MessageCircle />} libelle="Chat" label="Discussion" actif={panneau === "discussion"} badge={panneau === "discussion" ? 0 : s.nonLus}
              onClick={() => setPanneau(panneau === "discussion" ? null : "discussion")} />
            <BoutonSalle icone={<BookOpen />} libelle="Bible" label={s.bibleOuverte ? "Fermer la Bible collaborative" : "Ouvrir la Bible collaborative"} variante="bible"
              actif={s.bibleOuverte} badge={s.lb.demandePar ? "!" : undefined} onClick={() => s.basculerBible()} />
            <div className="relative flex min-w-0 max-w-[78px] flex-1 justify-center">
              <BoutonSalle icone={<MoreHorizontal />} libelle="Plus" label="Plus d'options" aria-haspopup="menu" aria-expanded={menu === "plus"} onClick={() => setMenu(menu === "plus" ? null : "plus")} />
              <Flottant label="Plus d'options" ouvert={menu === "plus"} onFermer={() => setMenu(null)} className="bottom-full right-0 mb-2 w-72 sm:left-1/2 sm:right-auto sm:-translate-x-1/2">
                <p className="px-2 pb-1 pt-1 text-xs font-medium text-muted">Affichage</p>
                <div className="grid grid-cols-3 gap-1 px-1 pb-2">
                  {([["galerie", "Galerie", LayoutGrid], ["intervenant", "Intervenant", Presentation], ["conference", "Conférence", Users]] as [ModeAffichage, string, typeof Users][]).map(([m, t, I]) => (
                    <button key={m} type="button" role="menuitemradio" aria-checked={s.mode === m} onClick={() => { s.changerMode(m); s.basculerBible(false); setMenu(null); }}
                      className={cn("flex flex-col items-center gap-1 rounded-xl px-1 py-2 text-xs", s.mode === m ? "bg-primary text-primary-fg" : "hover:bg-foreground/10")}><I className="size-4" />{t}</button>
                  ))}
                </div>
                <Ligne label="Participants" icone={<Users />} onClick={() => { setPanneau("participants"); setMenu(null); }} />
                <Bascule label="Salle sombre immersive" actif={s.sombre} onClick={s.basculerAmbiance} />
                <Bascule label="Économie de données" actif={s.economie} onClick={s.basculerEconomie} />
                {salon.partage_ecran && animateur && s.peut("screen_share") && <Ligne label={lp?.isScreenShareEnabled ? "Arrêter le partage d'écran" : "Partager mon écran"} icone={<Monitor />}
                  onClick={async () => { setMenu(null); erreur(await s.basculerEcran()); }} />}
                {animateur && <Ligne label="Lien de projection" icone={<Projector />} onClick={async () => {
                  setMenu(null);
                  try {
                    await ensureCsrf();
                    const { url } = await api<{ url: string }>(`/portail/salons-priere/${salon.id}/projection/`, { method: "POST" });
                    await navigator.clipboard?.writeText(url);
                    notifier("Lien de projection copié (valable 6 h).");
                  } catch (x) { notifier((x as Error).message); }
                }} />}
                {animateur && <Ligne label="Terminer la séance pour tous" icone={<ShieldOff />} danger onClick={async () => {
                  setMenu(null);
                  if (window.confirm("Terminer la séance pour tous les participants ?")) await s.quitter(true);
                }} />}
                <p className="px-2 pt-2 text-[11px] text-subtle">Aucun enregistrement. Personne ne peut activer votre micro ou votre caméra à votre place.</p>
              </Flottant>
            </div>
            <BoutonSalle icone={<PhoneOff />} libelle="Quitter" label="Quitter la salle" variante="danger" onClick={() => s.quitter()} />
          </div>
        </footer>
      </div>
    </div>
  );
}

function Ligne({ label, icone, onClick, danger }: { label: string; icone: ReactNode; onClick: () => void; danger?: boolean }) {
  return (
    <button type="button" role="menuitem" onClick={onClick}
      className={cn("flex w-full items-center gap-3 rounded-xl px-2 py-2 text-left text-sm hover:bg-foreground/10 [&_svg]:size-4", danger && "text-red-500 dark:text-red-400")}>
      {icone}{label}
    </button>
  );
}

function Bascule({ label, actif, onClick }: { label: string; actif: boolean; onClick: () => void }) {
  return (
    <button type="button" role="menuitemcheckbox" aria-checked={actif} onClick={onClick} className="flex w-full items-center gap-3 rounded-xl px-2 py-2 text-left text-sm hover:bg-foreground/10">
      <span className="flex-1">{label}</span>
      <span className={cn("relative h-5 w-9 rounded-full transition", actif ? "bg-primary" : "bg-foreground/20")}>
        <span className={cn("absolute top-0.5 size-4 rounded-full bg-white shadow transition-all", actif ? "left-[18px]" : "left-0.5")} />
      </span>
    </button>
  );
}

function PanneauParticipants({ animateur, mains, moderer }: { animateur: boolean; mains: Participant[]; moderer: (a: string, c?: number) => void }) {
  const s = useSalle();
  const organisation = s.participants.filter((p) => roleDe(p) !== "participant");
  const autres = s.participants.filter((p) => roleDe(p) === "participant");
  return (
    <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-3">
      {mains.length > 0 && (
        <section className="rounded-xl border border-amber-400/40 bg-amber-400/10 p-2">
          <h2 className="px-1 pb-1 text-xs font-semibold text-amber-700 dark:text-amber-300">Mains levées · {mains.length}</h2>
          {mains.map((p) => (
            <div key={p.identity} className="flex items-center gap-2 px-1 py-1 text-sm">
              <AvatarSalle nom={p.name || "?"} photo={photoDe(p)} taille={28} />
              <span className="flex-1 truncate">{p.name}</span>
              {animateur && uid(p.identity) && <button type="button" className="rounded-full bg-primary px-3 py-1 text-xs font-medium text-primary-fg" onClick={() => moderer("donner_parole", uid(p.identity)!)}>Donner la parole</button>}
            </div>
          ))}
        </section>
      )}
      {[["Organisation", organisation], ["Participants", autres]].map(([titre, liste]) => (liste as Participant[]).length > 0 && (
        <section key={titre as string}>
          <h2 className="px-1 pb-1 text-xs font-semibold uppercase tracking-wide text-subtle">{titre as string} · {(liste as Participant[]).length}</h2>
          <ul className="space-y-0.5">{(liste as Participant[]).map((p) => <LigneParticipant key={p.identity} p={p} animateur={animateur} moderer={moderer} />)}</ul>
        </section>
      ))}
    </div>
  );
}

function LigneParticipant({ p, animateur, moderer }: { p: Participant; animateur: boolean; moderer: (a: string, c?: number) => void }) {
  const s = useSalle();
  const [ouvert, setOuvert] = useState(false);
  const local = p === s.room?.localParticipant;
  const id = uid(p.identity);
  const role = ROLES[roleDe(p)];
  const actions: [string, string][] = [
    ["donner_parole", "Donner la parole"], ["retirer_parole", "Retirer la parole"], ["couper_micro", "Couper le micro"],
    ...(s.salon?.video ? [["couper_camera", "Couper la caméra"] as [string, string]] : []),
    ["confier", "Confier la lecture de la Bible"],
    ...(s.acces?.role === "organisateur" && roleDe(p) === "participant" ? [["promouvoir", "Nommer co-organisateur"] as [string, string]] : []),
    ["retirer", "Retirer du salon"], ["exclure", "Exclure définitivement"],
  ];
  return (
    <li className="relative flex items-center gap-2.5 rounded-xl px-1.5 py-1.5 hover:bg-foreground/5">
      <AvatarSalle nom={p.name || "?"} photo={photoDe(p)} taille={36} parle={p.isSpeaking && p.isMicrophoneEnabled} niveau={p.audioLevel} />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium">{p.name || "Participant"}{local ? " (vous)" : ""}</span>
        {role && <span className="text-[11px] text-subtle">{role.libelle}</span>}
      </span>
      {p.attributes?.main === "1" && <span aria-label="main levée">✋</span>}
      <IndicateurVocal p={p} />
      {animateur && !local && id && (
        <>
          <button type="button" aria-label={`Modérer ${p.name}`} aria-haspopup="menu" aria-expanded={ouvert} onClick={() => setOuvert(!ouvert)}
            className="grid size-8 place-items-center rounded-full hover:bg-foreground/10"><MoreVertical className="size-4" /></button>
          <Flottant label={`Modérer ${p.name}`} ouvert={ouvert} onFermer={() => setOuvert(false)} className="right-0 top-full mt-1 w-64">
            {actions.map(([a, t]) => (
              <Ligne key={a} label={t} icone={null} danger={a === "exclure" || a === "retirer"} onClick={() => {
                setOuvert(false);
                if (a === "confier") { s.lb.confier(id); s.basculerBible(true); return; }
                if (a === "exclure" && !window.confirm(`Exclure ${p.name} de ce salon ?`)) return;
                moderer(a, id);
              }} />
            ))}
          </Flottant>
        </>
      )}
    </li>
  );
}

function PanneauDiscussion() {
  const s = useSalle();
  const [saisie, setSaisie] = useState("");
  const fin = useRef<HTMLLIElement>(null);
  useEffect(() => { fin.current?.scrollIntoView?.({ block: "end" }); }, [s.messages.length]);
  if (!s.acces?.discussion) return <p className="p-4 text-sm text-muted">La discussion écrite est désactivée pour ce salon.</p>;
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <ul aria-label="Discussion" className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3">
        {!s.messages.length && <li className="py-8 text-center text-sm text-muted">Aucun message. La discussion n'est pas conservée après la séance.</li>}
        {s.messages.map((m, i) => (
          <li key={i} className={cn("flex items-end gap-2", m.moi && "flex-row-reverse")}>
            {!m.moi && <AvatarSalle nom={m.auteur} photo={m.photo} taille={26} />}
            <div className={cn("max-w-[80%] rounded-2xl px-3 py-2 text-sm",
              m.verset ? "border border-amber-400/40 bg-amber-400/10 font-serif italic" : m.moi ? "rounded-br-sm bg-primary text-primary-fg" : "rounded-bl-sm bg-foreground/10")}>
              {!m.moi && <p className="text-[11px] font-semibold not-italic opacity-80">{m.auteur}</p>}
              {m.verset && <BookOpen className="mr-1 inline size-3.5 text-amber-500" aria-hidden />}{m.carte?.type === "verset" ? null : m.texte}
              {m.carte && <div className="mt-1 min-w-60 not-italic"><CarteContenuPartage carte={m.carte} commentaire={m.carte.type === "verset" ? m.texte : undefined} /></div>}
            </div>
          </li>
        ))}
        <li ref={fin} aria-hidden />
      </ul>
      <form className="flex gap-2 border-t border-foreground/10 p-2" onSubmit={(x) => { x.preventDefault(); if (saisie.trim()) { s.envoyer(saisie.trim()); setSaisie(""); } }}>
        <input aria-label="Message" maxLength={500} value={saisie} onChange={(x) => setSaisie(x.target.value)} placeholder="Écrire un message…"
          className="h-10 min-w-0 flex-1 rounded-full border border-foreground/15 bg-background px-4 text-sm outline-none focus:border-primary" />
        <button type="submit" aria-label="Envoyer" className="grid size-10 place-items-center rounded-full bg-primary text-primary-fg disabled:opacity-40" disabled={!saisie.trim()}><Send className="size-4" /></button>
      </form>
    </div>
  );
}

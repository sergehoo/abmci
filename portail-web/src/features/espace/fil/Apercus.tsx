// Contenu multimédia d'une publication (portail) : texte avec liens cliquables et « Lire la suite », aperçus
// (YouTube lu sur place via youtube-nocookie, Shorts, TikTok/Facebook/Instagram cliquables, Open Graph, vidéo, audio,
// image, PDF), galerie avec visionneuse, pièces jointes. Une seule lecture à la fois, pause hors écran, lecture
// automatique muette au choix de l'utilisateur.
import { ExternalLink, FileText, Link2, Play, Smartphone, X } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { domaine, dureeLisible, extraireUrls, segmenterTexte, tailleLisible, typeLien, youtube } from "@/lib/liens";
import type { LienApercu, MediaPublication, Publication } from "@/lib/types";
import { cn } from "@/lib/utils";

// ------------------------------------------------------------------------------------------------ lecture
type Lecteur = { pause: () => void };
let actif: Lecteur | null = null;
/** Une seule lecture : démarrer un lecteur met les autres en pause */
export function activer(l: Lecteur) {
  if (actif && actif !== l) actif.pause();
  actif = l;
}
export function liberer(l: Lecteur) {
  if (actif === l) actif = null;
}

const CLE_AUTO = "fil_autoplay";
export const autoplayActif = () => {
  try {
    return localStorage.getItem(CLE_AUTO) === "1";
  } catch {
    return false;
  }
};
export const definirAutoplay = (v: boolean) => {
  try {
    localStorage.setItem(CLE_AUTO, v ? "1" : "0");
  } catch {
    /* navigation privée : réglage non mémorisé */
  }
};

/** Part visible d'un élément (IntersectionObserver) */
function useVisibilite<T extends Element>(rappel: (fraction: number) => void) {
  const ref = useRef<T>(null);
  const r = useRef(rappel);
  r.current = rappel;
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const o = new IntersectionObserver(([e]) => r.current(e.intersectionRatio), { threshold: [0, 0.35, 0.8, 1] });
    o.observe(el);
    return () => o.disconnect();
  }, []);
  return ref;
}

// ------------------------------------------------------------------------------------------------ texte
export function TexteLie({ texte, limite = 280, courts = new Set<string>() }: { texte: string; limite?: number; courts?: Set<string> }) {
  const [deplie, setDeplie] = useState(false);
  const long = texte.length > limite + 40;
  let visible = texte;
  if (long && !deplie) {
    let i = texte.lastIndexOf(" ", limite);
    if (i < limite * 0.6) i = limite;
    visible = `${texte.slice(0, i).trimEnd()}…`;
  }
  return (
    <div>
      <p className="whitespace-pre-line break-words text-foreground">
        {segmenterTexte(visible).map((s, i) =>
          s.url ? (
            <a key={i} href={s.url} target="_blank" rel="noopener noreferrer nofollow" className="font-medium text-primary underline-offset-2 hover:underline">
              {courts.has(s.url) ? domaine(s.url) : s.texte}
            </a>
          ) : (
            <span key={i}>{s.texte}</span>
          ),
        )}
      </p>
      {long && (
        <button type="button" onClick={() => setDeplie((d) => !d)} className="mt-1 text-sm font-semibold text-primary" aria-expanded={deplie}>
          {deplie ? "Réduire" : "Lire la suite"}
        </button>
      )}
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ aperçus
const MARQUES: Record<string, { nom: string; couleur: string }> = {
  tiktok: { nom: "TikTok", couleur: "#111111" },
  facebook: { nom: "Facebook", couleur: "#1877F2" },
  instagram: { nom: "Instagram", couleur: "#E1306C" },
};

/** Aperçu local d'une URL (serveur antérieur, rédaction) */
export function apercuLocal(url: string): LienApercu {
  const type = typeLien(url);
  const yt = youtube(url);
  return {
    url, type, statut: "local", titre: "", description: "", site: domaine(url), auteur: "", duree: null,
    fournisseur: MARQUES[type]?.nom ?? (yt ? "YouTube" : domaine(url)),
    image: yt ? `https://i.ytimg.com/vi/${yt.id}/hqdefault.jpg` : type === "image" ? url : null,
    video_id: yt?.id ?? null, vertical: yt?.vertical ?? type === "tiktok", integrable: Boolean(yt),
    media_url: ["video", "audio", "pdf", "image"].includes(type) ? url : null, mime: "", taille: null, depart: yt?.depart ?? 0,
  };
}

export const liensDe = (p: Publication) => p.liens ?? extraireUrls(p.texte).map(apercuLocal);

function CarteYoutube({ l }: { l: LienApercu }) {
  const [lecture, setLecture] = useState(false);
  const [muet, setMuet] = useState(false);
  const iframe = useRef<HTMLIFrameElement>(null);
  const commande = (func: string) =>
    iframe.current?.contentWindow?.postMessage(JSON.stringify({ event: "command", func, args: "" }), "https://www.youtube-nocookie.com");
  const lecteur = useRef<Lecteur>({ pause: () => commande("pauseVideo") });
  useEffect(() => () => liberer(lecteur.current), []);
  const ref = useVisibilite<HTMLDivElement>((f) => {
    if (lecture && f < 0.35) {
      commande("pauseVideo");
      liberer(lecteur.current); // un autre lecteur peut reprendre la lecture automatique
    }
    if (!lecture && f >= 0.8 && autoplayActif() && actif === null) {
      setMuet(true);
      setLecture(true);
      activer(lecteur.current);
    }
  });
  const titre = l.titre || "Vidéo YouTube";
  const params = new URLSearchParams({ autoplay: "1", playsinline: "1", rel: "0", enablejsapi: "1", ...(muet ? { mute: "1" } : {}), ...(l.depart ? { start: String(l.depart) } : {}) });
  return (
    <div ref={ref} className="overflow-hidden rounded-xl border border-border bg-surface-muted">
      <div className={cn("relative bg-black", l.vertical ? "mx-auto aspect-[9/16] max-h-[32rem]" : "aspect-video")}>
        {lecture ? (
          <iframe
            ref={iframe}
            title={titre}
            src={`https://www.youtube-nocookie.com/embed/${l.video_id}?${params}`}
            allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
            allowFullScreen
            className="absolute inset-0 size-full"
          />
        ) : (
          <button
            type="button"
            aria-label={`Lire la vidéo YouTube : ${titre}`}
            onClick={() => {
              setLecture(true);
              activer(lecteur.current);
            }}
            className="group absolute inset-0"
          >
            <img src={l.image ?? `https://i.ytimg.com/vi/${l.video_id}/hqdefault.jpg`} alt="" loading="lazy" className={cn("size-full", l.vertical ? "object-contain" : "object-cover")} />
            <span className="absolute inset-0 grid place-items-center">
              <span className="grid h-12 w-16 place-items-center rounded-2xl bg-[#FF0033] shadow-lg transition-transform group-hover:scale-110">
                <Play className="size-7 fill-white text-white" aria-hidden />
              </span>
            </span>
            {l.vertical && <span className="absolute left-2 top-2 inline-flex items-center gap-1 rounded bg-black/75 px-2 py-0.5 text-xs font-bold text-white"><Smartphone className="size-3" aria-hidden /> Shorts</span>}
            {l.duree ? <span className="absolute bottom-2 right-2 rounded bg-black/75 px-2 py-0.5 text-xs font-bold text-white">{dureeLisible(l.duree)}</span> : null}
          </button>
        )}
      </div>
      <a href={l.url} target="_blank" rel="noopener noreferrer" className="flex items-center gap-3 px-3 py-2.5 hover:bg-surface">
        <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-[#FF0033]/10 text-[#FF0033]"><Play className="size-4 fill-current" aria-hidden /></span>
        <span className="min-w-0 flex-1">
          <span className="line-clamp-2 text-sm font-semibold text-foreground">{titre}</span>
          {l.auteur && <span className="block truncate text-xs text-subtle">{l.auteur}</span>}
        </span>
        <ExternalLink className="size-4 shrink-0 text-subtle" aria-label="Ouvrir dans YouTube" />
      </a>
    </div>
  );
}

function Media({ type, url, titre }: { type: "video" | "audio"; url: string; titre: string }) {
  const el = useRef<HTMLVideoElement & HTMLAudioElement>(null);
  const lecteur = useRef<Lecteur>({ pause: () => el.current?.pause() });
  useEffect(() => () => liberer(lecteur.current), []);
  const ref = useVisibilite<HTMLDivElement>((f) => {
    const m = el.current;
    if (!m) return;
    if (f < 0.35 && !m.paused) m.pause();
    if (type === "video" && f >= 0.8 && m.paused && m.currentTime === 0 && autoplayActif() && actif === null) {
      m.muted = true;
      void m.play().catch(() => undefined);
    }
  });
  const props = {
    ref: el, src: url, controls: true, preload: "metadata" as const, "aria-label": titre,
    onPlay: () => activer(lecteur.current),
    onPause: () => liberer(lecteur.current),
    onEnded: () => liberer(lecteur.current),
  };
  return (
    <div ref={ref} className="overflow-hidden rounded-xl border border-border bg-black">
      {type === "video" ? <video {...props} playsInline className="max-h-[32rem] w-full" /> : <audio {...props} className="w-full" />}
    </div>
  );
}

function CarteDocument({ nom, url, taille }: { nom: string; url: string; taille?: number | null }) {
  return (
    <a href={url} target="_blank" rel="noopener noreferrer" className="flex items-center gap-3 rounded-xl border border-border bg-surface-muted p-3 hover:bg-surface">
      <span className="grid size-10 place-items-center rounded-lg bg-danger/10 text-danger"><FileText className="size-5" aria-hidden /></span>
      <span className="min-w-0 flex-1">
        <span className="block truncate font-semibold text-foreground">{nom}</span>
        <span className="text-xs text-subtle">{["PDF", tailleLisible(taille)].filter(Boolean).join(" · ")}</span>
      </span>
      <ExternalLink className="size-4 text-subtle" aria-hidden />
    </a>
  );
}

function CarteLien({ l }: { l: LienApercu }) {
  const marque = MARQUES[l.type];
  const titre = l.titre || (marque ? `Voir sur ${marque.nom}` : l.site);
  return (
    <a href={l.url} target="_blank" rel="noopener noreferrer nofollow" className="block overflow-hidden rounded-xl border border-border bg-surface-muted hover:bg-surface">
      {l.image && <img src={l.image} alt="" loading="lazy" className={cn("w-full object-cover", l.vertical ? "aspect-[4/5]" : "aspect-[1.91]")} />}
      <span className="flex items-start gap-3 p-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-lg" style={{ background: `${marque?.couleur ?? "#4f46e5"}1f`, color: marque?.couleur ?? "#4f46e5" }}>
          <Link2 className="size-4" aria-hidden />
        </span>
        <span className="min-w-0">
          <span className="block truncate text-[11px] font-bold uppercase tracking-wide text-subtle">{l.site}</span>
          <span className="line-clamp-2 font-semibold text-foreground">{titre}</span>
          {l.description && <span className="line-clamp-2 text-sm text-muted">{l.description}</span>}
        </span>
      </span>
    </a>
  );
}

export function ApercuLien({ l }: { l: LienApercu }) {
  if (l.type === "youtube" && l.video_id) return <CarteYoutube l={l} />;
  if ((l.type === "video" || l.type === "audio") && l.media_url) return <Media type={l.type} url={l.media_url} titre={l.titre || domaine(l.url)} />;
  if (l.type === "pdf") return <CarteDocument nom={l.titre || "Document PDF"} url={l.media_url ?? l.url} taille={l.taille} />;
  if (l.type === "image" && l.media_url) return <Galerie images={[l.media_url]} />;
  return <CarteLien l={l} />;
}

// ------------------------------------------------------------------------------------------------ images
export function Galerie({ images }: { images: string[] }) {
  const [ouverte, setOuverte] = useState<number | null>(null);
  const n = Math.min(images.length, 4);
  useEffect(() => {
    if (ouverte === null) return;
    const touche = (e: KeyboardEvent) => e.key === "Escape" && setOuverte(null);
    window.addEventListener("keydown", touche);
    return () => window.removeEventListener("keydown", touche);
  }, [ouverte]);
  return (
    <>
      <div className={cn("grid gap-1 overflow-hidden rounded-xl", n === 1 ? "grid-cols-1" : "grid-cols-2", n === 3 && "grid-rows-2")}>
        {images.slice(0, 4).map((src, i) => (
          <button key={src} type="button" aria-label={`Agrandir la photo ${i + 1} sur ${images.length}`} onClick={() => setOuverte(i)}
            className={cn("bg-surface-muted", n === 3 && i === 0 && "row-span-2")}>
            <img src={src} alt="" loading="lazy" decoding="async" className={cn("size-full object-cover", n === 1 ? "max-h-[30rem]" : "aspect-square")} />
          </button>
        ))}
      </div>
      {ouverte !== null && (
        <div role="dialog" aria-modal aria-label="Photo" className="fixed inset-0 z-50 grid place-items-center bg-black/90 p-4" onClick={() => setOuverte(null)}>
          <button type="button" aria-label="Fermer" className="absolute right-4 top-4 rounded-full bg-white/10 p-2 text-white" onClick={() => setOuverte(null)}>
            <X className="size-5" />
          </button>
          <img src={images[ouverte]} alt="" className="max-h-full max-w-full object-contain" />
        </div>
      )}
    </>
  );
}

/** Médias d'une publication : photos, pièces jointes, puis aperçus des liens */
export function MediasPublication({ p }: { p: Publication }) {
  const blocs: ReactNode[] = [];
  if (p.images.length) blocs.push(<Galerie key="images" images={p.images} />);
  (p.medias ?? []).forEach((m: MediaPublication, i) =>
    blocs.push(m.type === "pdf"
      ? <CarteDocument key={`m${i}`} nom={m.nom || "Document PDF"} url={m.url} taille={m.taille} />
      : <Media key={`m${i}`} type={m.type} url={m.url} titre={m.nom || (m.type === "video" ? "Vidéo" : "Audio")} />),
  );
  liensDe(p).forEach((l, i) => {
    if (!(l.type === "image" && p.images.length)) blocs.push(<ApercuLien key={`l${i}`} l={l} />);
  });
  return blocs.length ? <div className="space-y-2">{blocs}</div> : null;
}

// Liens des publications : détection, normalisation et classement — mêmes règles que le serveur
// (communaute/apercus.py) et l'application mobile, pour l'aperçu à la rédaction et les publications anciennes.

const URL_RE = /\b((?:https?:\/\/|www\.)[^\s<>"'«»]+)/gi;
const PONCTUATION = ".,;:!?…»)]}'\"";
const SUIVI = new Set(["si", "fbclid", "gclid", "igshid", "igsh", "mc_cid", "mc_eid", "feature", "pp", "ref_src", "_r", "is_from_webapp", "sender_device"]);
const YT_ID = /^[A-Za-z0-9_-]{11}$/;
const EXTENSIONS: Record<string, string[]> = {
  video: [".mp4", ".m4v", ".webm", ".mov"],
  audio: [".mp3", ".m4a", ".aac", ".ogg", ".oga", ".wav", ".opus"],
  image: [".jpg", ".jpeg", ".png", ".webp", ".gif"],
  pdf: [".pdf"],
};

function nettoyer(brute: string) {
  let url = brute;
  while (url && PONCTUATION.includes(url[url.length - 1])) {
    if (url.endsWith(")") && (url.match(/\(/g)?.length ?? 0) >= (url.match(/\)/g)?.length ?? 0)) break;
    url = url.slice(0, -1);
  }
  return url;
}

/** Forme canonique (https:// devant « www. », hôte en minuscules, fragment et paramètres de pistage retirés). */
export function normaliserUrl(brute: string): string | null {
  let url = brute.trim();
  if (url.toLowerCase().startsWith("www.")) url = `https://${url}`;
  let u: URL;
  try {
    u = new URL(url);
  } catch {
    return null;
  }
  if (!["http:", "https:"].includes(u.protocol) || !u.hostname || u.username || u.password) return null;
  const params = [...u.searchParams.entries()].filter(([k]) => !SUIVI.has(k.toLowerCase()) && !k.toLowerCase().startsWith("utm_"));
  const requete = new URLSearchParams(params).toString();
  // Chemin tel que saisi (URL encode les accents ; le serveur les conserve)
  const apresHote = url.slice(url.indexOf("://") + 3);
  const debut = apresHote.indexOf("/");
  let chemin = debut < 0 ? "" : apresHote.slice(debut);
  const fin = chemin.search(/[?#]/);
  if (fin >= 0) chemin = chemin.slice(0, fin);
  const port = u.port && u.port !== "80" && u.port !== "443" ? `:${u.port}` : "";
  return `${u.protocol}//${u.hostname.toLowerCase()}${port}${chemin || "/"}${requete ? `?${requete}` : ""}`;
}

export type Segment = { texte: string; url?: string | null };

export function segmenterTexte(texte: string): Segment[] {
  const segments: Segment[] = [];
  let position = 0;
  for (const m of texte.matchAll(URL_RE)) {
    const brute = nettoyer(m[1]);
    const debut = m.index ?? 0;
    if (debut > position) segments.push({ texte: texte.slice(position, debut) });
    segments.push({ texte: brute, url: normaliserUrl(brute) });
    position = debut + brute.length;
  }
  if (position < texte.length) segments.push({ texte: texte.slice(position) });
  return segments;
}

export function extraireUrls(texte: string, limite = 3): string[] {
  const vues: string[] = [];
  for (const m of texte.matchAll(URL_RE)) {
    const n = normaliserUrl(nettoyer(m[1]));
    if (n && !vues.includes(n)) {
      vues.push(n);
      if (vues.length >= limite) break;
    }
  }
  return vues;
}

export function youtube(url: string): { id: string; vertical: boolean; depart: number } | null {
  let u: URL;
  try {
    u = new URL(url);
  } catch {
    return null;
  }
  const hote = u.hostname.toLowerCase().replace(/^(www|m|music)\./, "");
  const segments = u.pathname.split("/").filter(Boolean);
  let id: string | null = null;
  let vertical = false;
  if (hote === "youtu.be" && segments.length) id = segments[0];
  else if (hote === "youtube.com" || hote === "youtube-nocookie.com") {
    if (segments[0] === "watch") id = u.searchParams.get("v");
    else if (segments.length >= 2 && ["shorts", "embed", "live", "v", "e"].includes(segments[0])) {
      id = segments[1];
      vertical = segments[0] === "shorts";
    }
  }
  if (!id || !YT_ID.test(id)) return null;
  const t = u.searchParams.get("t") ?? u.searchParams.get("start") ?? "";
  const m = /^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?$/.exec(t);
  const depart = m && t ? Number(m[1] ?? 0) * 3600 + Number(m[2] ?? 0) * 60 + Number(m[3] ?? 0) : 0;
  return { id, vertical, depart };
}

export function typeLien(url: string): string {
  if (youtube(url)) return "youtube";
  let u: URL | null = null;
  try {
    u = new URL(url);
  } catch {
    /* lien invalide : page */
  }
  const hote = (u?.hostname ?? "").toLowerCase().replace(/^www\./, "");
  if (hote.endsWith("tiktok.com")) return "tiktok";
  if (hote.endsWith("facebook.com") || hote === "fb.watch" || hote === "fb.com") return "facebook";
  if (hote.endsWith("instagram.com")) return "instagram";
  const chemin = (u?.pathname ?? "").toLowerCase();
  for (const [type, ext] of Object.entries(EXTENSIONS)) if (ext.some((e) => chemin.endsWith(e))) return type;
  return "page";
}

export const domaine = (url: string) => {
  try {
    return new URL(url).hostname.toLowerCase().replace(/^www\./, "");
  } catch {
    return url;
  }
};

export function dureeLisible(s: number) {
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const deux = (v: number) => String(v).padStart(2, "0");
  return h ? `${h}:${deux(m)}:${deux(sec)}` : `${m}:${deux(sec)}`;
}

export function tailleLisible(o?: number | null) {
  if (!o) return "";
  return o < 1024 * 1024 ? `${Math.round(o / 1024)} Ko` : `${(o / (1024 * 1024)).toFixed(1).replace(".", ",")} Mo`;
}

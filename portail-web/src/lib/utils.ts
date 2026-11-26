import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const nombre = new Intl.NumberFormat("fr-FR");
const compact = new Intl.NumberFormat("fr-FR", { notation: "compact", maximumFractionDigits: 1 });

export function formatNumber(n: number, opts: { compact?: boolean } = {}) {
  return opts.compact && Math.abs(n) >= 10_000 ? compact.format(n) : nombre.format(n);
}

export function formatMoney(n: number, currency: string) {
  try {
    return new Intl.NumberFormat("fr-FR", { style: "currency", currency, maximumFractionDigits: 0 }).format(n);
  } catch {
    return `${nombre.format(n)} ${currency}`;
  }
}

const mois = new Intl.DateTimeFormat("fr-FR", { month: "short" });
const moisAnnee = new Intl.DateTimeFormat("fr-FR", { month: "long", year: "numeric" });

/** « 2026-03 » → « mars » (ou « mars 2026 » en version longue) */
export function formatMonth(ym: string, long = false) {
  const [y, m] = ym.split("-").map(Number);
  const d = new Date(y, m - 1, 1);
  return (long ? moisAnnee : mois).format(d).replace(".", "");
}

const dateHeure = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeStyle: "short" });

export function formatDateTime(iso: string) {
  return dateHeure.format(new Date(iso));
}

/** Variation en % vs période précédente ; null si non calculable. */
export function delta(value: number, previous?: number | null) {
  if (previous === undefined || previous === null || previous === 0) return null;
  return Math.round(((value - previous) / previous) * 100);
}

const dateSeule = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium" });

/** « 2026-11-20 » ou ISO complet → « 20 nov. 2026 » ; « — » si vide. */
export function formatDate(value: string | null | undefined) {
  if (!value) return "—";
  const d = /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(`${value}T00:00:00`) : new Date(value);
  return Number.isNaN(d.getTime()) ? value : dateSeule.format(d);
}

/** ISO → valeur d'un <input type="datetime-local"> (heure locale). */
export function versSaisieLocale(iso: string | null | undefined) {
  if (!iso) return "";
  const d = new Date(iso);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

/** Valeur d'un <input type="datetime-local"> → ISO (fuseau du navigateur). */
export function depuisSaisieLocale(v: string) {
  return v ? new Date(v).toISOString() : null;
}

const heure = new Intl.DateTimeFormat("fr-FR", { hour: "2-digit", minute: "2-digit" });
export const formatHeure = (iso: string) => heure.format(new Date(iso));

const jourLong = new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "long" });
const jourCourt = new Intl.DateTimeFormat("fr-FR", { day: "2-digit" });
const moisCourt = new Intl.DateTimeFormat("fr-FR", { month: "short" });

/** « dimanche 30 novembre · 09:00 – 12:00 » */
export function formatPlage(debut: string, fin: string) {
  const d = new Date(debut);
  const f = new Date(fin);
  const memeJour = d.toDateString() === f.toDateString();
  return memeJour
    ? `${jourLong.format(d)} · ${formatHeure(debut)} – ${formatHeure(fin)}`
    : `du ${jourLong.format(d)} au ${jourLong.format(f)}`;
}

export function pastilleDate(iso: string) {
  const d = new Date(iso);
  return { jour: jourCourt.format(d), mois: moisCourt.format(d).replace(".", "") };
}

const relatif = new Intl.RelativeTimeFormat("fr-FR", { numeric: "auto" });

/** « il y a 5 minutes », « hier »… puis la date au-delà d'une semaine. */
export function ilYa(iso: string, maintenant = Date.now()) {
  const s = Math.round((new Date(iso).getTime() - maintenant) / 1000);
  const abs = Math.abs(s);
  if (abs < 60) return "à l'instant";
  if (abs < 3600) return relatif.format(Math.round(s / 60), "minute");
  if (abs < 86400) return relatif.format(Math.round(s / 3600), "hour");
  if (abs < 7 * 86400) return relatif.format(Math.round(s / 86400), "day");
  return formatDate(iso);
}

export function initiales(nom: string) {
  return (
    nom
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((m) => m[0]?.toUpperCase())
      .join("") || "?"
  );
}

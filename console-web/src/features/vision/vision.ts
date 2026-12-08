import type { Bloc } from "@/features/communication/eglise/types";

export type Code = { code: string; libelle: string };
export type Codes = {
  themes: Code[];
  circonstances: Code[];
  fonds: string[];
  types_temps_forts: Code[];
  fetes: { date: string; code: string; libelle: string }[];
  droits: { create: boolean; update: boolean; delete: boolean; manage: boolean };
};

export type Passage = { reference: string; texte: string; introuvable?: boolean };

export type ThemeCourt = {
  id: number;
  niveau: "annuel" | "mensuel";
  annee: number;
  mois: number | null;
  periode: string;
  titre: string;
  sous_titre: string;
  debut: string;
  fin: string;
  references: string[];
  fond: string;
  visuel: string | null;
  en_cours: boolean;
  statut: Statut;
  statut_libelle: string;
  lance_le: string | null;
  a_venir?: boolean;
  archive?: boolean;
  a_visuel?: boolean;
  parent_id: number | null;
};

export type Statut = "brouillon" | "en_validation" | "valide" | "retire";

export type Theme = ThemeCourt & {
  visuel_hd: string | null;
  passages: Passage[];
  exhortation: Bloc[];
  credo: string[];
  auteur: string;
  audio: string | null;
  credo_audio: string | null;
  video_url: string;
  version: string;
  exhortation_source: string;
  credo_source: string;
  themes: string[];
  publier_fil: boolean;
  notifier: boolean;
  motif: string;
  publication: number | null;
  valide_par: string | null;
  soumis_par: string | null;
  valide_le: string | null;
  mois_themes: ThemeCourt[];
};

export type Parole = {
  date: string;
  reference: string;
  texte: string;
  source: string;
  source_libelle: string;
  contexte: string;
  fond: string;
  circonstance: string;
  meditation?: string;
  enregistree?: boolean;
  temps_fort?: string | null;
};

export const FONDS: Record<string, { nom: string; fond: string; encre: string; accent: string }> = {
  aube: { nom: "Aube", fond: "linear-gradient(135deg,#312E81,#4F46E5 55%,#7C3AED)", encre: "#FFFFFF", accent: "#FACC15" },
  nuit: { nom: "Nuit étoilée", fond: "linear-gradient(135deg,#020617,#0F172A 50%,#1E3A8A)", encre: "#FFFFFF", accent: "#FACC15" },
  olivier: { nom: "Mont des Oliviers", fond: "linear-gradient(135deg,#14532D,#3F6212 55%,#65A30D)", encre: "#FFFFFF", accent: "#FDE68A" },
  pourpre: { nom: "Pourpre royale", fond: "linear-gradient(135deg,#581C87,#7E22CE 55%,#BE185D)", encre: "#FFFFFF", accent: "#FACC15" },
  sable: { nom: "Sable du désert", fond: "linear-gradient(135deg,#FEF3C7,#FDE68A 55%,#F59E0B)", encre: "#3B2106", accent: "#92400E" },
  ocean: { nom: "Mer de Galilée", fond: "linear-gradient(135deg,#083344,#0E7490 55%,#0891B2)", encre: "#FFFFFF", accent: "#A5F3FC" },
};

export const fond = (code: string) => FONDS[code] ?? FONDS.aube;

export const STATUTS: Record<Statut, { libelle: string; classe: string }> = {
  brouillon: { libelle: "Brouillon", classe: "bg-surface-muted text-muted" },
  en_validation: { libelle: "En validation pastorale", classe: "bg-amber-100 text-amber-900" },
  valide: { libelle: "Validé", classe: "bg-emerald-100 text-emerald-900" },
  retire: { libelle: "Retiré", classe: "bg-red-100 text-red-900" },
};

export const SOURCES: Record<string, string> = {
  programme: "bg-indigo-100 text-indigo-900",
  celebration: "bg-amber-100 text-amber-900",
  evenement: "bg-emerald-100 text-emerald-900",
  theme: "bg-sky-100 text-sky-900",
  quotidien: "bg-surface-muted text-muted",
  secours: "bg-red-50 text-red-800",
};

export const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];

export const dateFr = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });

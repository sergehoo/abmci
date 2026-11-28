/** Bible 2.0 (INN-32) : API commune (application, portail), données personnelles synchronisées. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ensureCsrf } from "@/lib/api";

export type Edition = { code: string; nom: string; langue: string; disponible: boolean; licence_label: string; mention: string };
export type Verset = { numero: number; texte: string };
export type Voisin = { livre: string; nom: string; nom_fr: string; chapitre: number } | null;
export type Chapitre2 = { version: string; langue: string; livre: string; nom: string; chapitre: number; versets: Verset[]; precedent: Voisin; suivant: Voisin };
export type Comparaison = {
  reference: string;
  versions: { code: string; nom: string; langue: string }[];
  lignes: { verset: number; textes: Record<string, { numero: string; texte: string }> }[];
};
export type ResultatRecherche = { livre: string; nom: string; chapitre: number; verset: number; texte: string; extrait: string };
export type Reference = { livre: string; nom: string; chapitre: number; verset: number; verset_fin: number | null; texte: string };

type Element = { uuid: string; modifie_le: string; supprime: boolean; version: string; livre: string; chapitre: number; verset: number };
export type Surlignage = Element & { couleur: string };
export type Note = Element & { verset_fin: number | null; texte: string };
export type Favori = Element & { verset_fin: number | null };
export type EtatPerso = { surlignages: Surlignage[]; notes: Note[]; favoris: Favori[] };

/** Teintes de surlignage (style en ligne : indépendant de la palette du thème). */
export const COULEURS: Record<string, string> = {
  jaune: "rgba(250, 204, 21, 0.35)",
  vert: "rgba(34, 197, 94, 0.28)",
  bleu: "rgba(56, 189, 248, 0.3)",
  rose: "rgba(244, 114, 182, 0.3)",
  violet: "rgba(167, 139, 250, 0.32)",
};

export function useEditions() {
  return useQuery({ queryKey: ["bible2", "editions"], queryFn: ({ signal }) => api<Edition[]>("/bible/versions/", { signal }), staleTime: 10 * 60_000 });
}

export function useEtatPerso(actif: boolean) {
  return useQuery({ queryKey: ["bible2", "moi"], queryFn: ({ signal }) => api<EtatPerso>("/bible/moi/", { signal }), enabled: actif });
}

export function useSynchroniser() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (changes: Partial<Record<"surlignages" | "notes" | "favoris", unknown[]>>) => {
      await ensureCsrf();
      return api<EtatPerso>("/bible/moi/synchroniser/", { method: "POST", body: changes });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["bible2", "moi"] }),
  });
}

/** Identifiant choisi par l'appareil pour la synchronisation idempotente (contexte sécurisé : HTTPS ou local). */
export function nouvelId(): string {
  return crypto.randomUUID();
}

/** « … [[berger]] … » → segments à mettre en évidence (aucun HTML injecté). */
export function segmentsExtrait(extrait: string) {
  return extrait.split(/(\[\[.*?\]\])/g).filter(Boolean).map((s) => (s.startsWith("[[") ? { mis: true, texte: s.slice(2, -2) } : { mis: false, texte: s }));
}

const CLE_TAILLE = "portail:bible:taille";
export function tailleLue() {
  try {
    return Number(localStorage.getItem(CLE_TAILLE)) || 18;
  } catch {
    return 18;
  }
}
export function memoriserTaille(t: number) {
  try {
    localStorage.setItem(CLE_TAILLE, String(t));
  } catch {
    /* navigation privée */
  }
}

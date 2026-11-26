import type { LivreBible } from "@/lib/types";

const CLE = "portail:bible:derniere-lecture";

export type Position = { version: string; livre: string; chapitre: number };

export const cheminChapitre = (p: Position) => `/bible/${encodeURIComponent(p.version)}/${encodeURIComponent(p.livre)}/${p.chapitre}`;

export function memoriser(p: Position) {
  try {
    localStorage.setItem(CLE, JSON.stringify(p));
  } catch {
    /* stockage indisponible (navigation privée) : sans conséquence */
  }
}

export function derniereLecture(): Position | null {
  try {
    const p = JSON.parse(localStorage.getItem(CLE) ?? "null");
    return p && typeof p.version === "string" && typeof p.livre === "string" && Number.isInteger(p.chapitre) ? p : null;
  } catch {
    return null;
  }
}

/** Chapitre précédent / suivant, en passant d'un livre à l'autre. */
export function voisins(livres: LivreBible[], livre: string, chapitre: number) {
  const i = livres.findIndex((l) => l.livre === livre);
  if (i < 0) return { precedent: null, suivant: null };
  const precedent =
    chapitre > 1 ? { livre, chapitre: chapitre - 1 } : i > 0 ? { livre: livres[i - 1].livre, chapitre: livres[i - 1].chapitres } : null;
  const suivant =
    chapitre < livres[i].chapitres ? { livre, chapitre: chapitre + 1 } : i < livres.length - 1 ? { livre: livres[i + 1].livre, chapitre: 1 } : null;
  return { precedent, suivant };
}

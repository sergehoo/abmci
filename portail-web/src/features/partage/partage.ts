// Partage universel (portail) : références structurées, cartes calculées par le serveur avec les droits du lecteur,
// destinations internes (fil, story, message, groupe, salon en direct) et compteur réel. Mêmes règles que l'application.
import { api, ensureCsrf } from "@/lib/api";

export type Reference = { type: string; id: string; fond?: string; libelle?: string };

export type CarteContenu = {
  type: string;
  id: string;
  disponible: boolean;
  libelle?: string;
  titre?: string;
  sous_titre?: string;
  texte?: string;
  image?: string | null;
  lien?: string | null;
  app?: Record<string, unknown>;
  versets?: { numero: number; texte: string }[];
  fond?: string;
  mention?: string;
  tronque?: boolean;
  texte_disponible?: boolean;
  motif?: string;
  auteur?: { nom: string; photo: string | null };
};

export type Destinations = {
  canaux: Record<string, boolean>;
  conversations: { id: number; type: string; titre: string; photo: string | null }[];
  groupes: { id: number; nom: string }[];
  salons: { id: number; titre: string }[];
};

export type Resultat = { canal: string; ok: boolean; detail?: string; conversation?: number };

/** [16, 17, 18, 20] → « 16-18, 20 » */
export function plages(numeros: number[], separateur = ", ") {
  const tries = [...new Set(numeros)].sort((a, b) => a - b);
  const morceaux: string[] = [];
  for (let i = 0; i < tries.length; i++) {
    let j = i;
    while (j + 1 < tries.length && tries[j + 1] === tries[j] + 1) j++;
    morceaux.push(j === i ? `${tries[i]}` : `${tries[i]}-${tries[j]}`);
    i = j;
  }
  return morceaux.join(separateur);
}

export const refVersets = (version: string, livre: string, chapitre: number, numeros: number[], fond?: string): Reference => ({
  type: "verset",
  id: `${version.toUpperCase()}:${livre.toUpperCase()}:${chapitre}:${plages(numeros, ",")}`,
  ...(fond ? { fond } : {}),
});

/** Lien du portail (absolu) → chemin du routeur (« /bible/LSG/Jean/3#v16 ») ; null pour un lien externe. */
export function cheminInterne(lien?: string | null) {
  if (!lien) return null;
  try {
    const u = new URL(lien, window.location.origin);
    const i = u.pathname.indexOf("/portail/");
    return i >= 0 ? `${u.pathname.slice(i + 8)}${u.search}${u.hash}` : null;
  } catch {
    return null;
  }
}

/** Copie dans le presse-papiers ; repli si la permission est refusée (navigateur intégré, contexte non sécurisé).
 * Renvoie false si aucune méthode n'a fonctionné : l'interface propose alors une copie manuelle. */
export async function copierTexte(texte: string) {
  try {
    await navigator.clipboard.writeText(texte);
    return true;
  } catch {
    /* permission refusée : repli ci-dessous */
  }
  try {
    const zone = document.createElement("textarea");
    zone.value = texte;
    zone.setAttribute("readonly", "");
    Object.assign(zone.style, { position: "fixed", top: "0", left: "0", opacity: "0" });
    document.body.appendChild(zone);
    zone.select();
    const ok = document.execCommand("copy");
    zone.remove();
    return ok;
  } catch {
    return false;
  }
}

export function texteExterne(c: CarteContenu, mot = "") {
  const corps =
    c.type === "verset"
      ? [c.versets?.length ? `« ${c.versets.map((v) => v.texte).join(" ")} »` : "", `— ${c.titre} (${c.sous_titre})`, c.mention ?? ""]
      : [c.titre ?? "", c.texte ?? ""];
  return [mot, ...corps].filter(Boolean).join("\n");
}

const BASE = "/portail/partage";

export const chargerCarte = (r: Reference) =>
  api<{ carte: CarteContenu; partages: number; public: boolean }>(
    `${BASE}/carte/?${new URLSearchParams(Object.entries(r).filter(([, v]) => v) as [string, string][])}`,
  );

export const chargerDestinations = () => api<Destinations>(`${BASE}/destinations/`);

export async function envoyer(r: Reference, destinations: Record<string, unknown>[], commentaire = "") {
  await ensureCsrf();
  return api<{ resultats: Resultat[]; partages: number }>(`${BASE}/`, {
    method: "POST",
    body: { contenu: r, commentaire, destinations },
  });
}

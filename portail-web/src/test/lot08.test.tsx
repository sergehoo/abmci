import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { Membre } from "@/lib/types";
import { mockApi, renderRoutes } from "./utils";

const membre: Membre = {
  id: 7, prenom: "Awa", nom: "Koné", email: "awa@ex.ci", eglise: null,
  espaces: { fil: false, prieres: false, messagerie: false, dons: true, entraide: false, academy: true, quiz: true },
};
type Appel = { url: string; init?: RequestInit };

function api(reponses: Record<string, unknown>, appels: Appel[] = []) {
  document.cookie = "csrftoken=jeton";
  return mockApi((url, init) => {
    appels.push({ url, init });
    if (url.endsWith("/portail/session/")) return { body: { membre } };
    const methode = init?.method ?? "GET";
    for (const [cle, body] of Object.entries(reponses)) {
      const [verbe, fin] = cle.includes(" ") ? cle.split(" ") : ["GET", cle];
      if (verbe === methode && url.includes(fin)) return { status: methode === "POST" ? 201 : 200, body };
    }
    return undefined;
  });
}

const cours = {
  id: 1, slug: "fondements", titre: "Fondements de la foi", theme: "Discipulat", resume: "", image: null, niveau: "debutant", niveau_label: "Débutant",
  ouvert_a_tous: true, eglise: null, formateurs: ["Paul Yao"], chapitres: 1, duree_minutes: 25, accessible: true, description: "Les bases.", seuil_reussite: 70,
  evaluation_finale: [], programme: [{ id: 1, titre: "Le salut", resume: "", ressources: [{ id: 4, type: "video", type_label: "Vidéo", titre: "Enseignement", duree_minutes: 20, terminee: false }], evaluations: [{ id: 9, titre: "Bilan", reussie: false }] }],
};

describe("Lot 08 — portail", () => {
  it("academy : inscription puis évaluation corrigée", async () => {
    const appels: Appel[] = [];
    let inscrit = false;
    mockApi((url, init) => {
      appels.push({ url, init });
      document.cookie = "csrftoken=jeton";
      if (url.endsWith("/portail/session/")) return { body: { membre } };
      if (url.endsWith("/academy/cours/fondements/inscription/")) { inscrit = true; return { status: 201, body: {} }; }
      if (url.endsWith("/academy/cours/fondements/")) return { body: { ...cours, mon_inscription: inscrit ? { statut: "active", statut_label: "En cours", progression: 0, inscrit_le: "", termine_le: null, certificat: null } : null } };
      if (url.endsWith("/academy/evaluations/9/") && init?.method === "POST") return { status: 201, body: { score: 100, reussie: true, certificat: "abc", tentatives_restantes: 2, progression: 100, correction: [{ id: 3, correcte: true, bonnes: [1], explication: "Éphésiens 2:8." }] } };
      if (url.endsWith("/academy/evaluations/9/")) return { body: { id: 9, titre: "Bilan", consigne: "", seuil: 70, chapitre: "Le salut", questions: [{ id: 3, texte: "Comment sommes-nous sauvés ?", choix: ["Par les œuvres", "Par la grâce"], multiple: false }], tentatives: 0, tentatives_restantes: 3, meilleur_score: null, reussie: false } };
      return undefined;
    });
    renderRoutes(routes, "/academy/fondements");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Suivre ce cours" }));
    await user.click(await screen.findByRole("link", { name: /Bilan/ }));
    await user.click(await screen.findByLabelText("Par la grâce"));
    await user.click(screen.getByRole("button", { name: "Valider mes réponses" }));
    expect(await screen.findByText(/Score : 100 % — évaluation réussie · certificat délivré/)).toBeInTheDocument();
    const envoi = appels.find((a) => a.init?.method === "POST" && a.url.includes("/evaluations/9/"));
    expect(JSON.parse(envoi!.init!.body as string)).toEqual({ reponses: { 3: [1] } });
  });

  it("quiz du jour : réponses puis correction avec référence et badge", async () => {
    const appels: Appel[] = [];
    api({
      "POST /quiz/jour/": { bonnes: 1, total: 1, serie: 1, badges: [{ code: "premier-pas", nom: "Premier pas", description: "Premier quiz terminé." }],
        correction: [{ id: 5, texte: "Dans quelle ville Jésus est-il né ?", choix: ["Nazareth", "Bethléhem"], choisie: 1, bonne_reponse: 1, correcte: true, explication: "", reference: "Matthieu 2:1", verset: null }] },
      "/quiz/jour/": { disponible: true, date: "2026-11-27", serie: 0, questions: [{ id: 5, texte: "Dans quelle ville Jésus est-il né ?", choix: ["Nazareth", "Bethléhem"], niveau: "enfant", theme: "" }] },
      "/quiz/moi/": { quiz: 0, bonnes: 0, reussite: 0, serie: 0, badges: [] },
    }, appels);
    renderRoutes(routes, "/espace/quiz");
    const user = userEvent.setup();
    await user.click(await screen.findByLabelText("Bethléhem"));
    await user.click(screen.getByRole("button", { name: "Valider" }));
    expect(await screen.findByText(/Nouveau badge : Premier pas/)).toBeInTheDocument();
    expect(screen.getByText("Matthieu 2:1")).toBeInTheDocument();
    const envoi = appels.find((a) => a.init?.method === "POST");
    expect(JSON.parse(envoi!.init!.body as string).reponses).toEqual({ 5: 1 });
  });
});

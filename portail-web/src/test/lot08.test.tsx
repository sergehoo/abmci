import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { Membre } from "@/lib/types";
import { mockApi, renderRoutes } from "./utils";

const membre: Membre = {
  id: 7, prenom: "Awa", nom: "Koné", email: "awa@ex.ci", eglise: null,
  espaces: { fil: false, prieres: false, messagerie: false, dons: true, entraide: false, academy: true, quiz: true, kids: true, mentorat: true },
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

  it("kids : mode enfant, jeu du verset, sortie protégée par le code parent", async () => {
    const appels: Appel[] = [];
    const enfant = { id: 2, prenom: "Noé", annee_naissance: 2019, avatar: "lion", tranche: "6-8", minutes_par_jour: 30, heure_debut: null, heure_fin: null, types_autorises: [], minutes_aujourdhui: 0, acces: true, raison: "" };
    api({
      "POST /kids/enfants/2/activites/": { juste: true, verset: "Dieu est amour", reference: "1 Jean 4:8" },
      "POST /kids/code/": { valide: true },
      "/kids/enfants/2/contenus/7/": { id: 7, titre: "Verset du jour", type: "jeu", type_label: "Jeu", resume: "", image: null, duree_minutes: 5, jeu: "verset", reference: "1 Jean 4:8", texte: "", mots: ["amour", "Dieu", "est"] },
      "/kids/enfants/2/contenus/": { acces: true, contenus: [{ id: 7, titre: "Verset du jour", type: "jeu", type_label: "Jeu", resume: "", image: null, duree_minutes: 5, jeu: "verset", reference: "1 Jean 4:8" }] },
      "/kids/enfants/2/journal/": { par_jour: [], activites: [] },
      "/kids/": { code_defini: true, enfants: [enfant], avatars: ["lion"], types: [] },
    }, appels);
    renderRoutes(routes, "/espace/kids");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Mode enfant" }));
    await user.click(await screen.findByRole("button", { name: /Verset du jour/ }));
    for (const mot of ["Dieu", "est", "amour"]) await user.click(await screen.findByRole("button", { name: mot }));
    await user.click(screen.getByRole("button", { name: "Vérifier" }));
    expect(await screen.findByText(/Bravo, c'est juste/)).toBeInTheDocument();
    const activite = appels.find((a) => a.init?.method === "POST" && a.url.includes("/activites/"));
    expect(JSON.parse(activite!.init!.body as string)).toMatchObject({ contenu: 7, ordre: ["Dieu", "est", "amour"] });
    await user.click(screen.getByRole("button", { name: /Parent/ }));
    await user.type(screen.getByLabelText("Code parent"), "2468");
    await user.click(screen.getByRole("button", { name: "OK" }));
    expect(await screen.findByRole("button", { name: "Mode enfant" })).toBeInTheDocument();
  });

  it("mentorat : demande d'accompagnement", async () => {
    const appels: Appel[] = [];
    api({
      "POST /mentorat/demandes/": { id: 1 },
      "/mentorat/": { types: [{ code: "bapteme", label: "Préparation au baptême" }, { code: "discipulat", label: "Discipulat" }], demandes: [], accompagnements: [], mentor: null, mentores: [], a_une_assemblee: true },
    }, appels);
    renderRoutes(routes, "/espace/mentorat");
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Je souhaite"), "bapteme");
    await user.type(screen.getByLabelText(/Vos attentes/), "Je veux me faire baptiser.");
    await user.click(screen.getByRole("button", { name: "Envoyer ma demande" }));
    await screen.findByRole("button", { name: "Envoyer ma demande" });
    const envoi = appels.find((a) => a.init?.method === "POST" && a.url.includes("/mentorat/demandes/"));
    expect(JSON.parse(envoi!.init!.body as string)).toEqual({ type: "bapteme", message: "Je veux me faire baptiser.", eglise: null });
  });
});

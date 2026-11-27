import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const resp: Session = {
  ...session,
  permissions: { ...session.permissions, "formation.view": "all", "formation.create": "all", "formation.update": "all", "formation.manage": "all" },
};

const question = {
  id: 3, texte: "Dans quelle ville Jésus est-il né ?", choix: ["Nazareth", "Bethléhem"], bonne_reponse: 1, explication: "", livre: "Matthieu", chapitre: 2,
  verset_debut: 1, verset_fin: null, reference: "Matthieu 2:1", niveau: "enfant", niveau_label: "Enfants", theme: "Évangiles", statut: "proposee",
  statut_label: "À valider", auteur: null, valide_par: null, derniere_utilisation: null,
};

describe("Lot 08 — Academy et quiz", () => {
  it("valide une question de la banque", async () => {
    let corps: string | undefined;
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: resp };
      if (url.endsWith("/console/quiz/questions/3/") && init?.method === "POST") { corps = init.body as string; return { body: { ...question, statut: "validee" } }; }
      if (url.includes("/console/quiz/questions/")) return { body: { count: 1, results: [question], compteurs: { proposee: 1 }, livres: ["Matthieu"], niveaux: [], droits: { update: true, manage: true } } };
      return { status: 404 };
    });
    renderRoutes(routes, "/formations/quiz");
    const user = userEvent.setup();
    expect(await screen.findByText("Matthieu 2:1")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /valider/i }));
    await waitFor(() => expect(JSON.parse(corps!)).toEqual({ action: "valider" }));
  });

  it("ajoute un chapitre au contenu d'un cours", async () => {
    document.cookie = "csrftoken=jeton";
    let corps: string | undefined;
    const cours = { id: 5, formation: { id: 2, nom: "Fondements de la foi", slug: "fondements", theme: "Discipulat" }, resume: "", niveau: "debutant", niveau_label: "Débutant",
      publie: false, ouvert_a_tous: true, seuil_reussite: 70, eglise: null, formateurs: [], inscrits: 0, certifies: 0, chapitres: 0, ressources: 0, droits: { update: true } };
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: resp };
      if (url.endsWith("/academy/gestion/cours/5/chapitres/") && init?.method === "POST") { corps = init.body as string; return { status: 201, body: {} }; }
      if (url.endsWith("/academy/gestion/cours/5/")) return { body: { id: 5, titre: "Fondements de la foi", resume: "", publie: false, seuil_reussite: 70, chapitres: [], evaluation_finale: [], droits: { publier: true } } };
      if (url.includes("/console/academy/cours/")) return { body: { cours: [cours], formations_disponibles: [], droits: { create: true, national: true } } };
      return { status: 404 };
    });
    renderRoutes(routes, "/formations/academy");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Contenu" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(await within(dialog).findByLabelText("Nouveau chapitre"), "Le salut");
    await user.click(within(dialog).getByRole("button", { name: /chapitre/i }));
    await waitFor(() => expect(JSON.parse(corps!)).toEqual({ titre: "Le salut", ordre: 1 }));
  });

  it("kids : valide un contenu proposé", async () => {
    let corps: string | undefined;
    const contenu = { id: 8, titre: "Daniel et les lions", type: "histoire", type_label: "Histoire biblique", tranches: ["6-8"], resume: "", texte: "Daniel priait…", youtube_id: "", audio: null,
      image: null, jeu: "", reference: "Daniel 6", statut: "propose", statut_label: "À valider", auteur: "Awa Koné", valide_par: null, vues: 0 };
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: resp };
      if (url.endsWith("/console/kids/contenus/8/") && init?.method === "POST") { corps = init.body as string; return { body: { ...contenu, statut: "valide" } }; }
      if (url.includes("/console/kids/statistiques/")) return { body: { profils: 3, familles: 2, par_tranche: {}, activites: [] } };
      if (url.includes("/console/kids/contenus/")) return { body: { count: 1, results: [contenu], compteurs: { propose: 1 }, types: [], tranches: [], livres: [], droits: { update: true, manage: true } } };
      return { status: 404 };
    });
    renderRoutes(routes, "/formations/kids");
    const user = userEvent.setup();
    expect(await screen.findByText("Daniel 6")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /valider/i }));
    await waitFor(() => expect(JSON.parse(corps!)).toEqual({ action: "valider" }));
  });

  it("mentorat : attribue un mentor avec un parcours", async () => {
    let corps: string | undefined;
    const pastorale: Session = { ...session, permissions: { ...session.permissions, "pastorale.view": [3], "pastorale.manage": [3] } };
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: pastorale };
      if (url.endsWith("/console/mentorat/demandes/4/") && init?.method === "POST") { corps = init.body as string; return { status: 201, body: { statut: "affectee" } }; }
      if (url.includes("/console/mentorat/demandes/")) return { body: [{ id: 4, demandeur: "Jean Yao", type: "bapteme", type_label: "Préparation au baptême", message: "Je souhaite être baptisé.", statut_label: "En attente", eglise: { id: 3, name: "ABMCI Cocody" }, le: "2026-11-27T08:00:00Z", mentor_souhaite: null, droits: { manage: true } }] };
      if (url.includes("/console/mentorat/mentors/")) return { body: [{ id: 2, nom: "Paul Kouassi", email: "", domaines: ["bapteme"], presentation: "", eglise: "ABMCI Cocody", statut: "valide", statut_label: "Validé", capacite: 3, disponible: true, actifs: 1, droits: { manage: true } }] };
      if (url.includes("/console/mentorat/modeles/")) return { body: { modeles: [{ id: 1, type: "bapteme", type_label: "Préparation au baptême", titre: "Préparation au baptême", etapes: [{ titre: "Témoignage", description: "" }], actif: true, eglise: null, cours_academy: null }], types: [], cours: [] } };
      return { status: 404 };
    });
    renderRoutes(routes, "/pastorale/mentorat");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Jean Yao/ }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(await within(dialog).findByLabelText("Mentor"), "2");
    await user.selectOptions(within(dialog).getByLabelText(/Parcours/), "1");
    await user.click(within(dialog).getByRole("button", { name: "Attribuer" }));
    await waitFor(() => expect(JSON.parse(corps!)).toMatchObject({ action: "affecter", mentor: 2, modele: 1 }));
  });
});

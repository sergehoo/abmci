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
});

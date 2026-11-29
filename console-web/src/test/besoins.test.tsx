import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import { mockApi, renderRoutes, session } from "./utils";

const ligne = {
  id: 7, titre: "Hospitalisation de ma mère", categorie: "Maladie / Visite / Soutien", gravite: "HIGH",
  gravite_label: "Élevée", statut: "OPEN", statut_label: "Ouvert", eglise: "ABMCI Cathédrale",
  auteur: { id: 3, name: "Awa Koné", eglise: "ABMCI Cathédrale" }, assigne: null, echeance: "2026-11-20",
  en_retard: true, date: "2026-11-18T09:00:00Z", resolu_le: null,
};

describe("signalements de besoins (ex-ancienne interface)", () => {
  it("liste, compteurs et traitement d'un signalement", async () => {
    const patches: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: session };
      if (url.includes("/console/besoins/7/")) {
        if (init?.method === "PATCH") patches.push(JSON.parse(String(init.body)));
        return { body: { ...ligne, description: "Elle est à la clinique depuis lundi.", notes: "", droits: { traiter: true }, historique: [] } };
      }
      if (url.includes("/console/besoins/")) {
        return { body: { count: 1, page: 1, pages: 1, page_size: 25, results: [ligne],
          compteurs: { ouverts: 26, en_retard: 4, critiques: 1, non_assignes: 9 },
          statuts: [{ id: "OPEN", name: "Ouvert" }], gravites: [{ id: "HIGH", name: "Élevée" }], categories: [] } };
      }
      return { status: 404 };
    });
    renderRoutes(routes, "/pastorale/besoins");
    expect(await screen.findByRole("heading", { name: /Signalements de besoins/ })).toBeInTheDocument();
    expect(await screen.findByText("26")).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(await screen.findByText("Hospitalisation de ma mère"));
    expect(await screen.findByText("Elle est à la clinique depuis lundi.")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Ajouter un commentaire"), "Visite prévue jeudi");
    await user.click(screen.getByRole("button", { name: "Commenter" }));
    expect(patches).toContainEqual({ commentaire: "Visite prévue jeudi" });
  });
});

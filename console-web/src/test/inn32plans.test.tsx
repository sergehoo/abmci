import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { PlanLecture, Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const admin: Session = {
  ...session,
  permissions: { ...session.permissions, "mediatheque.view": "all" as never, "mediatheque.update": "all" as never, "mediatheque.create": "all" as never, "pastorale.view": "all" as never, "pastorale.manage": "all" as never },
};
const jour = { numero: 1, titre: "Le Notre Père", libelle: "Matthieu 6:5-15", lectures: [{ livre: "Matthieu", code: "MAT", debut: 6, fin: 6, verset_debut: 5, verset_fin: 15 }], meditation: "", priere: "", question: "", application: "" };
const plan = (p: Partial<PlanLecture> = {}): PlanLecture => ({
  id: 7, slug: "apprendre-a-prier", titre: "Apprendre à prier", description: "", version: "LSG", publie: true, eglise: null, jours: 21, inscrits: 4,
  categorie: "thematique", theme: "Prière", public: "tous", modele: "priere", publication_le: null, campagne: false, campagne_debut: null,
  statut_pastoral: "aucun", statut_pastoral_label: "Lectures seules (aucun enseignement)", soumis_par: null, valide_par: null, valide_le: null,
  droits: { update: true, delete: true, valider: false }, programme: [jour], ...p,
});

describe("INN-32 — plans de lecture : rédaction et validation pastorale", () => {
  it("rédige un enseignement puis le soumet à la validation", async () => {
    const corps: Record<string, unknown>[] = [];
    let etat = plan();
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: admin };
      if (url.endsWith("/console/spiritualite/plans/7/jours/1/") && init?.method === "PATCH") {
        corps.push(JSON.parse(init.body as string));
        etat = plan({ statut_pastoral: "brouillon", statut_pastoral_label: "Enseignements en rédaction", programme: [{ ...jour, meditation: "Prier en secret." }] });
        return { body: {} };
      }
      if (url.endsWith("/console/spiritualite/plans/7/pastoral/")) {
        corps.push(JSON.parse(init!.body as string));
        etat = plan({ statut_pastoral: "en_validation", statut_pastoral_label: "En validation pastorale", soumis_par: "Awa" });
        return { body: etat };
      }
      if (url.endsWith("/console/spiritualite/plans/7/statistiques/")) return { body: { inscrits: 4, actifs_7_jours: 2, termines: 1, groupes: 1, messages: 3, lectures_par_jour: [] } };
      if (url.endsWith("/console/spiritualite/plans/7/")) return { body: etat };
      if (url.includes("/console/spiritualite/plans/")) return { body: { count: 1, results: [plan()], droits: { national: true, create: true } } };
      return { status: 404 };
    });
    renderRoutes(routes, "/mediatheque/plans");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /^apprendre à prier/i }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("Terminés")).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("Méditation du jour 1"), "Prier en secret.");
    await user.click(within(dialog).getByRole("button", { name: /enregistrer le jour 1/i }));
    await waitFor(() => expect(corps[0]).toMatchObject({ meditation: "Prier en secret." }));
    await user.click(await within(dialog).findByRole("button", { name: /soumettre à la validation/i }));
    await waitFor(() => expect(corps[1]).toEqual({ action: "soumettre" }));
  });

  it("le responsable pastoral relit et valide", async () => {
    let action: unknown;
    const soumis = plan({ statut_pastoral: "en_validation", statut_pastoral_label: "En validation pastorale", soumis_par: "Awa",
      droits: { update: false, delete: false, valider: true }, programme: [{ ...jour, meditation: "Prier en secret.", priere: "Notre Père…" }] });
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: admin };
      if (url.endsWith("/console/spiritualite/plans/validation/")) return { body: [soumis] };
      if (url.endsWith("/console/spiritualite/plans/7/pastoral/") && init?.method === "POST") { action = JSON.parse(init.body as string); return { body: soumis }; }
      if (url.endsWith("/console/spiritualite/plans/7/pastoral/")) return { body: soumis };
      return { status: 404 };
    });
    renderRoutes(routes, "/pastorale/plans-lecture");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /^apprendre à prier/i }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("Notre Père…")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: /^valider$/i }));
    await waitFor(() => expect(action).toEqual({ action: "valider" }));
  });
});

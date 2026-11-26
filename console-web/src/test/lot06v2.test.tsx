import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { EvenementDetail, Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const admin: Session = {
  ...session,
  permissions: { ...session.permissions, "mediatheque.view": "all" as never, "mediatheque.create": "all" as never, "evenements.view": [3], "evenements.update": [3] },
};

describe("Lot 06 v2 — plans de lecture et programme", () => {
  it("crée un plan à partir de livres de la Bible", async () => {
    let corps: string | undefined;
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: admin };
      if (url.includes("/console/spiritualite/bible/")) return { body: { versions: ["LSG"], version: "LSG", livres: [{ livre: "Matthieu", chapitres: 28 }, { livre: "Marc", chapitres: 16 }] } };
      if (url.endsWith("/console/spiritualite/plans/") && init?.method === "POST") { corps = init.body as string; return { status: 201, body: {} }; }
      if (url.includes("/console/spiritualite/plans/")) return { body: { count: 0, results: [], droits: { national: true, create: true } } };
      return { status: 404 };
    });
    renderRoutes(routes, "/mediatheque/plans");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /nouveau plan/i }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/titre/i), "Les Évangiles");
    await user.click(await within(dialog).findByLabelText(/Matthieu/));
    await user.click(within(dialog).getByLabelText(/Marc/));
    await user.selectOptions(within(dialog).getByLabelText(/chapitres par jour/i), "2");
    await user.click(within(dialog).getByRole("button", { name: /créer \(22 jours\)/i }));
    await waitFor(() => expect(JSON.parse(corps!)).toEqual({ titre: "Les Évangiles", description: "", eglise: null, version: "LSG", livres: ["Matthieu", "Marc"], chapitres_par_jour: 2, publie: false }));
  });

  it("ajoute une séquence au programme d'un événement", async () => {
    let corps: string | undefined;
    const ev: EvenementDetail = {
      id: 5, code: "EV1", titre: "Conférence", lieu: "Temple", eglise: { id: 3, name: "ABMCI Cocody" }, type: null,
      date_debut: "2026-12-06T09:00:00Z", date_fin: "2026-12-06T12:00:00Z", is_recurrent: false, serie: false, public: true, participants: 0, presents: 0,
      description: "", recurrence_rule: null, end_recurrence: null, parent: null, occurrences: null, qr_code: null, banner: null, droits: { update: true, delete: false },
    };
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: admin };
      if (url.endsWith("/console/evenements/5/programme/") && init?.method === "POST") {
        corps = init.body as string;
        return { status: 201, body: [{ id: 1, debut: "2026-12-06T09:00:00Z", fin: null, titre: "Louange", intervenant: "Chorale Béthel", fonction: "", description: "", lieu: "Nef" }] };
      }
      if (url.endsWith("/console/evenements/5/programme/")) return { body: [] };
      if (url.includes("/console/evenements/5/participants/")) return { body: { count: 0, page: 1, pages: 1, page_size: 25, results: [] } };
      if (url.endsWith("/console/evenements/5/")) return { body: ev };
      return { status: 404 };
    });
    renderRoutes(routes, "/evenements/5");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Heure de début"), "2026-12-06T09:00");
    await user.type(screen.getByLabelText("Séquence"), "Louange");
    await user.type(screen.getByLabelText("Intervenant"), "Chorale Béthel");
    await user.type(screen.getByLabelText("Salle"), "Nef");
    await user.click(screen.getByRole("button", { name: "Ajouter" }));
    await waitFor(() => expect(JSON.parse(corps!)).toMatchObject({ titre: "Louange", intervenant: "Chorale Béthel", lieu: "Nef" }));
    expect(await screen.findByText("Chorale Béthel · Nef")).toBeInTheDocument();
  });
});

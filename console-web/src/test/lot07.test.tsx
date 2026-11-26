import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { DemandeAideDetail, Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const resp: Session = {
  ...session,
  permissions: { ...session.permissions, "solidarite.view": [3], "solidarite.update": [3], "solidarite.manage": [3], "finances.view": [3], "finances.create": [3] },
};

describe("Lot 07 — solidarité et campagnes", () => {
  it("accorde une aide depuis le dossier", async () => {
    let corps: string | undefined;
    const d: DemandeAideDetail = {
      id: 4, numero: "SOL-2026-00004", beneficiaire: { id: 9, nom: "Jean Yao" }, type: "scolaire", type_label: "Aide scolaire",
      statut: "instruction", statut_label: "En instruction", urgence: true, eglise: { id: 3, name: "ABMCI Cocody" }, instructeur: "Awa Koné",
      created_at: "2026-11-26T10:00:00Z", situation: "Trois enfants sans fournitures", personnes_foyer: 5, montant_demande: 60000, avis: "",
      aide_accordee: "", montant_accorde: null, message: "", consentement_temoignage: false, decide_par: null, decide_le: null, total_remis: 0,
      telephone: "", etapes: [], attributions: [], droits: { update: true, manage: true },
    };
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: resp };
      if (url.endsWith("/console/solidarite/demandes/4/") && init?.method === "POST") { corps = init.body as string; return { body: { ...d, statut: "validee", statut_label: "Accordée" } }; }
      if (url.endsWith("/console/solidarite/demandes/4/")) return { body: d };
      if (url.includes("/console/solidarite/statistiques/")) return { body: { par_statut: { instruction: 1 }, par_type: [], montant_accorde: 0, montant_remis: 0, remises: 0, foyers_aides: 0 } };
      if (url.includes("/console/solidarite/demandes/")) { const { situation: _s, ...l } = d; return { body: { count: 1, page: 1, pages: 1, results: [l], a_instruire: 0 } }; }
      return { status: 404 };
    });
    renderRoutes(routes, "/solidarite");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /SOL-2026-00004/ }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Trois enfants sans fournitures")).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("Aide (nature)"), "Kits scolaires x3");
    await user.type(within(dialog).getByLabelText("Montant"), "45000");
    await user.click(within(dialog).getByRole("button", { name: "Accorder" }));
    await waitFor(() => expect(JSON.parse(corps!)).toMatchObject({ action: "valider", aide_accordee: "Kits scolaires x3", montant: 45000 }));
  });

  it("crée une campagne (multipart)", async () => {
    let envoi: FormData | undefined;
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: resp };
      if (url.endsWith("/console/financement/campagnes/") && init?.method === "POST") { envoi = init.body as FormData; return { status: 201, body: {} }; }
      if (url.includes("/console/financement/campagnes/")) return { body: { count: 0, results: [], droits: { create: true, national: false } } };
      return { status: 404 };
    });
    renderRoutes(routes, "/finances/campagnes");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /nouvelle campagne/i }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/titre/i), "Puits du village");
    await user.type(within(dialog).getByLabelText(/objectif/i), "500000");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(envoi?.get("titre")).toBe("Puits du village"));
    expect(envoi!.get("objectif")).toBe("500000");
    expect(envoi!.get("eglise")).toBe("3");
  });
});

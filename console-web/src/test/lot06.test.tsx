import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { RendezVousDetail, Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const pasteur: Session = { ...session, permissions: { ...session.permissions, "pastorale.view": [3], "pastorale.update": [3], "pastorale.create": [3] } };
const media: Session = { ...session, permissions: { ...session.permissions, "mediatheque.view": "all" as never, "mediatheque.create": "all" as never } };

describe("Lot 06 — rendez-vous pastoral et médiathèque", () => {
  it("confirme une demande de rendez-vous avec date, durée et lien de visio", async () => {
    let corps: string | undefined;
    const detail: RendezVousDetail = {
      id: 8, statut: "demande", statut_label: "Demandé", motif: "deuil", motif_label: "Deuil ou épreuve", mode: "visio", mode_label: "En visio",
      debut: null, fin: null, quand: "date à convenir", demandeur: "Awa Koné", pasteur: null, eglise: { id: 3, nom: "ABMCI Cocody" },
      created_at: "2026-11-26T10:00:00Z", message: "Mon père est décédé", telephone: "", lien_visio: "", lieu: "", note_pasteur: "", droits: { update: true },
    };
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: pasteur };
      if (url.endsWith("/console/pastorale/rendez-vous/8/") && init?.method === "POST") {
        corps = init.body as string;
        return { body: { ...detail, statut: "confirme", statut_label: "Confirmé" } };
      }
      if (url.endsWith("/console/pastorale/rendez-vous/8/")) return { body: detail };
      if (url.includes("/console/pastorale/rendez-vous/")) {
        const { droits: _d, message: _m, telephone: _t, lien_visio: _l, lieu: _li, note_pasteur: _n, motif: _mo, fin: _f, ...ligne } = detail;
        return { body: { count: 1, page: 1, pages: 1, results: [{ ...ligne, eglise: { id: 3, name: "ABMCI Cocody" } }], demandes: 1 } };
      }
      return { status: 404 };
    });
    renderRoutes(routes, "/pastorale/rendez-vous");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /deuil ou épreuve/i }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Mon père est décédé")).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("Date et heure"), "2026-12-01T10:00");
    await user.selectOptions(within(dialog).getByLabelText("Durée"), "60");
    await user.type(within(dialog).getByLabelText(/lien de visio/i), "https://meet.example.org/abc");
    await user.click(within(dialog).getByRole("button", { name: "Confirmer" }));
    await waitFor(() => {
      const b = JSON.parse(corps!);
      expect(b.action).toBe("confirmer");
      expect(b.mode).toBe("visio");
      expect(b.lien_visio).toBe("https://meet.example.org/abc");
      expect(new Date(b.fin).getTime() - new Date(b.debut).getTime()).toBe(60 * 60_000);
    });
  });

  it("ajoute une vidéo YouTube à la médiathèque (multipart)", async () => {
    let envoi: FormData | undefined;
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: media };
      if (url.endsWith("/console/mediatheque/") && init?.method === "POST") {
        envoi = init.body as FormData;
        return { status: 201, body: {} };
      }
      if (url.includes("/console/mediatheque/")) return { body: { count: 0, page: 1, pages: 1, page_size: 25, results: [], series: [{ id: 2, titre: "Les fondements" }], droits: { national: true, create: true } } };
      return { status: 404 };
    });
    renderRoutes(routes, "/mediatheque");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /nouveau contenu/i }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/titre/i), "Culte du dimanche");
    await user.type(within(dialog).getByLabelText(/vidéo youtube/i), "https://youtu.be/abcDEF12345");
    await user.selectOptions(within(dialog).getByLabelText("Série"), "2");
    await user.click(within(dialog).getByRole("switch", { name: "Publier" }));
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(envoi?.get("titre")).toBe("Culte du dimanche"));
    expect(envoi!.get("youtube_id")).toBe("https://youtu.be/abcDEF12345");
    expect(envoi!.get("serie")).toBe("2");
    expect(envoi!.get("publie")).toBe("true");
    expect(envoi!.get("eglise")).toBe("");
  });
});

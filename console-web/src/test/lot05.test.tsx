import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import { versSlug } from "@/features/communication/PagesPortailPage";
import type { PagesPortail, Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const communication: Session = { ...session, permissions: { ...session.permissions, "communication.view": "all" as never, "communication.create": "all" as never } };

describe("Lot 05 — portail public", () => {
  it("crée une page « Découvrir » avec une adresse dérivée du titre", async () => {
    let corps: string | undefined;
    const liste: PagesPortail = { pages: [], portail_ouvert: false, droits: { create: true, update: true, delete: false } };
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: communication };
      if (url.endsWith("/console/portail/pages/") && init?.method === "POST") {
        corps = init.body as string;
        return { status: 201, body: {} };
      }
      if (url.endsWith("/console/portail/pages/")) return { body: liste };
      return { status: 404 };
    });
    renderRoutes(routes, "/communication/pages");
    const user = userEvent.setup();
    expect(await screen.findByText(/n'est pas encore ouvert/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /nouvelle page/i }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/titre/i), "Nos convictions");
    expect(within(dialog).getByLabelText(/adresse/i)).toHaveValue("nos-convictions");
    await user.type(within(dialog).getByLabelText(/contenu/i), "## Foi{enter}{enter}Texte");
    await user.click(within(dialog).getByRole("switch", { name: /publier/i }));
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() =>
      expect(JSON.parse(corps!)).toEqual({ slug: "nos-convictions", titre: "Nos convictions", resume: "", contenu: "## Foi\n\nTexte", publiee: true, ordre: 0 }),
    );
    expect(versSlug("Œuvres sociales & Évangélisation")).toBe("oeuvres-sociales-evangelisation");
  });

  it("paramètres du portail : enregistre la chaîne YouTube et affiche l'erreur de format", async () => {
    let corps: string | undefined;
    const p = { youtube_chaine: "", lien_youtube: "", lien_facebook: "", email_contact: "", telephone_contact: "", adresse: "", updated_at: "2026-11-26T10:00:00Z", modifiable: true };
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: communication };
      if (url.endsWith("/console/portail/parametres/") && init?.method === "PATCH") {
        corps = init.body as string;
        return { status: 400, body: { youtube_chaine: ["Identifiant de chaîne attendu (24 caractères commençant par « UC »)."] } };
      }
      if (url.endsWith("/console/portail/parametres/")) return { body: p };
      return { status: 404 };
    });
    renderRoutes(routes, "/communication/parametres");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText(/identifiant de la chaîne/i), "UCabc");
    await user.click(screen.getByRole("button", { name: /enregistrer/i }));
    expect(await screen.findByText(/24 caractères commençant/)).toBeInTheDocument();
    expect(JSON.parse(corps!).youtube_chaine).toBe("UCabc");
  });
});

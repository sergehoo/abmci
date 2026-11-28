import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { SalonPriere, Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const admin: Session = { ...session, permissions: { ...session.permissions, "evenements.view": "all" as never, "evenements.create": "all" as never, "evenements.update": "all" as never } };
const salon: SalonPriere = {
  id: 61, serie: "s", titre: "Prière nationale", sujets: "", debut: "2026-12-01T19:00:00Z", duree_minutes: 60, lien_audio: "", visibilite: "tous",
  eglise: null, annule: false, moderateurs: [], inscrits: 12, mode: "integre", statut: "en_direct", annonce: true, video: false, capacite: 100,
  organisateur: "Test Staff", connectes: 8, droits: { update: true, delete: true },
};

describe("INN-12 — supervision des salons (console)", () => {
  it("programme une salle intégrée annoncée, statistiques, journal et fin de séance", async () => {
    const corps: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: admin };
      if (url.includes("/console/spiritualite/salons/statistiques/")) return { body: { salons: 4, integres: 3, en_direct: 1, annules: 0, participants_uniques: 25, presence_moyenne_minutes: 41.5, heures_de_priere: 17.3, salle_integree_configuree: true } };
      if (url.includes("/console/spiritualite/salons/61/journal/")) return { body: [{ type: "bible_confier", acteur: "Test Staff", cible: "Grâce Kouadio", date: "2026-11-28T16:40:00Z" }] };
      if (url.endsWith("/console/spiritualite/salons/61/") && init?.method === "PATCH") { corps.push(JSON.parse(init.body as string)); return { body: salon }; }
      if (url.endsWith("/console/spiritualite/salons/") && init?.method === "POST") { corps.push(JSON.parse(init.body as string)); return { status: 201, body: { crees: 1 } }; }
      if (url.includes("/console/spiritualite/salons/")) return { body: { count: 1, results: [salon] } };
      return { status: 404 };
    });
    renderRoutes(routes, "/evenements/salons");
    const user = userEvent.setup();
    expect(await screen.findByText("Heures de prière")).toBeInTheDocument();
    expect(screen.getByText("17.3")).toBeInTheDocument();
    expect(screen.getByText(/8 connecté\(s\)/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /terminer pour tous/i }));
    expect(corps).toHaveLength(0); // confirmation obligatoire avant de couper la séance
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Terminer" }));
    await waitFor(() => expect(corps[0]).toEqual({ terminer: true }));
    await user.click(screen.getByRole("button", { name: "Journal de Prière nationale" }));
    expect(await within(await screen.findByRole("dialog")).findByText(/bible confier · Test Staff → Grâce Kouadio/)).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: /programmer/i }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/titre/i), "Veillée nationale");
    await user.type(within(dialog).getByLabelText(/début/i), "2026-12-05T20:00");
    await user.click(within(dialog).getByLabelText(/annoncer à toute la portée/i));
    await user.click(within(dialog).getByRole("button", { name: "Programmer" }));
    await waitFor(() => expect(corps.at(-1)).toMatchObject({ titre: "Veillée nationale", mode: "integre", annonce: true, lien_audio: "" }));
  });
});

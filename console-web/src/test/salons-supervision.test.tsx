import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { routes } from "@/app/routes";
import { mockApi, renderRoutes, session } from "./utils";

const base = {
  serie: "s", sujets: "", duree_minutes: 60, lien_audio: "", eglise: { id: 1, name: "Cocody" }, annule: false, moderateurs: [],
  mode: "integre", annonce: false, video: false, capacite: 100, droits: { update: true, delete: false },
};
const direct = {
  ...base, id: 1, titre: "Crie de Victoire", debut: "2026-11-29T14:40:00Z", visibilite: "tous", statut: "en_direct", inscrits: 18,
  organisateur: "Poldo Kouassi", connectes: 2, acces: { rejoindre: true, animateur: false, url: "/portail/espace/salons/1" },
  demarre_le: "2026-11-29T14:41:00Z", fin: "2026-11-29T15:40:00Z", duree_secondes: 1380, temps_reel: true, participants_masques: false,
  micros_ouverts: 1, mains_levees: 1, qualite: "poor",
  participants: [
    { nom: "Poldo Kouassi", role: "organisateur", micro: "ouvert", main_levee: false, qualite: "excellent", depuis: null },
    { nom: "Bintou Traoré", role: "participant", micro: "coupe", main_levee: true, qualite: "poor", depuis: null },
  ],
  incidents: [{ type: "moderation_couper_micro", acteur: "Poldo Kouassi", cible: "Jean", date: "2026-11-29T14:50:00Z" }],
};
const prive = {
  ...direct, id: 2, titre: "Cellule de prière", visibilite: "prive", organisateur: "Awa", participants: [], participants_masques: true,
  acces: { rejoindre: false, animateur: false, url: null }, incidents: [],
};
const programme = {
  ...base, id: 3, titre: "Veillée", debut: "2099-01-01T20:00:00Z", visibilite: "tous", statut: "programme", inscrits: 4, organisateur: "Moi",
  connectes: 0, acces: { rejoindre: true, animateur: true, url: "/portail/espace/salons/3" },
};

describe("salons de prière : supervision et entrée depuis la console", () => {
  it("supervision en direct, privé sans entrée ni noms, rejoindre et démarrer", async () => {
    const patches: unknown[] = [];
    const ouvert = vi.spyOn(window, "open").mockImplementation(() => ({ opener: null, location: { href: "" }, close() {} }) as unknown as Window);
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: session };
      if (url.includes("/salons/direct/")) return { body: { salons: [direct, prive], maintenant: "2026-11-29T15:04:00Z" } };
      if (url.includes("/salons/statistiques/")) return { body: { salons: 3, integres: 3, en_direct: 2, annules: 0, participants_uniques: 9, presence_moyenne_minutes: 20, heures_de_priere: 4, salle_integree_configuree: true } };
      if (url.includes("/console/spiritualite/salons/3/") && init?.method === "PATCH") {
        patches.push(JSON.parse(String(init.body)));
        return { body: programme };
      }
      if (url.includes("/console/spiritualite/salons/")) return { body: { count: 2, results: [direct, programme] } };
      return { status: 404 };
    });
    renderRoutes(routes, "/evenements/salons");
    const panneau = (await screen.findByText("Supervision en direct")).closest("div")!.parentElement!;
    expect(within(panneau).getByText("Crie de Victoire")).toBeInTheDocument();
    expect(within(panneau).getByText("Cellule de prière")).toBeInTheDocument();
    expect(within(panneau).getAllByRole("button", { name: /Rejoindre/ })).toHaveLength(1); // jamais d'entrée dans le privé
    const user = userEvent.setup();
    await user.click(within(panneau).getAllByRole("button", { name: /Superviser/ })[0]);
    expect(await screen.findByText("Bintou Traoré")).toBeInTheDocument();
    expect(screen.getByLabelText("main levée")).toBeInTheDocument();
    expect(screen.getByText(/couper micro/)).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await user.click(within(panneau).getAllByRole("button", { name: /Superviser/ })[1]);
    expect(await screen.findByText(/seuls les chiffres agrégés/)).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await user.click(within(panneau).getByRole("button", { name: /Rejoindre/ }));
    expect(ouvert).toHaveBeenCalledWith("/portail/espace/salons/1", "_blank", "noopener");
    await user.click(await screen.findByRole("button", { name: /Démarrer/ }));
    expect(patches).toContainEqual({ demarrer: true });
    ouvert.mockRestore();
  });
});

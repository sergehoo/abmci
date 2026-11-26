import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { Membre } from "@/lib/types";
import { mockApi, renderRoutes } from "./utils";

const membre: Membre = {
  id: 7, prenom: "Awa", nom: "Koné", email: "awa@ex.ci", eglise: { id: 3, nom: "ABMCI Cocody" },
  espaces: { fil: false, prieres: false, messagerie: false, dons: true, entraide: true, parcours: true, journal: true, salons_priere: true },
};
type Appel = { url: string; init?: RequestInit };

function connecte(reponses: Record<string, unknown>, appels: Appel[] = []) {
  document.cookie = "csrftoken=jeton";
  return mockApi((url, init) => {
    appels.push({ url, init });
    if (url.endsWith("/portail/session/")) return { body: { membre } };
    const methode = init?.method ?? "GET";
    for (const [cle, body] of Object.entries(reponses)) {
      const [verbe, fin] = cle.includes(" ") ? cle.split(" ") : ["GET", cle];
      if (verbe === methode && url.includes(fin)) return { status: methode === "POST" ? 201 : 200, body };
    }
    return undefined;
  });
}

const jour = { numero: 2, libelle: "Matthieu 2", lectures: [{ livre: "Matthieu", debut: 2, fin: 2 }], meditation: "Les mages cherchent Jésus.", lu: false };

describe("Lot 06 v2 — portail", () => {
  it("parcours : lecture du jour avec lien vers la Bible, marquée comme lue", async () => {
    const appels: Appel[] = [];
    connecte({
      "/portail/parcours/plans/evangiles/jours/2/lu/": {},
      "/portail/parcours/plans/": [{ slug: "evangiles", titre: "Les Évangiles", description: "", version: "LSG", jours: 3, eglise: null, inscrit: true }],
      "/portail/parcours/": [{ plan: { slug: "evangiles", titre: "Les Évangiles", version: "LSG" }, debut: "2026-11-25", heure_rappel: "06:30", total: 3, lus: 1, termine: false, jour_calendrier: 2, prochain_a_lire: 2, retard: 1, du_jour: jour, jours_lus: [1] }],
    }, appels);
    renderRoutes(routes, "/espace/parcours");
    const user = userEvent.setup();
    expect(await screen.findByRole("link", { name: "Matthieu 2" })).toHaveAttribute("href", "/bible/LSG/Matthieu/2");
    expect(screen.getByText("1 jour(s) de retard")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: /les évangiles/i })).toHaveAttribute("aria-valuenow", "1");
    await user.click(screen.getByRole("button", { name: /marquer comme lu/i }));
    await waitFor(() => expect(appels.some((a) => a.init?.method === "POST" && a.url.endsWith("/portail/parcours/plans/evangiles/jours/2/lu/"))).toBe(true));
  });

  it("journal : nouvelle note privée et liens d'export", async () => {
    const appels: Appel[] = [];
    connecte({ "POST /portail/journal/": { id: 1 }, "/portail/journal/?": { count: 0, page: 1, pages: 1, results: [] } }, appels);
    renderRoutes(routes, "/espace/journal");
    const user = userEvent.setup();
    expect(await screen.findByText(/strictement privé/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /texte/i })).toHaveAttribute("href", "/api/v2/portail/journal/export/?export=texte");
    await user.click(screen.getByRole("button", { name: /nouvelle note/i }));
    const form = screen.getByRole("form", { name: /nouvelle note/i });
    await user.type(within(form).getByLabelText(/références/i), "Psaume 23");
    await user.type(within(form).getByLabelText(/méditation/i), "L'Éternel est mon berger");
    await user.click(within(form).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => {
      const envoi = appels.find((a) => a.init?.method === "POST" && a.url.endsWith("/portail/journal/"));
      expect(JSON.parse(envoi!.init!.body as string)).toEqual({ titre: "", texte: "L'Éternel est mon berger", references: "Psaume 23" });
    });
  });

  it("salons : lien affiché seulement quand il est communiqué", async () => {
    const appels: Appel[] = [];
    const base = { titre: "Intercession pour la nation", sujets: "La paix", debut: "2026-12-01T20:00:00Z", fin: "2026-12-01T21:00:00Z", eglise: null, visibilite: "tous", moderateurs: ["Pst Kouadio"], inscrits: 12, en_cours: false, ouverture: "2026-12-01T19:45:00Z" };
    connecte({
      "/portail/salons-priere/": [{ ...base, id: 1, inscrit: false, lien: null }, { ...base, id: 2, titre: "Veillée", inscrit: true, lien: "https://meet.jit.si/veillee" }],
      "POST /inscription/": {},
    }, appels);
    renderRoutes(routes, "/espace/salons");
    const user = userEvent.setup();
    expect(await screen.findByRole("link", { name: /rejoindre le salon/i })).toHaveAttribute("href", "https://meet.jit.si/veillee");
    await user.click(screen.getByRole("button", { name: /je participe/i }));
    await waitFor(() => expect(appels.some((a) => a.init?.method === "POST" && a.url.endsWith("/portail/salons-priere/1/inscription/"))).toBe(true));
  });

  it("événement public : programme avec intervenants", async () => {
    mockApi((url) => url.endsWith("/public/evenements/EV1/")
      ? { body: { code: "EV1", titre: "Conférence", debut: "2026-12-06T09:00:00Z", fin: "2026-12-06T12:00:00Z", lieu: "Temple", eglise: null, type: null, banniere: null, description: "", programme: [{ id: 1, debut: "2026-12-06T09:00:00Z", fin: null, titre: "Louange", intervenant: "Chorale Béthel", fonction: "", description: "", lieu: "Nef" }] } }
      : undefined);
    renderRoutes(routes, "/evenements/EV1");
    const programme = await screen.findByRole("region", { name: "Programme" });
    expect(within(programme).getByText("Louange")).toBeInTheDocument();
    expect(within(programme).getByText("Chorale Béthel · Nef")).toBeInTheDocument();
  });
});

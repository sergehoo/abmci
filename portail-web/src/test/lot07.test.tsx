import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { routes } from "@/app/routes";
import { allerVers } from "@/lib/navigation";
import type { Membre } from "@/lib/types";
import { mockApi, renderRoutes } from "./utils";

vi.mock("@/lib/navigation", async (original) => ({ ...(await original<typeof import("@/lib/navigation")>()), allerVers: vi.fn() }));

const membre: Membre = {
  id: 7, prenom: "Awa", nom: "Koné", email: "awa@ex.ci", eglise: { id: 3, nom: "ABMCI Cocody" },
  espaces: { fil: false, prieres: false, messagerie: false, dons: true, entraide: true, solidarite: true, benevolat: true },
};
type Appel = { url: string; init?: RequestInit };

function api(reponses: Record<string, unknown>, appels: Appel[] = [], connecte = true) {
  document.cookie = "csrftoken=jeton";
  return mockApi((url, init) => {
    appels.push({ url, init });
    if (url.endsWith("/portail/session/")) return { body: { membre: connecte ? membre : null } };
    const methode = init?.method ?? "GET";
    for (const [cle, body] of Object.entries(reponses)) {
      const [verbe, fin] = cle.includes(" ") ? cle.split(" ") : ["GET", cle];
      if (verbe === methode && url.includes(fin)) return { status: methode === "POST" ? 201 : 200, body };
    }
    return undefined;
  });
}

const campagne = {
  slug: "puits", titre: "Puits du village", resume: "De l'eau potable pour 300 familles", objectif: 500000, devise: "XOF", collecte: 150000, dons: 12,
  pourcentage: 30, debut: "2026-11-01", fin: null, active: true, cloturee: false, image: null, eglise: "ABMCI Cocody",
  description: "Forage et pompe.", utilise: 100000, justificatifs: [{ titre: "Achat de la pompe", texte: "", montant_utilise: 100000, fichier: null, date: "2026-11-20T10:00:00Z" }],
};

describe("Lot 07 — portail", () => {
  it("campagne : progression, justificatifs et don via Paystack", async () => {
    const appels: Appel[] = [];
    api({ "POST /campagnes/puits/don/": { reference: "DON-1", authorization_url: "https://checkout.paystack.com/abc" }, "/campagnes/puits/": campagne }, appels);
    renderRoutes(routes, "/campagnes/puits");
    const user = userEvent.setup();
    expect(await screen.findByRole("progressbar", { name: /30 %/ })).toBeInTheDocument();
    expect(screen.getByText("Achat de la pompe — 100 000 F CFA")).toBeInTheDocument();
    await user.type(screen.getByLabelText(/montant/i), "10000");
    await user.click(screen.getByRole("button", { name: /donner avec paystack/i }));
    await waitFor(() => expect(allerVers).toHaveBeenCalledWith("https://checkout.paystack.com/abc"));
    const envoi = appels.find((a) => a.init?.method === "POST");
    expect(JSON.parse(envoi!.init!.body as string)).toEqual({ montant: 10000, anonyme: false });
  });

  it("campagne : visiteur invité à se connecter pour donner", async () => {
    api({ "/campagnes/puits/": campagne }, [], false);
    renderRoutes(routes, "/campagnes/puits");
    expect(await screen.findByRole("link", { name: /se connecter pour donner/i })).toHaveAttribute("href", "/connexion?suite=%2Fcampagnes%2Fpuits");
  });

  it("solidarité : demande d'aide confidentielle", async () => {
    const appels: Appel[] = [];
    api({ "POST /portail/solidarite/demandes/": {}, "/portail/solidarite/demandes/": { types: [{ id: "scolaire", nom: "Aide scolaire" }], demandes: [] } }, appels);
    renderRoutes(routes, "/espace/solidarite");
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Besoin"), "scolaire");
    await user.type(screen.getByLabelText("Personnes au foyer"), "5");
    await user.type(screen.getByLabelText("Votre situation"), "Trois enfants sans fournitures");
    await user.click(screen.getByLabelText(/urgent/i));
    await user.click(screen.getByRole("button", { name: /déposer ma demande/i }));
    await waitFor(() => {
      const envoi = appels.find((a) => a.init?.method === "POST");
      expect(JSON.parse(envoi!.init!.body as string)).toEqual({ type: "scolaire", situation: "Trois enfants sans fournitures", personnes_foyer: 5, montant_demande: null, urgence: true, consentement_temoignage: false });
    });
  });

  it("bénévolat : s'engager sur une mission", async () => {
    const appels: Appel[] = [];
    api({
      "/portail/benevolat/missions/": [{ id: 2, titre: "Accueil du culte", type: "accueil", type_label: "Accueil", description: "", competences: "", lieu: "Temple", debut: "2026-12-06T08:00:00Z", fin: "2026-12-06T11:00:00Z", places: 4, places_restantes: 2, eglise: "ABMCI Cocody", responsable: null, mon_statut: null, mon_statut_label: null }],
      "/portail/benevolat/profil/": { competences: "", disponibilites: [], creneaux: "", accepte_sollicitations: true, updated_at: null },
      "POST /engagement/": {},
    }, appels);
    renderRoutes(routes, "/espace/benevolat");
    const user = userEvent.setup();
    const carte = (await screen.findByText("Accueil du culte")).closest("section")!;
    expect(within(carte).getByText(/2 place\(s\) restante/)).toBeInTheDocument();
    await user.click(within(carte).getByRole("button", { name: /je m'engage/i }));
    await waitFor(() => expect(appels.some((a) => a.init?.method === "POST" && a.url.endsWith("/portail/benevolat/missions/2/engagement/"))).toBe(true));
  });
});

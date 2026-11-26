import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { FideleFiche, FideleLigne, Referentiels, Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const gestion: Session = {
  ...session,
  permissions: { ...session.permissions, "fideles.create": [3], "fideles.update": [3], "fideles.delete": [3], "fideles.export": [3] },
};
const ref: Referentiels = {
  eglises_perimetre: [{ id: 3, name: "ABMCI Cocody" }],
  eglises: [{ id: 3, name: "ABMCI Cocody" }, { id: 4, name: "ABMCI Yopougon" }],
  departements: [{ id: 1, name: "Communication" }],
  fonctions: [],
  types_membre: [],
  sexes: [{ id: "Homme", name: "Homme" }, { id: "Femme", name: "Femme" }],
  situations: [],
  baptemes: [],
  statuts: [{ id: "membre", name: "Membre actif" }],
  membres: [{ id: 0, name: "Visiteur / sympathisant" }, { id: 1, name: "Membre actif" }],
};
const ligne: FideleLigne = {
  id: 7, nom: "Jean Yao", email: "jean@example.com", phone: "+2250707070707", sexe: "Homme",
  eglise: { id: 3, name: "ABMCI Cocody" }, departement: null, fonction: null, statut: "Membre actif",
  date_entree: null, created_at: "2026-11-01T10:00:00Z", photo: null, supprime: false,
};
const fiche: FideleFiche = {
  ...ligne, first_name: "Jean", last_name: "Yao", qlook_id: "QL1AB", birthdate: "1990-05-02", age: 36,
  situation_matrimoniale: null, signe: null, nbr_enfants: null, contry: null, nationalite: null, eglise_origine: null,
  date_bapteme: null, type_bapteme: null, lieu_bapteme: null, profession: "Comptable", entreprise: null, type_membre: null,
  membre: 1, conjoint: null, pere: null, mere: null, roles: [], transferts: [],
  droits: { update: true, delete: true, transfer: true }, derniere_connexion: null,
  alliance_id: { numero: "ALC-000000007", statut: "actif", version: 1 },
};
const page = (results: FideleLigne[]) => ({ count: results.length, page: 1, pages: 1, page_size: 25, results });

describe("Fidèles", () => {
  it("liste serveur : recherche, tri, export filtré et ouverture de la fiche", async () => {
    const urls: string[] = [];
    mockApi((url) => {
      urls.push(url);
      if (url.endsWith("/console/session/")) return { body: gestion };
      if (url.endsWith("/console/referentiels/")) return { body: ref };
      if (url.includes("/console/fideles/?")) return { body: page([ligne]) };
      if (url.endsWith("/console/fideles/7/")) return { body: fiche };
      return { status: 404 };
    });
    renderRoutes(routes, "/fideles");
    const user = userEvent.setup();
    expect(await screen.findByText("Jean Yao")).toBeInTheDocument();
    expect(urls.some((u) => u.includes("ordering=nom"))).toBe(true);

    await user.type(screen.getByLabelText("Rechercher un fidèle"), "yao");
    await waitFor(() => expect(urls.some((u) => u.includes("q=yao"))).toBe(true));
    expect(screen.getByRole("link", { name: /exporter/i }).getAttribute("href")).toContain("q=yao");

    await user.click(screen.getByRole("button", { name: /^nom/i }));
    await waitFor(() => expect(urls.some((u) => u.includes("ordering=-nom"))).toBe(true));

    await user.click(screen.getByRole("row", { name: /ouvrir la fiche de jean yao/i }));
    expect(await screen.findByRole("heading", { name: "Jean Yao" })).toBeInTheDocument();
    expect(screen.getByText("Comptable")).toBeInTheDocument();
  });

  it("sans droit de création ni d'export, les boutons sont absents", async () => {
    mockApi((url) => {
      if (url.endsWith("/console/session/")) return { body: session };
      if (url.endsWith("/console/referentiels/")) return { body: ref };
      if (url.includes("/console/fideles/?")) return { body: page([]) };
      return { status: 404 };
    });
    renderRoutes(routes, "/fideles");
    expect(await screen.findByText("Aucun fidèle dans votre périmètre")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /ajouter/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /exporter/i })).not.toBeInTheDocument();
  });

  it("retrait vers la corbeille après confirmation", async () => {
    const appels: string[] = [];
    mockApi((url, init) => {
      appels.push(`${init?.method ?? "GET"} ${url}`);
      if (url.endsWith("/console/session/")) return { body: gestion };
      if (url.endsWith("/console/referentiels/")) return { body: ref };
      if (url.endsWith("/console/fideles/7/") && init?.method === "DELETE") return { status: 204 };
      if (url.endsWith("/console/fideles/7/")) return { body: fiche };
      if (url.includes("/console/fideles/?")) return { body: page([]) };
      return { status: 404 };
    });
    renderRoutes(routes, "/fideles/7");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /retirer/i }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/aucune donnée n'est effacée/i)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Retirer" }));
    await waitFor(() => expect(appels).toContain("DELETE /api/v2/console/fideles/7/"));
    expect(await screen.findByText("Fiche placée dans la corbeille.")).toBeInTheDocument();
  });

  it("formulaire : validation locale puis erreur du serveur sous le champ", async () => {
    let envoye: Record<string, unknown> | null = null;
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: gestion };
      if (url.endsWith("/console/referentiels/")) return { body: ref };
      if (url.endsWith("/console/fideles/") && init?.method === "POST") {
        envoye = JSON.parse(init.body as string);
        return { status: 400, body: { email: ["Un compte existe déjà avec cet e-mail."] } };
      }
      return { status: 404 };
    });
    renderRoutes(routes, "/fideles/nouveau");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /créer la fiche/i }));
    expect(await screen.findByText("Le prénom est obligatoire.")).toBeInTheDocument();

    await user.type(screen.getByLabelText(/prénom/i), "Grâce");
    await user.type(screen.getByLabelText(/^nom\s*\*?$/i), "Aka");
    await user.type(screen.getByLabelText(/e-mail/i), "grace@example.com");
    await user.click(screen.getByRole("button", { name: /créer la fiche/i }));
    expect(await screen.findByText("Un compte existe déjà avec cet e-mail.")).toBeInTheDocument();
    expect(envoye).toMatchObject({ first_name: "Grâce", last_name: "Aka", email: "grace@example.com", eglise: 3, membre: 0 });
  });
});

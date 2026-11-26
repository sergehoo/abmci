import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { EvenementDetail, PriereDetail, Rapport, Referentiels, Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const gestion: Session = {
  ...session,
  permissions: {
    ...session.permissions, "evenements.view": [3], "evenements.update": [3], "evenements.export": [3],
    "pastorale.view": [3], "pastorale.manage": [3], "rapports.view": [3], "rapports.export": [3],
  },
};
const ref = { eglises_perimetre: [{ id: 3, name: "ABMCI Cocody" }], eglises: [], departements: [], fonctions: [], types_membre: [], sexes: [], situations: [], baptemes: [], statuts: [], membres: [] } as Referentiels;
const ev: EvenementDetail = {
  id: 5, code: "EV1", titre: "Culte de louange", lieu: "Temple", eglise: { id: 3, name: "ABMCI Cocody" }, type: null,
  date_debut: "2026-12-06T09:00:00Z", date_fin: "2026-12-06T11:00:00Z", is_recurrent: false, serie: false, public: false, participants: 1, presents: 0,
  description: "Louange", recurrence_rule: null, end_recurrence: null, parent: null, occurrences: null, qr_code: "/media/qrcodes/qr_code_EV1.png",
  banner: null, droits: { update: true, delete: false },
};
const base = (url: string) => {
  if (url.endsWith("/console/session/")) return { body: gestion };
  if (url.endsWith("/console/referentiels/")) return { body: ref };
  if (url.endsWith("/console/evenements/types/")) return { body: { types: [], regles: [] } };
  return null;
};

describe("Événements", () => {
  it("le calendrier demande la fenêtre du mois affiché", async () => {
    const urls: string[] = [];
    mockApi((url) => {
      urls.push(url);
      const b = base(url);
      if (b) return b;
      if (url.includes("/console/evenements/?") && url.includes("debut=")) return { body: [ev] };
      if (url.includes("/console/evenements/?")) return { body: { count: 1, page: 1, pages: 1, page_size: 25, results: [ev] } };
      return { status: 404 };
    });
    renderRoutes(routes, "/evenements");
    const user = userEvent.setup();
    expect(await screen.findByText("Culte de louange")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /calendrier/i }));
    await waitFor(() => expect(urls.some((u) => /debut=\d{4}-\d{2}-\d{2}&fin=\d{4}-\d{2}-\d{2}/.test(u))).toBe(true));
  });

  it("valide une présence depuis la fiche de l'événement", async () => {
    const appels: { url: string; body?: string; method?: string }[] = [];
    mockApi((url, init) => {
      appels.push({ url, body: init?.body as string, method: init?.method });
      const b = base(url);
      if (b) return b;
      if (url.endsWith("/console/evenements/5/")) return { body: ev };
      if (url.includes("/participants/7/")) return { body: { id: 7, present: true } };
      if (url.includes("/console/evenements/5/participants/")) {
        return { body: { count: 1, page: 1, pages: 1, page_size: 25, results: [{ id: 7, fidele: { id: 9, name: "Jean Yao" }, eglise: null, present: false, date: "2026-11-20T10:00:00Z", commentaire: null }] } };
      }
      return { status: 404 };
    });
    renderRoutes(routes, "/evenements/5");
    const user = userEvent.setup();
    expect(await screen.findByRole("img", { name: /qr code de présence/i })).toBeInTheDocument();
    await user.click(await screen.findByRole("switch", { name: /présence de jean yao/i }));
    await waitFor(() => expect(appels.find((a) => a.method === "PATCH")?.body).toBe(JSON.stringify({ present: true })));
    expect(screen.getByRole("link", { name: /csv/i }).getAttribute("href")).toContain("export=csv");
  });
});

describe("Pastorale et rapports", () => {
  it("masquer une prière exige un motif et l'envoie", async () => {
    const p: PriereDetail = {
      id: 4, titre: "Travail", type: "Prière", categorie: null, anonyme: true, auteur: null, eglise: null, date: "2026-11-20T10:00:00Z",
      commentaires: 0, soutiens: 2, audio: false, masque: false, masque_motif: "", masque_par: null, exaucee: false, temoignage: "", contenu: "Merci de prier", fil: [], droits: { moderer: true },
    };
    let corps: string | undefined;
    mockApi((url, init) => {
      const b = base(url);
      if (b) return b;
      if (url.endsWith("/console/prieres/4/") && init?.method === "PATCH") {
        corps = init.body as string;
        return { body: { ...p, masque: true, masque_motif: "Données personnelles" } };
      }
      if (url.endsWith("/console/prieres/4/")) return { body: p };
      if (url.includes("/console/prieres/?")) return { body: { count: 1, page: 1, pages: 1, page_size: 25, results: [p], types: [], categories: [] } };
      return { status: 404 };
    });
    renderRoutes(routes, "/pastorale/prieres");
    const user = userEvent.setup();
    expect(await screen.findByText("Anonyme")).toBeInTheDocument(); // l'auteur n'est jamais affiché
    await user.click(screen.getByRole("row", { name: /ouvrir travail/i }));
    await user.click(await screen.findByRole("button", { name: /masquer/i }));
    const dialog = (await screen.findAllByRole("dialog")).at(-1)!;
    await user.type(within(dialog).getByLabelText(/motif/i), "Données personnelles");
    await user.click(within(dialog).getByRole("button", { name: "Masquer" }));
    await waitFor(() => expect(JSON.parse(corps!)).toEqual({ masque: true, motif: "Données personnelles" }));
  });

  it("rapport : colonnes autorisées, valeurs non autorisées masquées, totaux et export", async () => {
    const rapport: Rapport = {
      debut: "2026-11-01", fin: "2026-11-26", colonnes: [{ code: "nouveaux", label: "Nouveaux fidèles" }],
      lignes: [{ eglise: { id: 3, name: "ABMCI Cocody" }, nouveaux: 4 }, { eglise: { id: 4, name: "ABMCI Yopougon" }, nouveaux: null }],
      totaux: { nouveaux: 4 },
    };
    mockApi((url) => base(url) ?? (url.includes("/console/rapports/assemblees/") ? { body: rapport } : { status: 404 }));
    renderRoutes(routes, "/rapports");
    const table = await screen.findByRole("table");
    expect(within(table).getByRole("rowheader", { name: "ABMCI Yopougon" }).closest("tr")).toHaveTextContent("—");
    expect(within(table).getByRole("rowheader", { name: "Total" }).closest("tr")).toHaveTextContent("4");
    expect(screen.getByRole("link", { name: /exporter/i }).getAttribute("href")).toMatch(/debut=.*&fin=.*&export=csv/);
  });
});

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const resp: Session = {
  ...session,
  permissions: { ...session.permissions, "emploi_business.view": "all", "emploi_business.manage": "all", "evenements.view": [3], "evenements.update": [3] },
};

describe("Lot 07 vague 2 — emploi, annuaire, billetterie", () => {
  it("publie une offre en modération", async () => {
    let corps: string | undefined;
    const offre = {
      id: 7, titre: "Comptable junior", organisation: "Ivoire Logistique", metier: "Comptable", type_contrat_label: "CDD", localisation: "Abidjan",
      teletravail: false, experience_min: 1, remuneration: "", date_limite: null, competences: ["Comptabilité"], statut: "moderation",
      statut_label: "En modération", recruteur: { nom: "Marc Yao", email: "marc@example.com" }, eglise: null, motif_moderation: "",
      modere_par: null, created_at: "2026-11-27T08:00:00Z", candidatures: 0, description: "Tenue des comptes clients.", droits: { manage: true },
    };
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: resp };
      if (url.endsWith("/console/emploi/offres/7/") && init?.method === "POST") { corps = init.body as string; return { body: { ...offre, statut: "publiee", alertes_envoyees: 3 } }; }
      if (url.endsWith("/console/emploi/offres/7/")) return { body: offre };
      if (url.includes("/console/emploi/offres/")) return { body: { count: 1, results: [offre], compteurs: { moderation: 1 } } };
      return { status: 404 };
    });
    renderRoutes(routes, "/emploi/offres");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Comptable junior/ }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("Tenue des comptes clients.")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Publier" }));
    await waitFor(() => expect(JSON.parse(corps!)).toMatchObject({ action: "publier" }));
    expect(await screen.findByText(/3 alerte\(s\) envoyée\(s\)/)).toBeInTheDocument();
  });

  it("contrôle un billet à l'entrée et signale le double passage", async () => {
    let passages = 0;
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: resp };
      if (url.includes("/console/billetterie/evenements/5/controle/") && init?.method === "POST") {
        passages += 1;
        return { body: passages === 1 ? { resultat: "valide", message: "Entrée validée.", ok: true, titulaire: "Awa Koné", categorie: "VIP" }
          : { resultat: "deja_utilise", message: "Billet déjà utilisé.", ok: false, titulaire: "Awa Koné", categorie: "VIP", scanne_le: "2026-12-06T18:00:00Z" } };
      }
      if (url.includes("/console/billetterie/evenements/5/controle/")) return { body: { entres: passages, attendus: 2, derniers: [] } };
      if (url.includes("/console/billetterie/evenements/5/commandes/")) return { body: { count: 0, results: [] } };
      if (url.endsWith("/console/billetterie/evenements/5/")) return { body: {
        evenement: { id: 5, titre: "Concert de louange", debut: "2026-12-06T18:00:00Z", lieu: "Palais", public: true, eglise: "ABMCI Cocody" },
        categories: [{ id: 1, nom: "VIP", prix: 5000, devise: "XOF", quota: 2, max_par_commande: 2, vente_debut: null, vente_fin: null, active: true, vendus: 2, reserves: 0, utilises: 0, restantes: 0, recette: 10000 }],
        totaux: { quota: 2, vendus: 2, utilises: 0, recette: 10000, encaisse: 10000, rembourse: 0 }, commandes: { payee: 1 }, droits: { update: true, export: true, rembourser: false } } };
      if (url.includes("/console/billetterie/evenements/")) return { body: { results: [{ id: 5, code: "EV1", titre: "Concert de louange", debut: "2026-12-06T18:00:00Z", lieu: "Palais", public: true, eglise: null, categories: 1, vendus: 2 }] } };
      return { status: 404 };
    });
    renderRoutes(routes, "/evenements/billetterie");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Concert de louange/ }));
    const champ = await screen.findByLabelText(/QR code/);
    await user.type(champ, "K7M2Q9X4PA:signature{Enter}");
    expect(await screen.findByRole("status")).toHaveTextContent("Entrée validée. — Awa Koné (VIP)");
    await user.type(screen.getByLabelText(/QR code/), "K7M2Q9X4PA:signature{Enter}");
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Billet déjà utilisé."));
  });
});

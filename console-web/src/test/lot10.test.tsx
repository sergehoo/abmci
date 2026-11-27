import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const resp: Session = { ...session, permissions: { ...session.permissions, "ia.view": "all", "ia.manage": "all" } };
const fonction = (code: string, label: string) => ({ code, label, active: true, modele: "", modele_effectif: "claude-opus-5-5", effort: "", quota: null, quota_defaut: 30 });
const parametres = {
  fournisseur: "anthropic", fournisseur_label: "API Claude (Anthropic)", configure: true, modele_defaut: "claude-opus-5-5",
  efforts: ["low", "medium", "high", "xhigh", "max"], budget_mensuel_usd: null, budget_defaut_usd: 50,
  budget: { plafond_usd: 50, depense_mois_usd: 41.2, atteint: false, taux: 82.4 }, numeros_urgence: "", urgences_defaut: "SAMU : 185",
  fonctions: [fonction("assistant", "Assistant spirituel"), fonction("copilote", "Copilote administratif")], transcription: "aucun", modifie_le: null,
};

describe("Lot 10 — paramètres de l'IA", () => {
  it("budget affiché, désactivation d'une fonction et plafond envoyés au serveur", async () => {
    let corps: string | undefined;
    document.cookie = "csrftoken=jeton";
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: resp };
      if (url.endsWith("/console/ia/configuration/") && init?.method === "PATCH") {
        corps = init.body as string;
        return { body: parametres };
      }
      if (url.endsWith("/console/ia/configuration/")) return { body: parametres };
      if (url.includes("/console/ia/consommation/")) {
        return { body: { configure: true, modele: "claude-opus-5-5", jours: 30, appels: 0, erreurs: 0, refus: 0, utilisateurs: 0, cout_estime_usd: 0, quotas: {}, par_fonction: [], par_jour: [] } };
      }
      return { status: 404 };
    });
    renderRoutes(routes, "/ia/consommation");
    expect(await screen.findByText("41.20 $ / 50.00 $")).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByLabelText("Activer Assistant spirituel"));
    await user.type(screen.getByLabelText("Plafond mensuel (USD)"), "80");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(corps).toBeDefined());
    const envoye = JSON.parse(corps!);
    expect(envoye.budget_mensuel_usd).toBe("80");
    expect(envoye.fonctions.assistant.active).toBe(false);
    expect(envoye.fonctions.copilote.active).toBe(true);
  });
});

describe("Lot 10 — dons et offrandes", () => {
  it("totaux, paiements à vérifier, filtre et export", async () => {
    const urls: string[] = [];
    const tresorier: Session = { ...session, permissions: { ...session.permissions, "finances.view": "all", "finances.export": "all" } };
    mockApi((url) => {
      if (url.endsWith("/console/session/")) return { body: tresorier };
      if (url.includes("/console/finances/dons/")) {
        urls.push(url);
        return { body: {
          count: 2, page: 1, pages: 1, a_verifier: 1, peut_exporter: true,
          totaux: { success: { nombre: 1, montant: 5000 }, pending: { nombre: 1, montant: 2000 }, failed: { nombre: 0, montant: 0 }, abandoned: { nombre: 0, montant: 0 } },
          categories: [{ id: 1, name: "Dîme" }], statuts: [{ code: "success", label: "Confirmé" }, { code: "pending", label: "En attente" }, { code: "failed", label: "Échoué" }, { code: "abandoned", label: "Abandonné" }],
          results: [
            { id: 1, reference: "DON-1", donateur: "Awa Kouassi", anonyme: false, categorie: "Dîme", campagne: null, eglise: "ABMCI Cocody", montant: 5000, devise: "XOF", recurrence: "none", statut: "success", statut_label: "Confirmé", cree_le: "2026-11-27T10:00:00Z", paye_le: "2026-11-27T10:02:00Z", a_verifier: false },
            { id: 2, reference: "DON-2", donateur: "Anonyme", anonyme: true, categorie: "Dîme", campagne: null, eglise: null, montant: 2000, devise: "XOF", recurrence: "none", statut: "pending", statut_label: "En attente", cree_le: "2026-11-25T10:00:00Z", paye_le: null, a_verifier: true },
          ],
        } };
      }
      return { status: 404 };
    });
    renderRoutes(routes, "/finances/dons");
    expect(await screen.findByText("DON-2")).toBeInTheDocument();
    expect(screen.getByText("à vérifier")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Exporter/ })).toHaveAttribute("href", "/api/v2/console/finances/dons/?export=csv");
    const user = userEvent.setup();
    await user.click(screen.getByText(/paiement\(s\) en attente depuis plus de 24 h/));
    await waitFor(() => expect(urls.some((u) => u.includes("a_verifier=1"))).toBe(true));
  });
});

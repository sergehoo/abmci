import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { routes } from "@/app/routes";
import { allerVers } from "@/lib/navigation";
import type { Membre } from "@/lib/types";
import { mockApi, renderRoutes } from "./utils";

vi.mock("@/lib/navigation", async (original) => ({ ...(await original<typeof import("@/lib/navigation")>()), allerVers: vi.fn() }));

const membre: Membre = {
  id: 7, prenom: "Awa", nom: "Koné", email: "awa@ex.ci", eglise: null,
  espaces: { fil: false, prieres: false, messagerie: false, dons: true, entraide: false, emploi: true, business: true, billets: true },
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

const evenement = { code: "EV1", titre: "Concert de louange", debut: "2026-12-06T18:00:00Z", fin: "2026-12-06T22:00:00Z", lieu: "Palais", eglise: null, type: null, banniere: null, description: "", programme: [] };
const offre = {
  id: 4, titre: "Développeur Python", organisation: "Ivoire Logistique", metier: "Développeur", type_contrat: "cdi", type_contrat_label: "CDI", localisation: "Abidjan",
  teletravail: false, experience_min: 2, remuneration: "", date_limite: null, publie_le: "2026-11-27T08:00:00Z", competences: ["Python"], favori: false, ma_candidature: null,
  description: "API Django.", entreprise: null,
};

describe("Lot 07 vague 2 — portail", () => {
  it("billetterie : achat Paystack depuis la page de l'événement", async () => {
    const appels: Appel[] = [];
    api({
      "POST /billetterie/evenements/EV1/commande/": { reference: "BIL-1", statut: "en_attente", authorization_url: "https://checkout.paystack.com/bil" },
      "/billetterie/evenements/EV1/": { evenement: { code: "EV1", titre: "Concert" }, paiement_disponible: true, duree_reservation_minutes: 15,
        categories: [{ id: 2, nom: "VIP", description: "", prix: 5000, devise: "XOF", gratuit: false, restantes: 3, complet: false, en_vente: true, max_par_commande: 2 }] },
      "/public/evenements/EV1/": evenement,
    }, appels);
    renderRoutes(routes, "/evenements/EV1");
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Nombre de billets VIP"), "2");
    await user.click(screen.getByRole("button", { name: /payer 10/i }));
    await waitFor(() => expect(allerVers).toHaveBeenCalledWith("https://checkout.paystack.com/bil"));
    const envoi = appels.find((a) => a.init?.method === "POST" && a.url.includes("commande"));
    expect(JSON.parse(envoi!.init!.body as string)).toEqual({ lignes: [{ categorie: 2, quantite: 2 }] });
  });

  it("portefeuille : QR des billets valides et PDF", async () => {
    api({ "/billetterie/mes-billets/": { historique: [], a_venir: [{
      reference: "BIL-2", statut: "confirmee", statut_label: "Confirmée (gratuite)", montant: 0, devise: "XOF", created_at: "2026-11-27T08:00:00Z", expire_le: null,
      payee_le: null, rembourse_le: null, authorization_url: null, annulable: true, evenement: { ...evenement, eglise: null },
      billets: [{ code: "K7M2Q9X4PA", categorie: "Entrée libre", statut: "valide", statut_label: "Valide", titulaire: "", qr: "K7M2Q9X4PA:sig", scanne_le: null }] }] } });
    renderRoutes(routes, "/espace/billets");
    expect(await screen.findByAltText(/QR du billet Entrée libre K7M2Q9X4PA/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /billets pdf/i })).toHaveAttribute("href", "/api/v2/billetterie/commandes/BIL-2/billets.pdf");
  });

  it("emploi : candidature avec le CV du profil", async () => {
    const appels: Appel[] = [];
    api({ "POST /emploi/offres/4/candidature/": {}, "/emploi/offres/4/": offre, "/emploi/profil/": { titre: "", resume: "", competences: [], experience_annees: 3, localisation: "", disponible: true, cv: true } }, appels);
    renderRoutes(routes, "/emploi/4");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Message au recruteur"), "Motivé");
    await user.click(await screen.findByRole("button", { name: "Envoyer ma candidature" }));
    await waitFor(() => expect(appels.some((a) => a.init?.method === "POST" && a.url.includes("/candidature/"))).toBe(true));
    const form = appels.find((a) => a.init?.method === "POST")!.init!.body as FormData;
    expect(form.get("lettre")).toBe("Motivé");
    expect(form.get("cv")).toBeNull();
  });

  it("emploi : visiteur invité à se connecter pour postuler", async () => {
    api({ "/emploi/offres/4/": offre }, [], false);
    renderRoutes(routes, "/emploi/4");
    expect(await screen.findByRole("link", { name: /se connecter pour postuler/i })).toHaveAttribute("href", "/connexion?suite=%2Femploi%2F4");
  });
});

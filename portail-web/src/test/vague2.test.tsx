import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { routes } from "@/app/routes";
import { allerVers, urlPaiementSure } from "@/lib/navigation";
import type { Membre } from "@/lib/types";
import { mockApi, renderRoutes } from "./utils";

vi.mock("@/lib/navigation", async (original) => ({ ...(await original<typeof import("@/lib/navigation")>()), allerVers: vi.fn() }));

const membre = (espaces: Partial<Membre["espaces"]> = {}): Membre => ({
  id: 7,
  prenom: "Awa",
  nom: "Koné",
  email: "awa@ex.ci",
  eglise: { id: 3, nom: "ABMCI Cocody" },
  espaces: { fil: true, prieres: true, messagerie: true, dons: true, entraide: true, ...espaces },
});

type Appel = { url: string; init?: RequestInit };

/** API simulée pour un membre connecté ; `routes` : réponses par fin d'URL (méthode facultative « POST /x »). */
function espace(m: Membre, reponses: Record<string, unknown>, appels: Appel[] = []) {
  document.cookie = "csrftoken=jeton";
  return mockApi((url, init) => {
    appels.push({ url, init });
    if (url.endsWith("/portail/session/")) return { body: { membre: m } };
    const methode = init?.method ?? "GET";
    for (const [cle, body] of Object.entries(reponses)) {
      const [verbe, fin] = cle.includes(" ") ? cle.split(" ") : ["GET", cle];
      if (verbe === methode && url.includes(fin)) return { status: methode === "POST" ? 201 : 200, body };
    }
    return undefined;
  });
}

describe("Espace membre — vague 2", () => {
  it("n'affiche que les espaces ouverts", async () => {
    espace(membre({ fil: false, messagerie: false }), { "/portail/carte/": { numero: "ALC-1", statut: "active", nom: "Awa", photo: null, eglise: null, statut_membre: null, membre_depuis: null, qr: "ALC1:x", version: 1 }, "/portail/invitations/": [] });
    renderRoutes(routes, "/espace");
    const nav = await screen.findByRole("navigation", { name: "Mon espace" });
    expect(within(nav).getByRole("link", { name: /prières/i })).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: /dons/i })).toBeInTheDocument();
    expect(within(nav).queryByRole("link", { name: /communauté/i })).toBeNull();
    expect(within(nav).queryByRole("link", { name: /messages/i })).toBeNull();
  });

  it("fil : publie (multipart) puis réagit « Amen »", async () => {
    const appels: Appel[] = [];
    const pub = { id: 4, auteur: { id: 9, nom: "Jean Yao", photo: null, eglise: "ABMCI Cocody" }, texte: "Gloire à Dieu", images: [], groupe: null, visibilite: "tous", created_at: new Date().toISOString(), reactions: {}, ma_reaction: null, commentaires: 0, est_auteur: false, masque: false };
    espace(membre(), { "/communaute/groupes/": { categories: [], results: [] }, "/communaute/fil/": { count: 1, next: null, previous: null, results: [pub] }, "POST /communaute/fil/": pub, "POST /reaction/": { ma_reaction: "amen" } }, appels);
    renderRoutes(routes, "/espace/fil");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Votre message"), "Bonne semaine à tous");
    await user.click(screen.getByRole("button", { name: /publier/i }));
    await waitFor(() => expect(appels.some((a) => a.init?.method === "POST" && a.url.endsWith("/communaute/fil/"))).toBe(true));
    const envoi = appels.find((a) => a.init?.method === "POST" && a.url.endsWith("/communaute/fil/"))!;
    expect((envoi.init!.body as FormData).get("texte")).toBe("Bonne semaine à tous");
    expect((envoi.init!.headers as Record<string, string>)["X-CSRFToken"]).toBe("jeton");
    expect((envoi.init!.headers as Record<string, string>)["Content-Type"]).toBeUndefined();
    const carte = await screen.findByRole("article", { name: /publication de jean yao/i });
    await user.click(within(carte).getByRole("button", { name: /amen/i }));
    await waitFor(() => expect(appels.some((a) => a.url.endsWith("/publications/4/reaction/") && a.init?.body === JSON.stringify({ type: "amen" }))).toBe(true));
  });

  it("prières : confie un sujet anonyme et prie pour une demande", async () => {
    const appels: Appel[] = [];
    const demande = { id: 12, titre: "Guérison", contenu: "Pour ma mère", type: "PR", type_label: "Prière", categorie: null, anonyme: true, auteur: "Anonyme", audio: null, amen: 2, a_prie: false, commentaires: 0, created_at: new Date().toISOString(), est_auteur: false, masque: false };
    espace(membre(), { "/portail/prieres/?page=1": { count: 1, page: 1, pages: 1, results: [demande], categories: [{ id: 1, nom: "Santé" }] }, "POST /portail/prieres/": demande, "POST /amen/": { a_prie: true, amen: 3 } }, appels);
    renderRoutes(routes, "/espace/prieres");
    const user = userEvent.setup();
    const form = await screen.findByRole("form", { name: /nouvelle demande/i });
    await user.type(within(form).getByLabelText("Titre"), "Examen");
    await user.type(within(form).getByLabelText("Votre demande"), "Priez pour moi");
    await user.click(within(form).getByLabelText(/anonymement/i));
    await user.click(within(form).getByRole("button", { name: /publier/i }));
    await waitFor(() => {
      const envoi = appels.find((a) => a.init?.method === "POST" && a.url.endsWith("/portail/prieres/"));
      expect(JSON.parse(envoi!.init!.body as string)).toEqual({ titre: "Examen", contenu: "Priez pour moi", type: "PR", categorie: null, anonyme: true });
    });
    await user.click(screen.getByRole("button", { name: /je prie pour toi/i }));
    await waitFor(() => expect(appels.some((a) => a.url.endsWith("/portail/prieres/12/amen/"))).toBe(true));
  });

  it("dons : reçu PDF proposé pour un don confirmé seulement", async () => {
    const don = { categorie: "Offrande", montant: 5000, devise: "XOF", anonyme: false, created_at: "2026-11-27T10:00:00Z", paye_le: null };
    const data = {
      categories: [], devises: ["XOF"], disponible: false,
      dons: [
        { ...don, reference: "DON-OK", statut: "success", statut_label: "Reçu — merci !", recu: "/api/v2/portail/dons/DON-OK/recu/" },
        { ...don, reference: "DON-ATT", statut: "pending", statut_label: "En attente de paiement", recu: null },
      ],
    };
    espace(membre(), { "/portail/dons/": data });
    renderRoutes(routes, "/espace/dons");
    const lien = await screen.findByRole("link", { name: /reçu du don DON-OK/i });
    expect(lien).toHaveAttribute("href", "/api/v2/portail/dons/DON-OK/recu/");
    expect(screen.queryByRole("link", { name: /reçu du don DON-ATT/i })).not.toBeInTheDocument();
  });

  it("dons : redirige uniquement vers Paystack, puis vérifie au retour", async () => {
    const data = { categories: [{ id: 1, nom: "Offrande", minimum: 500, maximum: 1000000 }], devises: ["XOF"], dons: [], disponible: true };
    espace(membre(), { "/portail/dons/": data, "POST /portail/dons/": { reference: "DON-1", authorization_url: "https://checkout.paystack.com/abc" } });
    const { unmount } = renderRoutes(routes, "/espace/dons");
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Affectation"), "1");
    await user.type(screen.getByLabelText(/montant/i), "5000");
    await user.click(screen.getByRole("button", { name: /payer avec paystack/i }));
    await waitFor(() => expect(allerVers).toHaveBeenCalledWith("https://checkout.paystack.com/abc"));
    unmount();
    vi.restoreAllMocks();

    espace(membre(), { "/portail/dons/DON-1/verifier/": { reference: "DON-1", categorie: "Offrande", montant: 5000, devise: "XOF", statut: "success", statut_label: "Reçu", anonyme: false, created_at: "2026-11-26T10:00:00Z", paye_le: null }, "/portail/dons/": data });
    renderRoutes(routes, "/espace/dons?trxref=DON-1&reference=DON-1");
    expect(await screen.findByText("Merci pour votre don !")).toBeInTheDocument();
  });

  it("dons : une adresse de paiement inattendue est refusée", async () => {
    vi.mocked(allerVers).mockClear();
    const data = { categories: [{ id: 1, nom: "Offrande", minimum: 500, maximum: 1000000 }], devises: ["XOF"], dons: [], disponible: true };
    espace(membre(), { "/portail/dons/": data, "POST /portail/dons/": { reference: "DON-2", authorization_url: "https://exemple-pirate.com/pay" } });
    renderRoutes(routes, "/espace/dons");
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Affectation"), "1");
    await user.type(screen.getByLabelText(/montant/i), "5000");
    await user.click(screen.getByRole("button", { name: /payer avec paystack/i }));
    expect(await screen.findByText(/adresse de paiement inattendue/i)).toBeInTheDocument();
    expect(allerVers).not.toHaveBeenCalled();
    expect(urlPaiementSure("https://checkout.paystack.com/x")).toBe(true);
    for (const u of ["http://checkout.paystack.com/x", "https://paystack.com.pirate.io/x", "javascript:alert(1)"]) expect(urlPaiementSure(u)).toBe(false);
  });

  it("entraide : transmet une demande à l'assemblée", async () => {
    const appels: Appel[] = [];
    espace(membre(), { "/portail/entraide/": { categories: [{ id: 2, nom: "Maladie / Visite / Soutien", description: "" }], gravites: [{ id: "MED", nom: "Moyenne" }, { id: "HIGH", nom: "Élevée" }], assemblee: "ABMCI Cocody", demandes: [] }, "POST /portail/entraide/": { id: 1 } }, appels);
    renderRoutes(routes, "/espace/entraide");
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Type de besoin"), "2");
    await user.selectOptions(screen.getByLabelText("Urgence"), "HIGH");
    await user.type(screen.getByLabelText("Objet"), "Hospitalisation");
    await user.type(screen.getByLabelText("Votre situation"), "Ma mère est hospitalisée");
    await user.click(screen.getByRole("button", { name: /envoyer ma demande/i }));
    await waitFor(() => {
      const envoi = appels.find((a) => a.init?.method === "POST" && a.url.endsWith("/portail/entraide/"));
      expect(JSON.parse(envoi!.init!.body as string)).toEqual({ categorie: 2, titre: "Hospitalisation", description: "Ma mère est hospitalisée", gravite: "HIGH" });
    });
    expect(await screen.findByText(/responsables de votre assemblée sont prévenus/)).toBeInTheDocument();
  });

  it("messages : ouvre une conversation, accuse lecture et envoie un message", async () => {
    const appels: Appel[] = [];
    const conv = { id: 5, type: "privee", titre: "Jean Yao", photo: null, bloque: false, participants: [{ id: 7, nom: "Awa", role: "membre" }, { id: 9, nom: "Jean Yao", role: "membre" }], dernier_message: { texte: "Salut", auteur_id: 9, created_at: new Date().toISOString() }, non_lus: 1, muet: false, admin: false };
    const recu = { id: 30, conversation: 5, type: "texte", auteur: { id: 9, nom: "Jean Yao" }, texte: "Salut Awa", fichier: null, nom_fichier: "", created_at: new Date().toISOString(), supprime: false };
    espace(membre(), { "/messagerie/conversations/5/messages/": { messages: [recu], plus_anciens: false, lectures: [{ user: 9, dernier_lu: 30 }] }, "/messagerie/conversations/": [conv], "POST /conversations/5/lu/": { dernier_lu: 30 }, "POST /conversations/5/messages/": { ...recu, id: 31, auteur: { id: 7, nom: "Awa" }, texte: "Bonjour" } }, appels);
    renderRoutes(routes, "/espace/messages/5");
    const user = userEvent.setup();
    expect(await screen.findByText("Salut Awa")).toBeInTheDocument();
    await waitFor(() => expect(appels.some((a) => a.url.endsWith("/conversations/5/lu/") && a.init?.body === JSON.stringify({ message: 30 }))).toBe(true));
    await user.type(screen.getByLabelText("Votre message"), "Bonjour{Enter}");
    await waitFor(() => {
      const envoi = appels.find((a) => a.init?.method === "POST" && a.url.endsWith("/conversations/5/messages/"));
      expect((envoi!.init!.body as FormData).get("texte")).toBe("Bonjour");
    });
  });
});

describe("Prédications", () => {
  it("lit une vidéo dans le lecteur youtube-nocookie", async () => {
    mockApi((url) =>
      url.endsWith("/public/predications/")
        ? { body: { configure: true, disponible: true, chaine: "https://www.youtube.com/@EGLISEABMCI", direct: "https://www.youtube.com/channel/UCx/live", videos: [{ id: "abcDEF12345", titre: "Culte du dimanche", publie: "2026-11-22T10:00:00Z", miniature: "https://i.ytimg.com/vi/abcDEF12345/hqdefault.jpg", description: "" }] } }
        : undefined,
    );
    renderRoutes(routes, "/predications");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /culte du dimanche/i }));
    expect(screen.getByTitle("Culte du dimanche")).toHaveAttribute("src", "https://www.youtube-nocookie.com/embed/abcDEF12345?autoplay=1&rel=0");
    expect(screen.getByRole("link", { name: /regarder le direct/i })).toHaveAttribute("rel", "noopener noreferrer");
  });
});

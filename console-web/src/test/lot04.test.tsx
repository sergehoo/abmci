import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { Session, SignalementLigne } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const moderateur: Session = { ...session, permissions: { ...session.permissions, "communaute.view": [3], "communaute.manage": [3] } };

describe("Alliance ID et modération", () => {
  it("vérifie une carte scannée et affiche l'identité", async () => {
    let envoye: string | undefined;
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: session };
      if (url.endsWith("/console/alliance-id/verifier/")) {
        envoye = init?.body as string;
        return { body: { valide: true, motif: null, numero: "ALC-000000042", nom: "Awa Koné", eglise: { id: 3, name: "ABMCI Cocody" }, statut_membre: "Membre actif", photo: null } };
      }
      return { status: 404 };
    });
    renderRoutes(routes, "/fideles/verifier-carte");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText(/contenu du qr code/i), "ALC1:abc{Enter}");
    expect(await screen.findByText("Carte valide")).toBeInTheDocument();
    expect(screen.getByText("Awa Koné")).toBeInTheDocument();
    expect(JSON.parse(envoye!)).toEqual({ qr: "ALC1:abc" });
  });

  it("masque un contenu signalé avec un motif", async () => {
    const s: SignalementLigne = {
      id: 9, motif: "Spam ou publicité", details: "", statut: "ouvert", statut_label: "À traiter", created_at: "2026-11-26T10:00:00Z",
      signale_par: "Jean Yao", cible: { type: "publication", id: 4, auteur: "Paul", texte: "Achetez mes produits", masque: false },
      decision: "", traite_par: null, decidable: true,
    };
    let decision: string | undefined;
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: moderateur };
      if (url.includes("/signalements/9/decision/")) { decision = init?.body as string; return { body: { id: 9, statut: "traite" } }; }
      if (url.includes("/console/communaute/signalements/")) return { body: { count: 1, page: 1, pages: 1, page_size: 50, results: [s], ouverts: 1 } };
      return { status: 404 };
    });
    renderRoutes(routes, "/communaute/signalements");
    const user = userEvent.setup();
    expect(await screen.findByText("Achetez mes produits")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /masquer le contenu/i }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/motif/i), "Publicité");
    await user.click(within(dialog).getByRole("button", { name: "Masquer" }));
    await waitFor(() => expect(JSON.parse(decision!)).toEqual({ decision: "masquer", motif: "Publicité" }));
  });

  it("doublons : choisir le compte conservé puis rapprocher", async () => {
    const fiche = (user: number, nom: string) => ({ fidele: user + 100, user, nom, email: `${user}@ex.ci`, telephone: "+2250707070707", naissance: null, eglise: "ABMCI Cocody", inscrit_le: "2025-01-01T00:00:00Z", derniere_connexion: null, numero: `ALC-00000000${user}` });
    let corps: string | undefined;
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: { ...session, permissions: { ...session.permissions, "fideles.update": [3] } } };
      if (url.endsWith("/doublons/decision/")) { corps = init?.body as string; return { status: 201, body: { id: 1, decision: "rapproches" } }; }
      if (url.endsWith("/doublons/decisions/")) return { body: [] };
      if (url.endsWith("/console/alliance-id/doublons/")) return { body: [{ a: fiche(1, "Awa Koné"), b: fiche(2, "Awa Kone"), score: 60, raisons: ["Même téléphone"] }] };
      return { status: 404 };
    });
    renderRoutes(routes, "/fideles/doublons");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /même personne/i }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("button", { name: "Rapprocher" })).toBeDisabled();
    await user.click(within(dialog).getAllByRole("button", { pressed: false })[0]);
    await user.click(within(dialog).getByRole("button", { name: "Rapprocher" }));
    await waitFor(() => expect(JSON.parse(corps!)).toEqual({ a: 1, b: 2, decision: "rapproches", principal: 1 }));
  });
});

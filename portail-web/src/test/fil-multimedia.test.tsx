import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import { extraireUrls, normaliserUrl, youtube } from "@/lib/liens";
import type { Membre } from "@/lib/types";
import { mockApi, renderRoutes } from "./utils";

const CAPTURE = "Thème : La réalité du monde des esprits partie 7\nPrédicateur : Pasteur Alexandre Amazou\nhttps://youtu.be/5pr_hXqxhcs?si=vq1IWXpMWj9iCAGO";
const membre: Membre = { id: 7, prenom: "Awa", nom: "Koné", email: "awa@ex.ci", eglise: { id: 3, nom: "ABMCI Cocody" },
  espaces: { fil: true, prieres: true, messagerie: true, dons: true, entraide: true } };
const pub = (id: number, texte = `Publication ${id}`, extra: Record<string, unknown> = {}) => ({
  id, auteur: { id: 2, nom: "SERGE ogah", photo: null, eglise: "ABMCI Cathedrale" }, texte, images: [], groupe: null, visibilite: "tous",
  created_at: "2026-11-29T15:00:00Z", reactions: {}, ma_reaction: null, commentaires: 0, est_auteur: false, masque: false, ...extra,
});

describe("fil multimédia du portail", () => {
  it("liens : mêmes règles que le serveur et l'application", () => {
    expect(extraireUrls(CAPTURE)).toEqual(["https://youtu.be/5pr_hXqxhcs"]);
    expect(youtube("https://www.youtube.com/shorts/abcdefghijk")).toEqual({ id: "abcdefghijk", vertical: true, depart: 0 });
    expect(normaliserUrl("https://fr.wikipedia.org/wiki/Prière_(religion)")).toBe("https://fr.wikipedia.org/wiki/Prière_(religion)");
    expect(normaliserUrl("javascript:alert(1)")).toBeNull();
  });

  it("ancienne publication YouTube, curseur sans doublon, Lire la suite, copier le lien, aperçu à la rédaction", async () => {
    document.cookie = "csrftoken=jeton";
    const appels: string[] = [];
    mockApi((url, init) => {
      appels.push(`${init?.method ?? "GET"} ${url}`);
      if (url.endsWith("/portail/session/")) return { body: { membre } };
      if (url.includes("/communaute/groupes/")) return { body: { categories: [], results: [] } };
      if (url.includes("/fil/nouveautes/")) return { status: 404, body: {} }; // serveur antérieur
      if (url.includes("/communaute/apercu/"))
        return { body: { url: "https://blog.exemple.ci/a", type: "page", statut: "ok", titre: "Témoignage de guérison", description: "", image: null,
          site: "blog.exemple.ci", fournisseur: "", auteur: "", duree: null, video_id: null, vertical: false, integrable: false, media_url: null, mime: "", taille: null, depart: 0 } };
      if (url.includes("cursor=2")) return { body: { next: null, previous: null, results: [pub(2), pub(1)] } }; // 2 déjà reçue : dédoublonnée
      if (url.includes("/communaute/fil/"))
        return { body: { next: "https://administration.abmci.com/api/v2/portail/communaute/fil/?cursor=2&pagination=curseur", previous: null,
          results: [pub(3, CAPTURE, { lien: "https://administration.abmci.com/portail/espace/fil/3" }), pub(2, "Que la paix de Dieu garde vos cœurs. ".repeat(12))] } };
      return undefined;
    });
    renderRoutes(routes, "/espace/fil");
    expect(await screen.findByRole("button", { name: /Lire la vidéo YouTube/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "youtu.be" })).toHaveAttribute("href", "https://youtu.be/5pr_hXqxhcs");
    expect(appels.some((a) => a.includes("/communaute/fil/?pagination=curseur"))).toBe(true);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Voir plus" }));
    expect(await screen.findByText("Publication 1")).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(3); // 3, 2, 1 : aucune en double
    expect(screen.getByText("Vous êtes à jour 🙏")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Lire la suite" }));
    expect(screen.getByRole("button", { name: "Réduire" })).toBeInTheDocument();
    await user.click(screen.getAllByRole("button", { name: "Copier le lien" })[0]);
    expect(await navigator.clipboard.readText()).toBe("https://administration.abmci.com/portail/espace/fil/3"); // presse-papiers de user-event
    await user.click(screen.getByRole("button", { name: /Lire la vidéo YouTube/ }));
    expect(screen.getByTitle("Vidéo YouTube")).toHaveAttribute("src", expect.stringContaining("youtube-nocookie.com/embed/5pr_hXqxhcs"));
    await user.type(screen.getByLabelText("Votre message"), "Lisez https://blog.exemple.ci/a ");
    expect(await screen.findByText("Témoignage de guérison", {}, { timeout: 3000 })).toBeInTheDocument();
    await waitFor(() => expect(appels.some((a) => a.startsWith("POST") && a.includes("/communaute/apercu/"))).toBe(true));
  });
  it("lien permanent /p/:id : publication publique lisible sans compte, sinon espace membre", async () => {
    mockApi((url) => {
      if (url.endsWith("/portail/publications/8/"))
        return { body: { ...pub(8, "Culte de louange ce dimanche"), auteur: { nom: "SERGE ogah", photo: null, eglise: "ABMCI Cathedrale" }, origine: null } };
      if (url.endsWith("/portail/publications/9/")) return { status: 404, body: { detail: "Introuvable." } };
      return undefined;
    });
    renderRoutes(routes, "/p/8");
    expect(await screen.findByText("Culte de louange ce dimanche")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Se connecter pour réagir et commenter" })).toHaveAttribute("href", "/espace/fil/8");
    const { router } = renderRoutes(routes, "/p/9");
    await waitFor(() => expect(router.state.location.pathname).not.toBe("/p/9")); // réservée aux membres : espace (connexion)
  });
});

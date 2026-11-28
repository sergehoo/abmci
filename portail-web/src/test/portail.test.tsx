import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { routes } from "@/app/routes";
import { voisins } from "@/features/bible/lecture";
import { suiteSure } from "@/features/espace/suite";
import { accueilVide, mockApi, renderRoutes } from "./utils";

vi.mock("@/features/assemblees/Carte", () => ({ default: () => <div data-testid="carte" /> }));

const evenement = {
  code: "EV123",
  titre: "Culte de louange",
  debut: "2026-11-29T09:00:00Z",
  fin: "2026-11-29T12:00:00Z",
  lieu: "Temple",
  eglise: { id: 3, nom: "ABMCI Cocody", ville: "Abidjan" },
  type: "Culte",
  banniere: null,
};

describe("Portail public", () => {
  it("affiche l'accueil avec le verset du jour et les événements publiés", async () => {
    mockApi((url) =>
      url.endsWith("/public/accueil/")
        ? {
            body: {
              ...accueilVide,
              verset: { texte: "Car Dieu a tant aimé le monde", reference: "Jean 3:16", date: "2026-11-26" },
              evenements: [evenement],
              chiffres: { assemblees: 42, evenements_a_venir: 1 },
              application: { android: "https://play.google.com/store/apps/details?id=com.allianceconnect.app", ios: null },
            },
          }
        : undefined,
    );
    renderRoutes(routes, "/");
    expect(await screen.findByText(/Car Dieu a tant aimé le monde/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Culte de louange/ })).toHaveAttribute("href", "/evenements/EV123");
    expect(screen.getByText("42")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Google Play" })[0]).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("événement : agenda, partage et invitation réservée aux membres", async () => {
    mockApi((url) => (url.endsWith("/public/evenements/EV123/") ? { body: { ...evenement, description: "Ouvert à tous" } } : undefined));
    renderRoutes(routes, "/evenements/EV123");
    expect(await screen.findByRole("heading", { name: "Culte de louange", level: 1 })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /ajouter à mon agenda/i })).toHaveAttribute("href", "/api/v2/public/evenements/EV123/agenda.ics");
    expect(screen.getByRole("link", { name: /whatsapp/i }).getAttribute("href")).toContain(encodeURIComponent("/portail/evenements/EV123"));
    // Anonyme : l'invitation renvoie vers la connexion, retour sur l'événement ensuite
    expect(screen.getByRole("link", { name: /inviter un proche/i })).toHaveAttribute("href", "/connexion?suite=%2Fevenements%2FEV123");
    expect(document.title).toBe("Culte de louange · ABMCI");
  });

  it("membre connecté : crée un lien d'invitation pour l'événement", async () => {
    let corps: string | undefined;
    mockApi((url, init) => {
      if (url.endsWith("/portail/session/")) return { body: { membre: { prenom: "Awa", nom: "Koné", email: "a@ex.ci", eglise: null } } };
      if (url.endsWith("/public/evenements/EV123/")) return { body: { ...evenement, description: "" } };
      if (url.endsWith("/portail/invitations/") && init?.method === "POST") {
        corps = init.body as string;
        return { status: 201, body: { jeton: "abc", url: "http://localhost/portail/i/abc", message: "", vues: 0, active: true, created_at: "", evenement } };
      }
      if (url.endsWith("/portail/auth/csrf/")) return { body: { detail: "ok" } };
      return undefined;
    });
    document.cookie = "csrftoken=jeton";
    renderRoutes(routes, "/evenements/EV123");
    const user = userEvent.setup();
    const writeText = vi.spyOn(navigator.clipboard, "writeText");
    await user.click(await screen.findByRole("button", { name: /inviter un proche/i }));
    await waitFor(() => expect(JSON.parse(corps!)).toEqual({ evenement: "EV123" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("http://localhost/portail/i/abc"));
    expect(await screen.findByText("Lien d'invitation copié")).toBeInTheDocument();
  });

  it("assemblées : recherche par ville", async () => {
    const urls: string[] = [];
    mockApi((url) => {
      if (url.includes("/public/assemblees/")) {
        urls.push(url);
        return { body: [{ id: 3, nom: "ABMCI Bouaké", ville: "Bouaké", pasteur: "Paul", position: { lat: 7.69, lng: -5.03 }, distance_km: null }] };
      }
      return undefined;
    });
    renderRoutes(routes, "/assemblees");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText(/rechercher une assemblée/i), "bouaké{Enter}");
    await waitFor(() => expect(urls.at(-1)).toContain("q=bouak%C3%A9"));
    expect(await screen.findByRole("link", { name: /ABMCI Bouaké/ })).toHaveAttribute("href", "/assemblees/3");
  });

  it("événement non publié : page introuvable", async () => {
    mockApi(() => undefined);
    renderRoutes(routes, "/evenements/EV999");
    expect(await screen.findByRole("heading", { name: "Page introuvable" })).toBeInTheDocument();
  });

  it("page Découvrir : contenu rendu en texte, jamais en HTML", async () => {
    mockApi((url) =>
      url.endsWith("/public/pages/histoire/")
        ? { body: { slug: "histoire", titre: "Notre histoire", resume: "", image: null, mise_a_jour: "2026-11-26T10:00:00Z", contenu: "## Les débuts\n\n<img src=x onerror=alert(1)>" } }
        : undefined,
    );
    const { container } = renderRoutes(routes, "/decouvrir/histoire");
    expect(await screen.findByRole("heading", { name: "Les débuts", level: 2 })).toBeInTheDocument();
    expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
    expect(container.querySelector("img[src=x]")).toBeNull();
  });
});

describe("Bible et espace membre", () => {
  it("lit un chapitre et propose le suivant, d'un livre à l'autre", async () => {
    mockApi((url) => {
      if (url.endsWith("/bible/versions/")) return { body: [{ code: "LSG", nom: "Louis Segond", langue: "fr", disponible: true }] };
      if (url.endsWith("/public/bible/LSG/livres/")) return { body: [{ livre: "Genèse", chapitres: 2 }, { livre: "Exode", chapitres: 1 }] };
      if (url.includes("/bible/LSG/Gen%C3%A8se/2/"))
        return {
          body: {
            version: "LSG", langue: "fr", livre: "GEN", nom: "Genèse", chapitre: 2, versets: [{ numero: 1, texte: "Ainsi furent achevés les cieux" }],
            precedent: { livre: "GEN", nom: "Genèse", nom_fr: "Genèse", chapitre: 1 }, suivant: { livre: "EXO", nom: "Exode", nom_fr: "Exode", chapitre: 1 },
          },
        };
      return undefined;
    });
    renderRoutes(routes, "/bible/LSG/Gen%C3%A8se/2");
    expect(await screen.findByText("Ainsi furent achevés les cieux")).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Chapitres" });
    expect(await within(nav).findByRole("link", { name: /Exode 1/ })).toHaveAttribute("href", "/bible/LSG/Exode/1");
    expect(within(nav).getByRole("link", { name: /Genèse 1/ })).toBeInTheDocument();
    expect(voisins([{ livre: "Exode", chapitres: 3 }], "Exode", 3)).toEqual({ precedent: { livre: "Exode", chapitre: 2 }, suivant: null });
  });

  it("espace : non connecté → connexion ; connecté → carte Alliance ID", async () => {
    let connecte = false;
    mockApi((url, init) => {
      if (url.endsWith("/portail/session/")) return { body: { membre: connecte ? { prenom: "Awa", nom: "Koné", email: "a@ex.ci", eglise: { id: 3, nom: "ABMCI Cocody" } } : null } };
      if (url.endsWith("/portail/auth/csrf/")) return { body: { detail: "ok" } };
      if (url.endsWith("/portail/auth/connexion/") && init?.method === "POST") {
        connecte = true;
        return { body: { membre: { prenom: "Awa", nom: "Koné", email: "a@ex.ci", eglise: { id: 3, nom: "ABMCI Cocody" } } } };
      }
      if (url.endsWith("/portail/carte/"))
        return { body: { numero: "ALC-000000042", statut: "active", nom: "Awa Koné", photo: null, eglise: { id: 3, name: "ABMCI Cocody" }, statut_membre: "Membre actif", membre_depuis: null, qr: "ALC1:xyz", version: 1 } };
      if (url.endsWith("/portail/invitations/")) return { body: [] };
      return undefined;
    });
    document.cookie = "csrftoken=jeton";
    const { router } = renderRoutes(routes, "/espace");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("E-mail"), "a@ex.ci");
    await user.type(screen.getByLabelText("Mot de passe"), "secret");
    await user.click(screen.getByRole("button", { name: /se connecter/i }));
    expect(await screen.findByText("ALC-000000042")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/espace");
    expect(await screen.findByAltText(/QR code/)).toHaveAttribute("src", expect.stringMatching(/^data:image\/svg\+xml/));
  });

  it("la connexion refuse une redirection externe", () => {
    expect(suiteSure("/evenements/EV1")).toBe("/evenements/EV1");
    for (const v of ["//exemple.com", "https://exemple.com", "/\\exemple.com", "javascript:alert(1)", null]) expect(suiteSure(v)).toBe("/espace");
  });
});

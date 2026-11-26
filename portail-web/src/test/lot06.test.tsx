import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { Membre } from "@/lib/types";
import { mockApi, renderRoutes } from "./utils";

const membre: Membre = {
  id: 7, prenom: "Awa", nom: "Koné", email: "awa@ex.ci", eglise: { id: 3, nom: "ABMCI Cocody" },
  espaces: { fil: false, prieres: true, messagerie: false, dons: true, entraide: true, rendez_vous: true },
};
type Appel = { url: string; init?: RequestInit };

function connecte(reponses: Record<string, unknown>, appels: Appel[] = []) {
  document.cookie = "csrftoken=jeton";
  return mockApi((url, init) => {
    appels.push({ url, init });
    if (url.endsWith("/portail/session/")) return { body: { membre } };
    const methode = init?.method ?? "GET";
    for (const [cle, body] of Object.entries(reponses)) {
      const [verbe, fin] = cle.includes(" ") ? cle.split(" ") : ["GET", cle];
      if (verbe === methode && url.includes(fin)) return { status: methode === "POST" ? 201 : 200, body };
    }
    return undefined;
  });
}

const contenu = {
  slug: "culte-du-dimanche", type: "audio", type_label: "Audio / podcast", titre: "Culte du dimanche", orateur: "Pst Amazou",
  date: "2026-11-22", serie: { slug: "fondements", titre: "Les fondements" }, references: "Jean 3:16", miniature: null,
  youtube_id: null, duree_secondes: null, eglise: null,
};

describe("Lot 06 — portail", () => {
  it("médiathèque : liste puis écoute d'un audio téléchargeable", async () => {
    mockApi((url) => {
      if (url.includes("/mediatheque/series/")) return { body: [{ slug: "fondements", titre: "Les fondements", description: "", contenus: 1, image: null }] };
      if (url.includes("/mediatheque/culte-du-dimanche/"))
        return { body: { ...contenu, description: "Prédication", telechargeable: true, fichier: "http://localhost/media/mediatheque/fichiers/culte.mp3", dans_la_serie: [] } };
      if (url.includes("/api/v2/mediatheque/?")) return { body: { count: 1, page: 1, pages: 1, results: [contenu] } };
      return undefined;
    });
    renderRoutes(routes, "/mediatheque");
    const user = userEvent.setup();
    expect(await screen.findByRole("button", { name: /les fondements/i })).toBeInTheDocument();
    await user.click(await screen.findByRole("link", { name: /culte du dimanche/i }));
    expect(await screen.findByLabelText("Écouter : Culte du dimanche")).toHaveAttribute("src", "http://localhost/media/mediatheque/fichiers/culte.mp3");
    expect(screen.getByRole("link", { name: /télécharger/i })).toHaveAttribute("download");
    expect(screen.getByText("Jean 3:16")).toBeInTheDocument();
  });

  it("rendez-vous : réserve un créneau en visio", async () => {
    const appels: Appel[] = [];
    connecte({
      "/portail/rendez-vous/creneaux/": [{ id: 4, debut: "2026-12-01T10:00:00Z", fin: "2026-12-01T10:45:00Z", quand: "mardi 1 déc. à 10:00", modes: ["sur_place", "visio"], lieu: "Bureau", pasteur: "Pst Kouadio" }],
      "POST /portail/rendez-vous/": { id: 9, statut: "confirme" },
      "/portail/rendez-vous/": [],
    }, appels);
    renderRoutes(routes, "/espace/rendez-vous");
    const user = userEvent.setup();
    await user.click(await screen.findByLabelText(/mardi 1 déc/i));
    await user.selectOptions(screen.getByLabelText("Motif"), "conseil");
    await user.selectOptions(screen.getByLabelText("Entretien"), "visio");
    await user.type(screen.getByLabelText(/précisions/i), "Orientation professionnelle");
    await user.click(screen.getByRole("button", { name: /réserver ce créneau/i }));
    await waitFor(() => {
      const envoi = appels.find((a) => a.init?.method === "POST" && a.url.endsWith("/portail/rendez-vous/"));
      expect(JSON.parse(envoi!.init!.body as string)).toEqual({ motif: "conseil", mode: "visio", message: "Orientation professionnelle", telephone: "", creneau: 4 });
    });
    expect(await screen.findByText("Rendez-vous confirmé")).toBeInTheDocument();
  });

  it("prières : l'auteur témoigne de l'exaucement", async () => {
    const appels: Appel[] = [];
    const demande = { id: 12, titre: "Guérison", contenu: "Pour ma mère", type: "PR", type_label: "Prière", categorie: null, anonyme: false, auteur: "Awa Koné", audio: null, amen: 4, a_prie: false, commentaires: 0, created_at: new Date().toISOString(), est_auteur: true, masque: false, exaucee: false, exaucee_le: null, temoignage: "" };
    connecte({ "/portail/prieres/?page=1": { count: 1, page: 1, pages: 1, results: [demande], categories: [] }, "POST /exaucee/": { ...demande, exaucee: true } }, appels);
    renderRoutes(routes, "/espace/prieres");
    const user = userEvent.setup();
    const carte = await screen.findByRole("article", { name: "Guérison" });
    await user.click(within(carte).getByRole("button", { name: /ma prière est exaucée/i }));
    await user.type(within(carte).getByLabelText(/racontez/i), "Elle est guérie !");
    await user.click(within(carte).getByRole("button", { name: /témoigner/i }));
    await waitFor(() => {
      const envoi = appels.find((a) => a.url.endsWith("/portail/prieres/12/exaucee/"));
      expect(JSON.parse(envoi!.init!.body as string)).toEqual({ temoignage: "Elle est guérie !" });
    });
  });
});

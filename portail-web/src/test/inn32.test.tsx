import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import { mockApi, renderRoutes } from "./utils";

const chapitre = {
  version: "LSG", langue: "fr", livre: "PSA", nom: "Psaumes", chapitre: 23,
  versets: [{ numero: 1, texte: "Cantique de David. L'Éternel est mon berger." }, { numero: 2, texte: "Il me fait reposer dans de verts pâturages." }],
  precedent: null, suivant: null,
};
const editions = [
  { code: "LSG", nom: "Louis Segond 1910", langue: "fr", disponible: true },
  { code: "KJV", nom: "King James Version", langue: "en", disponible: true },
  { code: "NIV", nom: "New International Version", langue: "en", disponible: false },
];

describe("INN-32 — Bible 2.0 (portail)", () => {
  it("comparaison alignée et éditions sous licence absentes du choix", async () => {
    mockApi((url) => {
      if (url.endsWith("/bible/versions/")) return { body: editions };
      if (url.endsWith("/public/bible/LSG/livres/")) return { body: [{ livre: "Psaumes", chapitres: 150 }] };
      if (url.includes("/portail/session/")) return { body: { membre: null } };
      if (url.includes("/bible/comparer/?versions=LSG,KJV"))
        return {
          body: {
            reference: "LSG", versions: [{ code: "LSG", nom: "Louis Segond 1910", langue: "fr" }, { code: "KJV", nom: "King James Version", langue: "en" }],
            lignes: [{ verset: 1, textes: { LSG: { numero: "23:1", texte: "L'Éternel est mon berger" }, KJV: { numero: "23:1", texte: "The LORD is my shepherd" } } }],
          },
        };
      if (url.includes("/bible/LSG/Psaumes/23/")) return { body: chapitre };
      return undefined;
    });
    renderRoutes(routes, "/bible/LSG/Psaumes/23");
    const user = userEvent.setup();
    expect(await screen.findByText(/verts pâturages/)).toBeInTheDocument();
    const choix = screen.getByLabelText("Comparer avec");
    expect(within(choix).queryByText(/NIV/)).not.toBeInTheDocument();
    await user.selectOptions(choix, "KJV");
    expect(await screen.findByText("The LORD is my shepherd")).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "King James Version" })).toBeInTheDocument();
  });

  it("actions sur un verset : visiteur invité à se connecter ; membre surligne (synchronisé)", async () => {
    let membre = false;
    const envois: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/bible/versions/")) return { body: editions };
      if (url.endsWith("/public/bible/LSG/livres/")) return { body: [{ livre: "Psaumes", chapitres: 150 }] };
      if (url.includes("/portail/session/")) return { body: { membre: membre ? { prenom: "Awa", nom: "Koné", email: "a@ex.ci", eglise: null } : null } };
      if (url.endsWith("/portail/auth/csrf/")) return { body: { detail: "ok" } };
      if (url.endsWith("/bible/moi/")) return { body: { surlignages: [], notes: [], favoris: [] } };
      if (url.endsWith("/bible/moi/synchroniser/") && init?.method === "POST") {
        envois.push(JSON.parse(String(init.body)));
        return { body: { surlignages: [], notes: [], favoris: [] } };
      }
      if (url.includes("/bible/references/")) return { body: { source: "OpenBible.info (CC BY)", references: [{ livre: "JHN", nom: "Jean", chapitre: 10, verset: 11, verset_fin: null, texte: "Je suis le bon berger." }] } };
      if (url.includes("/bible/LSG/Psaumes/23/")) return { body: chapitre };
      return undefined;
    });
    const { unmount } = renderRoutes(routes, "/bible/LSG/Psaumes/23");
    const user = userEvent.setup();
    await user.click(await screen.findByLabelText("Verset 1"));
    const actions = screen.getByRole("dialog", { name: "Actions sur Psaumes 23:1" });
    expect(within(actions).getByRole("link", { name: "Connectez-vous" })).toBeInTheDocument();
    await user.click(within(actions).getByRole("button", { name: /références croisées/i }));
    expect(await within(actions).findByText("Jean 10:11")).toBeInTheDocument();
    expect(within(actions).getByText(/OpenBible.info/)).toBeInTheDocument();
    unmount();

    membre = true;
    document.cookie = "csrftoken=jeton";
    renderRoutes(routes, "/bible/LSG/Psaumes/23");
    await user.click(await screen.findByLabelText("Verset 2"));
    await user.click(await screen.findByRole("button", { name: "Surligner en vert" }));
    await waitFor(() => expect(envois).toHaveLength(1));
    const envoi = envois[0] as { surlignages: { livre: string; chapitre: number; verset: number; couleur: string; version: string }[] };
    expect(envoi.surlignages[0]).toMatchObject({ livre: "PSA", chapitre: 23, verset: 2, couleur: "vert", version: "LSG" });
  });

  it("recherche : extraits mis en évidence sans HTML", async () => {
    mockApi((url) => {
      if (url.endsWith("/bible/versions/")) return { body: editions };
      if (url.includes("/bible/recherche/?q=berger"))
        return { body: { total: 1, page: 1, resultats: [{ livre: "PSA", nom: "Psaumes", chapitre: 23, verset: 1, texte: "…", extrait: "L'Éternel est mon [[berger]] <script>" }] } };
      return undefined;
    });
    renderRoutes(routes, "/bible/recherche?q=berger&version=LSG");
    const lien = await screen.findByRole("link", { name: /Psaumes 23:1/ });
    expect(lien).toHaveAttribute("href", "/bible/LSG/Psaumes/23#v1");
    expect(within(lien).getByText("berger").tagName).toBe("MARK");
    expect(lien.querySelector("script")).toBeNull();
  });
});

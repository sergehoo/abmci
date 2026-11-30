import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import { cheminInterne, plages, refVersets } from "@/features/partage/partage";
import { mockApi, renderRoutes } from "./utils";

const chapitre = {
  version: "LSG", langue: "fr", livre: "PSA", nom: "Psaumes", chapitre: 23,
  versets: [
    { numero: 1, texte: "Cantique de David. L'Éternel est mon berger : je ne manquerai de rien." },
    { numero: 2, texte: "Il me fait reposer dans de verts pâturages, Il me dirige près des eaux paisibles." },
    { numero: 3, texte: "Il restaure mon âme." },
  ],
  precedent: null, suivant: null,
};
const carte = {
  type: "verset", id: "LSG:PSA:23:1-2", disponible: true, libelle: "Verset", titre: "Psaumes 23:1-2", sous_titre: "Louis Segond 1910",
  versets: chapitre.versets.slice(0, 2), fond: "nuit", mention: "", tronque: false, texte_disponible: true,
  lien: "https://administration.abmci.com/portail/bible/LSG/Psaumes/23#v1",
  app: { ecran: "bible", version: "LSG", livre: "PSA", chapitre: 23, verset: 1 },
};

describe("Partage universel (portail)", () => {
  it("références et liens internes", () => {
    expect(plages([3, 1, 2, 5])).toBe("1-3, 5");
    expect(refVersets("lsg", "psa", 23, [2, 1], "nuit")).toEqual({ type: "verset", id: "LSG:PSA:23:1-2", fond: "nuit" });
    expect(cheminInterne("https://administration.abmci.com/portail/bible/LSG/Psaumes/23#v1")).toBe("/bible/LSG/Psaumes/23#v1");
    expect(cheminInterne("https://www.youtube.com/watch?v=x")).toBeNull();
  });

  it("deux versets → carte biblique (fond, commentaire) → panneau → story et fil, carte rendue avec le lien du chapitre", async () => {
    document.cookie = "csrftoken=jeton";
    const envois: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/bible/versions/")) return { body: [{ code: "LSG", nom: "Louis Segond 1910", langue: "fr", disponible: true }] };
      if (url.endsWith("/public/bible/LSG/livres/")) return { body: [{ livre: "Psaumes", chapitres: 150 }] };
      if (url.includes("/portail/session/")) return { body: { membre: { prenom: "Awa", nom: "Koné", email: "a@ex.ci", eglise: null } } };
      if (url.endsWith("/bible/moi/")) return { body: { surlignages: [], notes: [], favoris: [] } };
      if (url.includes("/bible/LSG/Psaumes/23/")) return { body: chapitre };
      if (url.includes("/portail/partage/carte/")) {
        expect(new URL(url, "http://x").searchParams.get("id")).toBe("LSG:PSA:23:1-2");
        return { body: { carte, partages: 0, public: true } };
      }
      if (url.endsWith("/portail/partage/destinations/"))
        return { body: { canaux: { fil: true, story: true, message: true, groupe: true, salon: false }, conversations: [], groupes: [{ id: 2, nom: "Jeunesse" }], salons: [] } };
      if (url.endsWith("/portail/partage/") && init?.method === "POST") {
        const corps = JSON.parse(String(init.body));
        envois.push(corps);
        return { status: 201, body: { resultats: [{ canal: corps.destinations[0].canal, ok: true }], partages: envois.length } };
      }
      return undefined;
    });
    renderRoutes(routes, "/bible/LSG/Psaumes/23");
    const user = userEvent.setup();
    await user.click(await screen.findByLabelText("Verset 1"));
    await user.click(screen.getByLabelText("Verset 2"));
    const barre = screen.getByRole("region", { name: "Versets choisis" });
    expect(within(barre).getByText(/2 versets · Psaumes 23:1-2/)).toBeInTheDocument();
    await user.click(within(barre).getByRole("button", { name: /Partager/ }));
    const editeur = await screen.findByRole("dialog", { name: "Carte biblique" });
    await user.click(within(editeur).getByRole("button", { name: "Fond Nuit étoilée" }));
    await user.type(within(editeur).getByPlaceholderText(/Ce que ce passage/), "Ma prière du jour");
    expect(within(editeur).getByRole("figure", { name: /Psaumes 23:1-2/ })).toBeInTheDocument();
    await user.click(within(editeur).getByRole("button", { name: "Continuer vers le partage" }));
    const panneau = await screen.findByRole("dialog", { name: "Partager" });
    expect(await within(panneau).findByText("Psaumes 23:1-2")).toBeInTheDocument();
    expect(within(panneau).getByRole("link", { name: /Lire le chapitre complet/ })).toHaveAttribute("href", "/bible/LSG/Psaumes/23#v1");
    expect(within(panneau).getByDisplayValue("Ma prière du jour")).toBeInTheDocument();
    await user.click(await within(panneau).findByRole("button", { name: "Ma story" }));
    await waitFor(() => expect(envois).toHaveLength(1));
    expect(envois[0]).toEqual({ contenu: { type: "verset", id: "LSG:PSA:23:1-2", fond: "nuit" }, commentaire: "Ma prière du jour", destinations: [{ canal: "story" }] });
    await user.click(within(panneau).getByRole("button", { name: "Fil d’actualité" }));
    await user.click(within(panneau).getByRole("button", { name: "Public" })); // source lisible sans compte
    await waitFor(() => expect(envois).toHaveLength(2));
    expect(envois[1].destinations).toEqual([{ canal: "fil", visibilite: "public" }]);
    expect(await within(panneau).findByText("2 partages")).toBeInTheDocument();
  });
});

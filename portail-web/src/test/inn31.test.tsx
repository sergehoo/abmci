import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { ContenuEglise } from "@/features/eglise/types";
import { mockApi, renderRoutes } from "./utils";

const contenu: ContenuEglise = {
  version: "v1",
  rubriques: [
    {
      code: "doctrine", titre: "Notre doctrine", sous_titre: "Ce que nous croyons", icone: "menu_book", image: null,
      introduction: [{ type: "paragraphe", contenu: [{ t: "texte", v: "Notre confession de foi." }] }], introduction_texte: "Notre confession de foi.",
      module_lie: "", lien_externe: "", libelle_lien: "",
      articles: [
        {
          id: 1, titre: "Le Saint-Esprit", slug: "saint-esprit", resume: "", image: null, video: null, texte: "", references: [],
          blocs: [
            {
              type: "paragraphe",
              contenu: [
                { t: "texte", v: "Nous croyons au " },
                { t: "texte", v: "Saint-Esprit", style: "gras" },
                { t: "texte", v: ". " },
                { t: "ref", v: "Jean 3 :5", ref: { livre: "Jean", chapitre: 3, verset: 5, fin: null } },
              ],
            },
          ],
        },
      ],
    },
    {
      code: "assemblees", titre: "Nos assemblées", sous_titre: "Une Église, plusieurs missions", icone: "map", image: null,
      introduction: [], introduction_texte: "", module_lie: "assemblees", lien_externe: "", libelle_lien: "", articles: [],
    },
    {
      code: "dirigeants", titre: "L'équipe dirigeante", sous_titre: "", icone: "groups", image: null, introduction: [], introduction_texte: "",
      module_lie: "", lien_externe: "", libelle_lien: "", articles: [],
    },
  ],
  dirigeants: [{ id: 7, nom: "Bishop Alexandre AMAZOU", fonction: "Président des Églises ABMCI", resume: "Pasteur principal", biographie: [], photo: "/media/p.png" }],
  ministeres: [],
  contacts: { email: "", telephone: "", adresse: "", youtube: "", facebook: "" },
};

describe("INN-31 — Connais ton Église (portail)", () => {
  it("accueil : rubriques et recherche dans les contenus publiés", async () => {
    mockApi((url) => {
      if (url.endsWith("/eglise/")) return { body: contenu };
      if (url.includes("/eglise/recherche/?q=saint"))
        return { body: { resultats: [{ type: "article", rubrique: "doctrine", titre: "Le Saint-Esprit", ancre: "saint-esprit", extrait: "Nous croyons au Saint-Esprit…" }] } };
      return undefined;
    });
    renderRoutes(routes, "/eglise");
    const user = userEvent.setup();
    expect(await screen.findByRole("heading", { name: "Connais ton Église" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Notre doctrine/ })).toHaveAttribute("href", "/eglise/doctrine");
    await user.type(screen.getByRole("searchbox", { name: /rechercher/i }), "saint");
    const resultats = await screen.findByRole("region", { name: /résultats/i });
    expect(within(resultats).getByRole("link", { name: /Le Saint-Esprit/ })).toHaveAttribute("href", "/eglise/doctrine#saint-esprit");
  });

  it("doctrine : références cliquables vers la Bible ; module existant réutilisé ; dirigeants", async () => {
    mockApi((url) => (url.endsWith("/eglise/") ? { body: contenu } : undefined));
    const { unmount } = renderRoutes(routes, "/eglise/doctrine");
    expect(await screen.findByRole("heading", { level: 1, name: "Notre doctrine" })).toBeInTheDocument();
    expect(screen.getByTitle("Lire Jean 3 :5 dans la Bible")).toHaveAttribute("href", "/bible/LSG/Jean/3#v5");
    expect(screen.getByText("Saint-Esprit").tagName).toBe("STRONG");
    unmount();

    renderRoutes(routes, "/eglise/assemblees");
    expect(await screen.findByRole("link", { name: /Voir la carte des assemblées/ })).toHaveAttribute("href", "/assemblees");
  });

  it("dirigeants : photo officielle et fonction", async () => {
    mockApi((url) => (url.endsWith("/eglise/") ? { body: contenu } : undefined));
    renderRoutes(routes, "/eglise/dirigeants");
    expect(await screen.findByRole("img", { name: "Portrait de Bishop Alexandre AMAZOU" })).toHaveAttribute("src", "/media/p.png");
    expect(screen.getByText("Président des Églises ABMCI")).toBeInTheDocument();
  });
});

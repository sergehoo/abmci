import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { Accueil, Rubrique } from "@/features/communication/eglise/types";
import type { Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const perms = (...codes: string[]) => Object.fromEntries(codes.map((c) => [c, "all" as never]));
const redacteur: Session = { ...session, permissions: { ...session.permissions, ...perms("communication.view", "communication.create", "communication.update") } };

const doctrine: Rubrique = {
  id: 5, ordre: 1, statut: "en_validation", statut_label: "En attente de validation", modifie_depuis_publication: false, publie_le: null,
  soumis_par: null, soumis_le: null, valide_par: null, valide_le: null, commentaire_validation: "", source_url: "https://abmci.com/qui-sommes-nous",
  updated_at: "2026-11-28T10:00:00Z", code: "doctrine", titre: "Notre doctrine", sous_titre: "Ce que nous croyons", icone: "menu_book", image: null,
  introduction: "Nous croyons.", module_lie: "", lien_externe: "", libelle_lien: "", nb_articles: 8, nb_en_validation: 8,
};

const accueil = (droits: Accueil["droits"]): Accueil => ({
  rubriques: [doctrine], a_valider: 39, module_actif: false, droits,
  statuts: [], modules: [{ value: "", label: "Aucun" }, { value: "assemblees", label: "Assemblées" }], domaines_autorises: ["abmci.com"],
});

describe("INN-31 — Connais ton Église (administration)", () => {
  it("rédacteur : modifie une rubrique avec l'éditeur riche (référence insérée, aperçu serveur) sans pouvoir valider", async () => {
    let corps: Record<string, unknown> | undefined;
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: redacteur };
      if (url.endsWith("/console/eglise/")) return { body: accueil({ create: true, update: true, delete: false, manage: false }) };
      if (url.endsWith("/console/eglise/medias/")) return { body: [] };
      if (url.endsWith("/console/eglise/apercu/"))
        return {
          body: {
            blocs: [{ type: "paragraphe", contenu: [{ t: "texte", v: "Nous croyons. " }, { t: "ref", v: "Jean 3:16", ref: { livre: "Jean", chapitre: 3, verset: 16, fin: null } }] }],
            references: [{ livre: "Jean", chapitre: 3, verset: 16, fin: null }], nettoye: false, texte_nettoye: "",
          },
        };
      if (url.endsWith("/console/eglise/rubriques/5/") && init?.method === "PATCH") {
        corps = JSON.parse(init.body as string);
        return { body: doctrine };
      }
      return { status: 404 };
    });
    renderRoutes(routes, "/communication/eglise");
    const user = userEvent.setup();
    expect(await screen.findByText("Notre doctrine")).toBeInTheDocument();
    expect(screen.getByText(/Module non activé/)).toBeInTheDocument();
    // Pas de bouton de validation pour un rédacteur, même sur un contenu en attente
    expect(screen.queryByRole("button", { name: /valider et publier/i })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /modifier notre doctrine/i }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: /référence biblique/i }));
    await user.click(within(dialog).getByRole("button", { name: "Insérer" }));
    expect(await within(dialog).findByTitle(/Lire Jean 3:16 dans la Bible/)).toHaveAttribute("href", "/portail/bible/LSG/Jean/3#v16");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(corps?.introduction).toMatch(/Jean 3:16/));
    expect(corps).toMatchObject({ code: "doctrine", titre: "Notre doctrine" });
  });

  it("validateur : valide et publie un contenu en attente", async () => {
    const actions: string[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: { ...redacteur, permissions: { ...redacteur.permissions, ...perms("communication.manage") } } };
      if (url.endsWith("/console/eglise/")) return { body: accueil({ create: true, update: true, delete: true, manage: true }) };
      if (url.endsWith("/console/eglise/medias/")) return { body: [] };
      if (/\/console\/eglise\/rubriques\/5\/publier\/$/.test(url) && init?.method === "POST") {
        actions.push("publier");
        return { body: { ...doctrine, statut: "publie" } };
      }
      return { status: 404 };
    });
    renderRoutes(routes, "/communication/eglise");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /valider et publier/i }));
    await waitFor(() => expect(actions).toEqual(["publier"]));
    expect(await screen.findByText("Validé et publié.")).toBeInTheDocument();
  });
});

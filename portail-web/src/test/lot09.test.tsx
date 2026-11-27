import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { Membre } from "@/lib/types";
import { mockApi, renderRoutes } from "./utils";

const membre: Membre = {
  id: 7, prenom: "Awa", nom: "Koné", email: "awa@ex.ci", eglise: { id: 3, nom: "ABMCI Cocody" },
  espaces: { fil: false, prieres: false, messagerie: false, dons: true, entraide: true, rendez_vous: true, assistant: true },
};

describe("Lot 09 — assistant spirituel", () => {
  it("question, citation exacte, orientation vers un rendez-vous pastoral", async () => {
    let envoi: string | undefined;
    document.cookie = "csrftoken=jeton";
    const reponse = { id: 2, role: "assistant", texte: "Dieu vous aime (Jean 3:16). Parlez-en aussi à votre pasteur.", orientation: true, urgence: false, le: "2026-11-27T10:00:00Z",
      citations: [{ type: "verset", reference: "Jean 3:16", texte: "Car Dieu a tant aimé le monde…" }] };
    mockApi((url, init) => {
      if (url.endsWith("/portail/session/")) return { body: { membre } };
      if (url.endsWith("/ia/assistant/question/")) { envoi = init?.body as string; return { status: 201, body: { conversation: 4, message: reponse } }; }
      if (url.endsWith("/ia/assistant/conversations/4/")) return { body: { id: 4, titre: "Dieu m'aime ?", messages: [{ id: 1, role: "user", texte: "Dieu m'aime ?", citations: [], orientation: false, urgence: false, le: "" }, reponse] } };
      if (url.endsWith("/ia/assistant/")) return { body: { configure: true, quota_restant: 29, mention: "Réponse générée par une intelligence artificielle", conversations: [] } };
      return undefined;
    });
    renderRoutes(routes, "/espace/assistant");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Votre question"), "Dieu m'aime ?");
    await user.click(screen.getByRole("button", { name: "Envoyer" }));
    expect(await screen.findByText("Jean 3:16")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Prendre rendez-vous avec un pasteur/ })).toHaveAttribute("href", "/espace/rendez-vous");
    expect(JSON.parse(envoi!)).toEqual({ question: "Dieu m'aime ?", conversation: null });
  });

  it("prédication : synthèse publiée, chapitre qui relance la vidéo au bon moment, traduction", async () => {
    const synthese = { resume: "Le pasteur montre que le pardon n'a pas de limite.", mots_cles: ["pardon"], mention: "Synthèse préparée avec l'aide de l'intelligence artificielle", sous_titres: true,
      fiche: { titre: "Pardonner encore", questions: ["Qui dois-je pardonner ?"] }, versets: [{ reference: "Matthieu 18:21-22", texte: "Alors Pierre…" }],
      chapitres: [{ debut_secondes: 65, horodatage: "01:05", titre: "Soixante-dix fois sept fois", resume: "" }],
      traductions: [{ langue: "en", label: "Anglais", resume: "The pastor shows that forgiveness has no limit.", fiche: { titre: "Forgive again" }, sous_titres: true }] };
    mockApi((url) => {
      if (url.endsWith("/portail/session/")) return { body: { membre: null } };
      if (url.endsWith("/ia/predications/pardon/")) return { body: synthese };
      if (url.includes("/mediatheque/pardon/")) return { body: { slug: "pardon", type: "video", type_label: "Vidéo", titre: "Le pardon sans limite", orateur: "Pasteur Yao", date: null, serie: null,
        references: "", miniature: null, youtube_id: "abcDEF12345", duree_secondes: null, description: "", eglise: null, fichier: null, telechargeable: false, dans_la_serie: [] } };
      return undefined;
    });
    renderRoutes(routes, "/mediatheque/pardon");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Lire à partir de 01:05" }));
    expect(screen.getByTitle("Le pardon sans limite")).toHaveAttribute("src", "https://www.youtube-nocookie.com/embed/abcDEF12345?autoplay=1&rel=0&start=65");
    await user.click(screen.getByRole("tab", { name: "Anglais" }));
    expect(screen.getByText("Forgive again")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Sous-titres \(EN/ })).toHaveAttribute("href", "/api/v2/ia/predications/pardon/sous-titres/en.vtt");
  });
});

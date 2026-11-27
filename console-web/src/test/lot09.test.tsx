import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const resp: Session = { ...session, permissions: { ...session.permissions, "ia.view": "all", "ia.manage": "all" } };

describe("Lot 09 — IA", () => {
  it("copilote : question, réponse identifiée comme générée par IA, historique renvoyé", async () => {
    const corps: string[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: resp };
      if (url.endsWith("/console/ia/copilote/") && init?.method === "POST") {
        corps.push(init.body as string);
        return { body: { texte: "## Synthèse\\n- **3** demandes d'aide à instruire", outils: ["elements_a_traiter"], quota_restant: 59, mention: "" } };
      }
      if (url.endsWith("/console/ia/copilote/")) return { body: { configure: true, modele: "claude-opus-5-5", quota_restant: 60 } };
      return { status: 404 };
    });
    renderRoutes(routes, "/ia/copilote");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Votre question"), "Qu'est-ce qui m'attend ?");
    await user.click(screen.getByRole("button", { name: /envoyer/i }));
    expect(await screen.findByText("éléments à traiter")).toBeInTheDocument();
    expect(screen.getByText("Généré par IA — à vérifier")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Votre question"), "Et le mois dernier ?");
    await user.click(screen.getByRole("button", { name: /envoyer/i }));
    await waitFor(() => expect(corps).toHaveLength(2));
    expect(JSON.parse(corps[1]).historique.map((h: { role: string }) => h.role)).toEqual(["user", "assistant"]);
  });

  it("copilote : message clair si l'IA n'est pas configurée", async () => {
    mockApi((url) => {
      if (url.endsWith("/console/session/")) return { body: resp };
      if (url.endsWith("/console/ia/copilote/")) return { body: { configure: false, modele: "claude-opus-5-5", quota_restant: null } };
      return { status: 404 };
    });
    renderRoutes(routes, "/ia/copilote");
    expect(await screen.findByText("L'intelligence artificielle n'est pas configurée")).toBeInTheDocument();
  });

  it("prédications : publication d'une synthèse relue", async () => {
    let corps: string | undefined;
    const media: Session = { ...session, permissions: { ...session.permissions, "mediatheque.view": [3], "mediatheque.update": [3], "mediatheque.manage": [3] } };
    const detail = { media: { id: 5, titre: "Le pardon sans limite", orateur: "Pasteur Yao", slug: "pardon", publie: true }, configure: true, droits: { update: true, manage: true },
      analyse: { id: 1, statut: "a_valider", statut_label: "À relire", erreur: "", source: "vtt", transcription: "…", nb_segments: 3, resume: "Le pasteur montre que le pardon n'a pas de limite.",
        chapitres: [{ debut_secondes: 65, titre: "Soixante-dix fois sept fois", resume: "" }], versets: [{ reference: "Matthieu 18:21-22", texte: "Alors Pierre…" }],
        fiche: { titre: "Pardonner encore", questions: ["Qui dois-je pardonner ?"] }, mots_cles: ["pardon"], valide_par: null, traductions: [] } };
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: media };
      if (url.endsWith("/console/ia/predications/5/") && init?.method === "POST") { corps = init.body as string; return { body: detail }; }
      if (url.endsWith("/console/ia/predications/5/")) return { body: detail };
      if (url.includes("/console/ia/predications/")) return { body: { configure: true, langues: [{ code: "en", label: "Anglais" }], medias: [{ id: 5, titre: "Le pardon sans limite", orateur: "Pasteur Yao", date: null, publie: true, statut: "a_valider", statut_label: "À relire" }] } };
      return { status: 404 };
    });
    renderRoutes(routes, "/mediatheque/predications");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Le pardon sans limite/ }));
    expect(await screen.findByText("Matthieu 18:21-22")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Publier après relecture" }));
    await waitFor(() => expect(JSON.parse(corps!)).toEqual({ action: "publier" }));
  });
});

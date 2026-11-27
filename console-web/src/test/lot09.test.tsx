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
});

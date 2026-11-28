import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const perms = (...codes: string[]) => Object.fromEntries(codes.map((c) => [c, "all" as never]));
const responsable: Session = { ...session, permissions: { ...session.permissions, ...perms("mediatheque.view", "mediatheque.update", "mediatheque.manage") } };

const edition = (code: string, extra: Record<string, unknown>) => ({
  id: code.length, code, name: `Édition ${code}`, language: "fr", edition: "", licence: "domaine_public", licence_label: "Domaine public", licence_detail: "",
  source_url: "", versification: "fr", ordre: 1, telechargeable: true, publiee: false, total_verses: 31102, integrite: {}, integrite_ok: false,
  api_historique: false, fichier_sqlite_taille: 0, ...extra,
});

describe("INN-32 — Bible (administration)", () => {
  it("publication réservée aux éditions conformes ; éditions sous droits sans texte ; import suivi", async () => {
    const appels: string[] = [];
    let suivis = 0;
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: responsable };
      if (url.endsWith("/console/bible/editions/"))
        return {
          body: {
            editions: [
              edition("KJV", { integrite_ok: true, integrite: { date: "2026-11-28T10:00:00Z", versets: 31102, versets_manquants: 0, erreurs: [] } }),
              edition("JND", { integrite_ok: false, integrite: { date: "2026-11-28T10:00:00Z", versets: 31167, versets_manquants: 400, erreurs: ["400 verset(s) de référence sans équivalent"] } }),
              edition("NIV", { licence: "licence_requise", licence_label: "Licence requise", total_verses: 0 }),
            ],
            imports: [], droits: { update: true, manage: true },
            licences: [{ value: "domaine_public", label: "Domaine public" }], formats: [{ value: "usfm", label: "USFM" }],
          },
        };
      if (url.includes("/console/bible/editions/") && init?.method === "POST") {
        appels.push(url);
        return { body: {} };
      }
      if (url.endsWith("/console/bible/imports/") && init?.method === "POST")
        return { status: 202, body: { id: 9, version: "KJV", format: "usfm", nom_fichier: "kjv.zip", statut: "en_attente", statut_label: "En attente", rapport: {}, created_at: "" } };
      if (url.endsWith("/console/bible/imports/9/")) {
        suivis += 1;
        return { body: { id: 9, version: "KJV", format: "usfm", nom_fichier: "kjv.zip", statut: "termine", statut_label: "Terminé", rapport: { ajoutes: 0, modifies: 0, retires: 0, inchanges: 31102, integrite_ok: true }, created_at: "" } };
      }
      if (url.endsWith("/console/bible/versets-du-jour/")) return { body: [] };
      if (url.endsWith("/console/bible/statistiques/")) return { body: { usages: { lecture: { LSG: 12 } }, fonctions: { surlignages: 3, notes: 1, favoris: 2, lecteurs_actifs_30j: 4 } } };
      return { status: 404 };
    });
    renderRoutes(routes, "/mediatheque/bible");
    const user = userEvent.setup();
    const ligneKjv = (await screen.findByText("KJV — Édition KJV", { selector: "p" })).closest("tr")!;
    const ligneJnd = screen.getByText("JND — Édition JND", { selector: "p" }).closest("tr")!;
    const ligneNiv = screen.getByText("NIV — Édition NIV", { selector: "p" }).closest("tr")!;
    expect(within(ligneJnd).getByRole("button", { name: "Publier" })).toBeDisabled();
    expect(within(ligneNiv).queryByRole("button", { name: "Publier" })).not.toBeInTheDocument();
    expect(within(ligneNiv).getByText("Licence requise")).toBeInTheDocument();
    await user.click(within(ligneKjv).getByRole("button", { name: "Publier" }));
    await waitFor(() => expect(appels.some((u) => u.endsWith("/publier/"))).toBe(true));
    // Rapport d'intégrité détaillé
    await user.click(within(ligneJnd).getByRole("button", { name: /à corriger/i }));
    expect(within(ligneJnd).getAllByText(/400 verset\(s\) de référence sans équivalent/).length).toBeGreaterThan(0);
    // Import : édition sous droits absente de la liste, suivi jusqu'au bilan
    const choixEdition = screen.getByLabelText("Édition à mettre à jour");
    expect(within(choixEdition).queryByText(/NIV/)).not.toBeInTheDocument();
    await user.upload(screen.getByLabelText("Fichier"), new File(["x"], "kjv.zip"));
    await user.click(screen.getByRole("button", { name: "Importer" }));
    expect(await screen.findByText(/31102 inchangés ; intégrité OK/, {}, { timeout: 5000 })).toBeInTheDocument();
    expect(suivis).toBeGreaterThan(0);
    expect(screen.getByText(/12/, { selector: "p.text-2xl" })).toBeInTheDocument();
  });
});

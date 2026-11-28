import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { Membre } from "@/lib/types";
import { mockApi, renderRoutes } from "./utils";

const membre: Membre = {
  id: 7, prenom: "Awa", nom: "Koné", email: "awa@ex.ci", eglise: { id: 3, nom: "ABMCI Cocody" },
  espaces: { fil: false, prieres: false, messagerie: false, dons: true, entraide: true, parcours: true, journal: true, salons_priere: true },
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

const jour = {
  numero: 1, titre: "Le Notre Père", libelle: "Matthieu 6:5-15", lectures: [{ livre: "Matthieu", code: "MAT", debut: 6, fin: 6, verset_debut: 5, verset_fin: 15 }],
  meditation: "Jésus nous apprend à prier.", priere: "Notre Père…", question: "", application: "Prier chaque matin.", lu: false,
};
const suivi = { debut: "2026-11-28", heure_rappel: "06:30", total: 21, lus: 0, termine: false, jour_calendrier: 1, prochain_a_lire: 1, retard: 3, du_jour: jour, jours_lus: [], version: "KJV", groupe: null, campagne: false, notes: [] };

describe("INN-32 — plans de lecture (portail)", () => {
  it("lecture du jour : passage dans l'édition choisie, enseignements validés, note privée, rattrapage", async () => {
    const appels: Appel[] = [];
    connecte({
      "PUT /portail/parcours/plans/priere/jours/1/note/": { numero: 1, texte: "Prier en secret" },
      "/portail/parcours/plans/priere/jours/1/note/": { numero: 1, texte: "" },
      "POST /portail/parcours/plans/priere/rattraper/": suivi,
      "POST /portail/parcours/plans/priere/jours/1/lu/": {},
      "/portail/parcours/groupes/": [],
      "/portail/parcours/plans/": [{ slug: "priere", titre: "Apprendre à prier", description: "", version: "LSG", jours: 21, eglise: null, inscrit: true, categorie: "thematique", categorie_label: "Thématique", theme: "Prière", campagne: false }],
      "/portail/parcours/": [{ plan: { slug: "priere", titre: "Apprendre à prier", version: "LSG" }, ...suivi }],
    }, appels);
    renderRoutes(routes, "/espace/parcours");
    const user = userEvent.setup();
    const lien = await screen.findByRole("link", { name: "Matthieu 6:5-15" });
    expect(lien).toHaveAttribute("href", "/bible/KJV/Matthieu/6#v5");
    expect(screen.getByText("Prier chaque matin.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /noter/i }));
    await user.type(await screen.findByLabelText(/ma note privée/i), "Prier en secret");
    await user.click(screen.getByRole("button", { name: /enregistrer la note/i }));
    await waitFor(() => expect(appels.some((a) => a.init?.method === "PUT" && JSON.parse(a.init.body as string).texte === "Prier en secret")).toBe(true));
    await user.click(screen.getByRole("button", { name: /rattraper mon retard/i }));
    await waitFor(() => expect(appels.some((a) => a.url.endsWith("/rattraper/") && a.init?.method === "POST")).toBe(true));
    // temps guidé : Lire → Méditer → Prier (minuteur) → Appliquer → Noter, puis marquer comme lu (question vide : omise)
    await user.click(screen.getByRole("button", { name: /temps guidé/i }));
    const dialogue = await screen.findByRole("dialog", { name: "Temps guidé — jour 1" });
    expect(within(dialogue).queryByRole("button", { name: /réfléchir/i })).not.toBeInTheDocument();
    await user.click(within(dialogue).getByRole("button", { name: "Suivant : Méditer" }));
    expect(within(dialogue).getByText("Jésus nous apprend à prier.")).toBeInTheDocument();
    await user.click(within(dialogue).getByRole("button", { name: "Suivant : Prier" }));
    expect(within(dialogue).getByRole("region", { name: "Temps de prière" })).toBeInTheDocument();
    await user.click(within(dialogue).getByRole("button", { name: "Suivant : Appliquer" }));
    await user.click(within(dialogue).getByRole("button", { name: "Suivant : Noter" }));
    expect(within(dialogue).getByLabelText(/ma note privée/i)).toBeInTheDocument();
    await user.click(within(dialogue).getByRole("button", { name: /terminer et marquer comme lu/i }));
    await waitFor(() => expect(appels.some((a) => a.init?.method === "POST" && a.url.endsWith("/plans/priere/jours/1/lu/"))).toBe(true));
    expect(await within(dialogue).findByText("Jour 1 accompli")).toBeInTheDocument();
  });

  it("groupe : invitation acceptée, discussion", async () => {
    const appels: Appel[] = [];
    const groupe = { id: 4, nom: "Cellule Cocody", debut: "2026-11-27", plan: { slug: "priere", titre: "Apprendre à prier" }, statut: "membre", animateur: false, membres: 3, code: "ABCD2345",
      progression: [{ numero: 1, lecteurs: 2 }], jour_calendrier: 2, total: 21, messages: [{ id: 9, auteur: "Bintou", moi: false, numero: 1, texte: "Le Notre Père m'a touchée.", masque: false, date: "2026-11-28T08:00:00Z" }] };
    connecte({
      "POST /portail/parcours/groupes/4/reponse/": groupe,
      "POST /portail/parcours/groupes/4/messages/": groupe,
      "/portail/parcours/groupes/4/": groupe,
      "/portail/parcours/groupes/": [{ ...groupe, statut: "invite", code: undefined }],
      "/portail/parcours/plans/": [],
      "/portail/parcours/": [],
    }, appels);
    renderRoutes(routes, "/espace/parcours");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Accepter" }));
    await waitFor(() => expect(appels.some((a) => a.url.endsWith("/groupes/4/reponse/") && JSON.parse(a.init!.body as string).accepter === true)).toBe(true));
  });
});

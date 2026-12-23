import { focusManager } from "@tanstack/react-query";
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import type { EvenementDetail, Session } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const gestion: Session = { ...session, permissions: { ...session.permissions, "evenements.view": [3], "evenements.update": [3], "evenements.export": [3] } };
const ev: EvenementDetail = {
  id: 5, code: "EV1", titre: "Convention de la moisson", lieu: "Cathédrale", eglise: { id: 3, name: "ABMCI Cocody" }, type: null,
  date_debut: "2026-12-20T09:00:00Z", date_fin: "2026-12-20T12:00:00Z", is_recurrent: false, serie: false, public: false, participants: 0, presents: 0,
  description: "", recurrence_rule: null, end_recurrence: null, parent: null, occurrences: null, qr_code: null, banner: null, droits: { update: true, delete: false },
};
const generaux = { relances_sans_reponse: [1, 3], rappels_acceptes: [10080, 4320, 1440, 180, 30], relances_peut_etre: [2], remerciement: true };
const campagne = (extra: object = {}) => ({
  existe: false, statut: "brouillon", acces: "public", envoi: "immediat", envoi_le: null, organisateur: "", organisateur_defaut: "ABMCI Cocody", modele: null,
  titre: "Invitation · {evenement}", message: "", exhortation_ia: false, versets: [], partage_autorise: true, relances_sans_reponse: null, rappels_acceptes: null,
  relances_peut_etre: null, remerciement: null, message_remerciement: "", lien_medias: "", valide_le: null, envoyee_le: null, annulee_le: null, cibles: [],
  generaux, apercu_notification: { titre: "", message: "" }, evenement_public: false, droits: { gerer: true, exporter: true }, kpis: null, ...extra,
});

describe("Invitations et mobilisation", () => {
  it("aperçu : paragraphes conservés et vraies valeurs de l'événement", async () => {
    const message = "Bonjour {prenom},\n\nRendez-vous le {date} à {heure} :\n- Arbre de Noël\n- Spectacles\n\n{organisateur}";
    mockApi((url) => {
      if (url.endsWith("/console/session/")) return { body: gestion };
      if (url.endsWith("/console/evenements/5/")) return { body: ev };
      if (url.includes("/invitations/versets/")) return { body: { propositions: [] } };
      if (url.endsWith("/console/evenements/5/invitations/")) return { body: campagne({ message, valeurs: { evenement: "Noël de gloire", date: "mercredi 23 décembre 2026", heure: "11:00", lieu: "Cathédrale", assemblee: "ABMCI Cocody" } }) };
      return { body: {} };
    });
    renderRoutes(routes, "/evenements/5?onglet=invitations");
    const apercu = await screen.findByLabelText("Prévisualisation de la notification");
    expect(apercu).toHaveTextContent("Invitation · Noël de gloire");
    const corps = within(apercu).getByText(/Rendez-vous/);
    expect(corps.textContent).toBe("Bonjour Awa,\n\nRendez-vous le mercredi 23 décembre 2026 à 11:00 :\n- Arbre de Noël\n- Spectacles\n\nABMCI Cocody");
    expect(corps).toHaveClass("whitespace-pre-line");
  });

  it("cible un groupe, prévisualise, valide et envoie", async () => {
    const appels: { url: string; body: unknown }[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: gestion };
      if (url.endsWith("/console/evenements/5/")) return { body: ev };
      if (url.includes("/invitations/versets/")) return { body: { propositions: [{ reference: "Jean 4:35", texte: "Levez les yeux, et regardez les champs.", source: "categorie", motif: "Thèmes : Mission" }] } };
      if (url.includes("/invitations/destinataires/")) return { body: [{ type: "groupe", id: 7, libelle: "Jeunesse", detail: "42 membre(s)" }] };
      if (url.includes("/invitations/apercu/")) return { body: { total: 43, membres: 42, externes: 1, externes_desinscrits: 0, externes_deja_membres: 0, doublons: 3, hors_perimetre: 2, nouveaux: 43, deja_invites: 0, cibles: [], par_assemblee: [{ assemblee: "ABMCI Cocody", total: 42 }], echantillon: [{ id: 1, nom: "Awa", assemblee: "ABMCI Cocody" }] } };
      if (url.includes("/invitations/valider/")) {
        appels.push({ url, body: null });
        return { body: { ...campagne({ existe: true, statut: "envoyee" }), nouvelles: 43 } };
      }
      if (url.endsWith("/console/evenements/5/invitations/") && init?.method === "PUT") {
        appels.push({ url, body: JSON.parse(String(init.body)) });
        return { body: campagne({ existe: true, cibles: [{ type: "groupe", id: 7, libelle: "Jeunesse" }] }) };
      }
      if (url.endsWith("/console/evenements/5/invitations/")) return { body: campagne() };
      if (url.includes("/invitations/liste/")) return { body: { count: 0, page: 1, pages: 1, page_size: 25, results: [] } };
      return { body: {} };
    });
    renderRoutes(routes, "/evenements/5?onglet=invitations");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: "Groupes" }));
    await user.click(await screen.findByRole("button", { name: "Ajouter Jeunesse" }));
    expect(screen.getByRole("button", { name: "Retirer Jeunesse" })).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: /Jean 4:35/ }));
    expect(screen.getByLabelText("Prévisualisation de la notification")).toHaveTextContent("Levez les yeux");
    await user.click(screen.getByRole("button", { name: /Aperçu des destinataires/ }));
    expect(await screen.findByText(/3 doublon\(s\) retiré\(s\)/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Valider et envoyer/ }));
    await user.click(await screen.findByRole("button", { name: "Valider" }));
    await waitFor(() => expect(appels.some((a) => a.url.includes("/valider/"))).toBe(true));
    const enregistrement = appels.find((a) => a.body) as { body: { cibles: unknown[]; versets: string[] } };
    expect(enregistrement.body.cibles).toEqual([{ type: "groupe", id: 7 }]);
    expect(enregistrement.body.versets).toEqual(["Jean 4:35"]);
  });

  it("une saisie en cours survit au rechargement de la campagne (retour du focus)", async () => {
    let lectures = 0;
    mockApi((url) => {
      if (url.endsWith("/console/session/")) return { body: gestion };
      if (url.endsWith("/console/evenements/5/")) return { body: ev };
      if (url.includes("/invitations/versets/")) return { body: { propositions: [] } };
      if (url.includes("/invitations/destinataires/")) return { body: [{ type: "groupe", id: 7, libelle: "Jeunesse", detail: "" }] };
      if (url.endsWith("/console/evenements/5/invitations/")) {
        lectures += 1;  // entre-temps, l'ajout d'un externe a créé la campagne côté serveur
        return { body: lectures === 1 ? campagne() : campagne({ existe: true, cibles: [{ type: "externe", id: 1, libelle: "Paul Kra" }] }) };
      }
      return { body: {} };
    });
    renderRoutes(routes, "/evenements/5?onglet=invitations");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: "Groupes" }));
    await user.click(await screen.findByRole("button", { name: "Ajouter Jeunesse" }));
    const avant = lectures;
    act(() => { focusManager.setFocused(false); focusManager.setFocused(true); });
    await waitFor(() => expect(lectures).toBeGreaterThan(avant));
    expect(screen.getByRole("button", { name: "Retirer Jeunesse" })).toBeInTheDocument();
    focusManager.setFocused(undefined);
  });

  it("accueil : le pass scanné enregistre la présence une seule fois", async () => {
    let n = 0;
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return { body: gestion };
      if (url.endsWith("/console/evenements/5/")) return { body: ev };
      if (url.endsWith("/console/evenements/5/pointage/") && init?.method === "POST") {
        n += 1;
        return { body: { ok: true, message: n === 1 ? "Présence enregistrée" : "Déjà pointé", nom: "Paul Kra", type: "externe", deja: n > 1, pointe_le: "2026-12-20T09:05:00Z" } };
      }
      if (url.endsWith("/console/evenements/5/pointage/")) return { body: { membres: 0, externes: n, derniers: [] } };
      return { body: {} };
    });
    renderRoutes(routes, "/evenements/5?onglet=accueil");
    const user = userEvent.setup();
    const champ = await screen.findByLabelText(/Pass \(lecteur/);
    await user.type(champ, "https://abmci.test/pass/abc{enter}");
    expect(await screen.findByRole("status")).toHaveTextContent("Présence enregistrée — Paul Kra");
    await user.type(champ, "https://abmci.test/pass/abc{enter}");
    expect(await screen.findByText(/Premier pointage/)).toBeInTheDocument();
  });
});

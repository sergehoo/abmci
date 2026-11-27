import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import { mockApi, renderRoutes } from "./utils";

describe("Portail : inscription et mot de passe oublié (lot 10)", () => {
  it("la connexion propose la création de compte et la réinitialisation", async () => {
    mockApi(() => undefined);
    renderRoutes(routes, "/connexion?suite=%2Fcampagnes%2Fpuits");
    expect(await screen.findByRole("link", { name: "Créer un compte" })).toHaveAttribute("href", "/inscription?suite=%2Fcampagnes%2Fpuits");
    expect(screen.getByRole("link", { name: "Mot de passe oublié ?" })).toHaveAttribute("href", "/mot-de-passe-oublie");
  });

  it("inscription : erreurs par champ puis confirmation sans connexion automatique", async () => {
    const envois: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.includes("/public/assemblees/")) return { body: [{ id: 3, nom: "ABMCI Cocody", ville: "Abidjan", pasteur: "", position: null, distance_km: null }] };
      if (url.endsWith("/portail/auth/csrf/")) return { body: { detail: "ok" } };
      if (url.endsWith("/portail/auth/inscription/") && init?.method === "POST") {
        const corps = JSON.parse(String(init.body));
        envois.push(corps);
        return envois.length === 1
          ? { status: 400, body: { email: ["Un compte existe déjà avec cette adresse e-mail. Connectez-vous ou réinitialisez votre mot de passe."] } }
          : { status: 201, body: { detail: `Compte créé. Un e-mail de confirmation vient d'être envoyé à ${corps.email}.` } };
      }
      return undefined;
    });
    document.cookie = "csrftoken=jeton";
    renderRoutes(routes, "/inscription");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Prénom"), "Koffi");
    await user.type(screen.getByLabelText("Nom"), "Yao");
    await user.type(screen.getByLabelText("E-mail"), "deja@ex.ci");
    await user.type(screen.getByLabelText("Date de naissance"), "1990-04-12");
    await user.selectOptions(await screen.findByLabelText("Mon assemblée (facultatif)"), "3");
    await user.type(screen.getByLabelText("Mot de passe"), "Portail-2026!");
    await user.type(screen.getByLabelText("Confirmer le mot de passe"), "Portail-2026!");
    await user.click(screen.getByRole("button", { name: /créer mon compte/i }));
    expect(await screen.findByText(/Un compte existe déjà/)).toBeInTheDocument();
    expect(screen.getByLabelText("E-mail")).toHaveAttribute("aria-invalid", "true");
    expect(envois[0]).toMatchObject({ first_name: "Koffi", eglise: 3, birthdate: "1990-04-12" });
    expect(envois[0]).not.toHaveProperty("phone");

    await user.clear(screen.getByLabelText("E-mail"));
    await user.type(screen.getByLabelText("E-mail"), "nouveau@ex.ci");
    await user.click(screen.getByRole("button", { name: /créer mon compte/i }));
    expect(await screen.findByRole("heading", { name: "Vérifiez votre boîte e-mail" })).toBeInTheDocument();
    expect(screen.getByText(/envoyé à nouveau@ex.ci/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Aller à la connexion" })).toHaveAttribute("href", "/connexion");
  });

  it("mot de passe oublié : message neutre après l'envoi", async () => {
    let corps: unknown = null;
    mockApi((url, init) => {
      if (url.endsWith("/portail/auth/mot-de-passe-oublie/") && init?.method === "POST") {
        corps = JSON.parse(String(init.body));
        return { body: { detail: "Si un compte correspond à cette adresse, un e-mail de réinitialisation vient d'être envoyé." } };
      }
      return undefined;
    });
    document.cookie = "csrftoken=jeton";
    renderRoutes(routes, "/mot-de-passe-oublie");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("E-mail du compte"), "awa@ex.ci");
    await user.click(screen.getByRole("button", { name: /envoyer le lien/i }));
    expect(await screen.findByText(/Si un compte correspond/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Retour à la connexion" })).toHaveAttribute("href", "/connexion");
    expect(corps).toEqual({ email: "awa@ex.ci" });
  });
});

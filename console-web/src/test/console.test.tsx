import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import { can } from "@/lib/permissions";
import type { DashboardData } from "@/lib/types";
import { mockApi, renderRoutes, session } from "./utils";

const dashboard: DashboardData = {
  filters: { periode: 30, periodes: [7, 30, 90, 365], eglise: null, departement: null, eglises: [{ id: 3, name: "ABMCI Cocody" }], departements: [] },
  kpis: [
    { code: "effectif", label: "Fidèles", value: 1284, href: null },
    { code: "nouveaux", label: "Nouveaux fidèles", value: 12, previous: 10 },
    { code: "dons", label: "Dons reçus", value: 250000, unit: "XOF", previous: 0, hint: "4 don(s) confirmé(s)" },
  ],
  series: {
    mois: ["2025-12", "2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"],
    courbes: [{ code: "nouveaux", label: "Nouveaux fidèles", values: [1, 2, 0, 4, 3, 5, 2, 1, 0, 6, 3, 12] }],
  },
  alerts: [{ level: "critical", message: "2 signalement(s) critique(s) ouvert(s)", href: null }],
  activities: [{ type: "fidele", label: "Nouveau fidèle", detail: "Jean Yao", context: "ABMCI Cocody", date: "2026-11-20T10:00:00Z", href: null }],
};

describe("permissions", () => {
  it("lit la portée renvoyée par le serveur", () => {
    expect(can(session, "fideles.view")).toBe(true);
    expect(can(session, "fideles.view", 3)).toBe(true);
    expect(can(session, "fideles.view", 4)).toBe(false);
    expect(can(session, "finances.view")).toBe(false);
    expect(can({ ...session, permissions: { "fideles.view": "all" } }, "fideles.view", 99)).toBe(true);
    expect(can(undefined, "fideles.view")).toBe(false);
  });
});

describe("connexion", () => {
  it("valide le formulaire, envoie le jeton CSRF et affiche l'erreur du serveur", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    mockApi((url, init) => {
      calls.push({ url, init });
      if (url.endsWith("/console/session/")) return { status: 403, body: { detail: "Non authentifié." } };
      if (url.endsWith("/console/auth/csrf/")) {
        document.cookie = "csrftoken=jeton123; path=/";
        return { body: { detail: "ok" } };
      }
      if (url.endsWith("/console/auth/login/")) return { status: 403, body: { detail: "Ce compte n'a pas accès à l'administration." } };
      return { status: 404 };
    });
    renderRoutes(routes, "/");
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: /se connecter/i }));
    expect(await screen.findByText("Saisissez votre e-mail ou identifiant.")).toBeInTheDocument();

    await user.type(screen.getByLabelText(/e-mail ou identifiant/i), "awa@example.com");
    await user.type(screen.getByLabelText(/mot de passe/i), "secret");
    await user.click(screen.getByRole("button", { name: /se connecter/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Ce compte n'a pas accès à l'administration.");
    const login = calls.find((c) => c.url.endsWith("/console/auth/login/"))!;
    expect((login.init?.headers as Record<string, string>)["X-CSRFToken"]).toBe("jeton123");
    expect(JSON.parse(login.init?.body as string)).toEqual({ email: "awa@example.com", password: "secret" });
  });
});

describe("console connectée", () => {
  it("affiche la navigation autorisée et le tableau de bord réel", async () => {
    const requested: string[] = [];
    mockApi((url) => {
      requested.push(url);
      if (url.endsWith("/console/session/")) return { body: session };
      if (url.includes("/console/dashboard/")) return { body: dashboard };
      return { status: 404 };
    });
    renderRoutes(routes, "/");

    expect(await screen.findByRole("heading", { name: "Tableau de bord" })).toBeInTheDocument();
    expect(await screen.findByText("1 284")).toBeInTheDocument();
    expect(screen.getByText("+20 %", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("2 signalement(s) critique(s) ouvert(s)")).toBeInTheDocument();
    expect(screen.getByText("Jean Yao")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /nouveaux fidèles par mois/i })).toBeInTheDocument();

    // Assemblée unique : le périmètre est fixé et transmis au serveur
    await waitFor(() => expect(requested.some((u) => u.includes("eglise=3"))).toBe(true));

    // Module de l'ancien back-office : lien de navigation complète (coexistence)
    const nav = screen.getAllByRole("navigation", { name: "Navigation principale" })[0];
    await userEvent.setup().click(within(nav).getByRole("button", { name: /fidèles/i }));
    expect(within(nav).getByRole("link", { name: /référentiel/i })).toHaveAttribute("href", "/membres/");
    expect(within(nav).queryByText(/finances/i)).not.toBeInTheDocument();
  });

  it("propose de réessayer quand le tableau de bord échoue", async () => {
    mockApi((url) => {
      if (url.endsWith("/console/session/")) return { body: session };
      return { status: 500, body: {} };
    });
    renderRoutes(routes, "/");
    expect(await screen.findByText(/le serveur ne répond pas correctement/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /réessayer/i })).toBeInTheDocument();
  });
});

describe("déconnexion", () => {
  it("revient à l'écran de connexion et oublie les données", async () => {
    let connecte = true;
    mockApi((url, init) => {
      if (url.endsWith("/console/session/")) return connecte ? { body: session } : { status: 403, body: {} };
      if (url.endsWith("/console/auth/logout/") && init?.method === "POST") {
        connecte = false;
        return { status: 204 };
      }
      if (url.includes("/console/dashboard/")) return { body: dashboard };
      return { status: 404 };
    });
    renderRoutes(routes, "/");
    const user = userEvent.setup();
    await screen.findByText("1 284");
    await user.click(screen.getByRole("button", { name: /compte : awa koné/i }));
    await user.click(await screen.findByRole("menuitem", { name: /se déconnecter/i }));
    expect(await screen.findByLabelText(/e-mail ou identifiant/i)).toBeInTheDocument();
    expect(screen.queryByText("1 284")).not.toBeInTheDocument();
  });
});

describe("accès transitoire", () => {
  const sansRole = (is_superuser: boolean) => ({
    ...session,
    legacy_access: true,
    user: { ...session.user, is_superuser },
  });

  it("un super-utilisateur sans rôle est guidé vers ses attributions", async () => {
    mockApi((url) => {
      if (url.endsWith("/console/session/")) return { body: sansRole(true) };
      return { status: 404 };
    });
    renderRoutes(routes, "/");
    const lien = await screen.findByRole("link", { name: "Attribuez-vous un rôle" });
    expect(lien).toHaveAttribute("href", "/parametres/attributions");
    expect(screen.queryByText(/Demandez à un super-administrateur/)).not.toBeInTheDocument();
  });

  it("rôle « Super administrateur » seul : explication et lien vers les attributions (jamais une console vide)", async () => {
    mockApi((url) => {
      if (url.endsWith("/console/session/"))
        return { body: { ...session, legacy_access: false, user: { ...session.user, is_superuser: true },
          permissions: { "dashboard.view": "all", "parametres.view": "all", "parametres.manage": "all" } } };
      return { status: 404 };
    });
    renderRoutes(routes, "/");
    const lien = await screen.findByRole("link", { name: "Ajoutez-vous un rôle d'administration" });
    expect(lien).toHaveAttribute("href", "/parametres/attributions");
    expect(screen.getByText(/n'ouvre ni les\s+fidèles, ni la pastorale, ni les finances/)).toBeInTheDocument();
  });

  it("un autre compte sans rôle est invité à le demander", async () => {
    mockApi((url) => {
      if (url.endsWith("/console/session/")) return { body: sansRole(false) };
      return { status: 404 };
    });
    renderRoutes(routes, "/");
    expect(await screen.findByText(/Demandez à un\s+super-administrateur/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Attribuez-vous un rôle" })).not.toBeInTheDocument();
  });
});

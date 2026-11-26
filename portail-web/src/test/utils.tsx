import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { createMemoryRouter, type RouteObject } from "react-router";
import { RouterProvider } from "react-router/dom";
import { vi } from "vitest";
import { ToastProvider } from "@/components/ui/toast";

type Handler = (url: string, init?: RequestInit) => { status?: number; body?: unknown } | undefined;

/** Simule l'API : chaque appel fetch passe par `handler` ; session anonyme et accueil vide par défaut. */
export function mockApi(handler: Handler) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const r = handler(url, init) ??
      (url.endsWith("/portail/session/")
        ? { body: { membre: null } }
        : url.endsWith("/public/accueil/")
          ? { body: accueilVide }
          : { status: 404, body: { detail: "Introuvable." } });
    const status = r.status ?? 200;
    return new Response(status === 204 ? null : JSON.stringify(r.body ?? {}), { status, headers: { "Content-Type": "application/json" } });
  });
}

export const accueilVide = {
  verset: null,
  evenements: [],
  formations: [],
  pages: [],
  chiffres: { assemblees: 0, evenements_a_venir: 0 },
  application: { android: null, ios: null },
  predications: [],
  mediatheque: null,
  contact: { email: null, telephone: null, adresse: null, facebook: null, youtube: null },
  apercu: false,
};

export function renderRoutes(routes: RouteObject[], path = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  return {
    router,
    ...render(
      <QueryClientProvider client={client}>
        <ToastProvider>
          <RouterProvider router={router} />
        </ToastProvider>
      </QueryClientProvider>,
    ),
  };
}

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { createMemoryRouter, type RouteObject } from "react-router";
import { RouterProvider } from "react-router/dom";
import { vi } from "vitest";
import { ToastProvider } from "@/components/ui/toast";
import type { Session } from "@/lib/types";

export const session: Session = {
  user: { id: 1, name: "Awa Koné", email: "awa@example.com", initials: "AK", is_superuser: false },
  legacy_access: false,
  permissions: { "dashboard.view": [3], "fideles.view": [3] },
  national: false,
  eglises: [{ id: 3, name: "ABMCI Cocody" }],
  flags: { prieres: true },
  navigation: [
    { code: "dashboard", label: "Tableau de bord", icon: "layout-dashboard", items: [{ label: "Vue générale", kind: "spa", href: "/" }] },
    {
      code: "fideles",
      label: "Fidèles",
      icon: "users",
      items: [{ label: "Référentiel", kind: "legacy", href: "/membres/" }],
    },
  ],
  legacy_backoffice_url: "/",
};

type Handler = (url: string, init?: RequestInit) => { status?: number; body?: unknown };

/** Simule l'API v2 : chaque appel fetch passe par `handler`. */
export function mockApi(handler: Handler) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const { status = 200, body } = handler(url, init);
    return new Response(status === 204 ? null : JSON.stringify(body ?? {}), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  });
}

export function renderRoutes(routes: RouteObject[], path = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </QueryClientProvider>,
  );
}

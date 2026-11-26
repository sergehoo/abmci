import { Loader2 } from "lucide-react";
import { Link, type RouteObject } from "react-router";
import { AppShell } from "@/components/layout/AppShell";
import { RequireSession } from "@/features/auth/RequireSession";
import { useSession } from "@/features/auth/session";

function Shell() {
  const { data } = useSession();
  return data ? <AppShell session={data} /> : null; // RequireSession garantit la session
}

function NotFound() {
  return (
    <div className="mx-auto max-w-md py-16 text-center">
      <h1 className="text-lg font-semibold">Page introuvable</h1>
      <p className="mt-2 text-sm text-muted">Cette page n'existe pas ou n'a pas encore été migrée.</p>
      <Link to="/" className="mt-4 inline-block text-sm text-primary underline-offset-2 hover:underline">
        Retour au tableau de bord
      </Link>
    </div>
  );
}

function Chargement() {
  return (
    <div className="grid h-full place-items-center" aria-busy="true">
      <Loader2 className="size-6 animate-spin text-subtle" aria-label="Chargement" />
    </div>
  );
}

export const routes: RouteObject[] = [
  {
    HydrateFallback: Chargement, // affiché pendant le chargement d'une page à la demande
    children: [
      // Pages chargées à la demande : le formulaire (zod) et le tableau de bord ne pèsent que lorsqu'ils servent
      { path: "/connexion", lazy: () => import("@/features/auth/LoginPage").then((m) => ({ Component: m.LoginPage })) },
      {
        element: <RequireSession />,
        children: [
          {
            element: <Shell />,
            children: [
              {
                index: true,
                lazy: () => import("@/features/dashboard/DashboardPage").then((m) => ({ Component: m.DashboardPage })),
              },
              { path: "*", element: <NotFound /> },
            ],
          },
        ],
      },
    ],
  },
];

import "./index.css";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { registerSW } from "virtual:pwa-register";
import { routes } from "./app/routes";
import { ToastProvider } from "./components/ui/toast";
import { ApiError } from "./lib/api";
import { seanceActive } from "./features/salons/salle";

// Nouvelle version du portail : appliquée seulement hors séance de prière et quand l'onglet est masqué
// (rechargement invisible) ; sinon l'ancienne version reste servie par son service worker.
let miseAJourEnAttente = false;
const appliquerMiseAJour = registerSW({ onNeedRefresh: () => { miseAJourEnAttente = true; } });
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden" && miseAJourEnAttente && !seanceActive()) void appliquerMiseAJour();
});

// Thème clair/sombre selon le système
const sombre = window.matchMedia("(prefers-color-scheme: dark)");
const appliquer = () => document.documentElement.classList.toggle("dark", sombre.matches);
appliquer();
sombre.addEventListener("change", appliquer);

const client = new QueryClient({
  defaultOptions: {
    queries: {
      retry: (n, e) => !(e instanceof ApiError && e.status >= 400 && e.status < 500) && n < 2,
      refetchOnWindowFocus: false,
    },
  },
});
const router = createBrowserRouter(routes, { basename: "/portail" });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </QueryClientProvider>
  </StrictMode>,
);

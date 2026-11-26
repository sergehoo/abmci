import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { ToastProvider } from "./components/ui/toast";
import { PwaUpdate } from "./app/PwaUpdate";
import { routes } from "./app/routes";
import "./index.css";

// Thème mémorisé appliqué avant le premier rendu (aussi sur la page de connexion)
try {
  const t = localStorage.getItem("console.theme");
  const dark = t === "dark" || (!t && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.classList.toggle("dark", dark);
} catch {
  /* préférence indisponible */
}

const queryClient = new QueryClient({
  defaultOptions: { queries: { refetchOnWindowFocus: true, staleTime: 30_000 } },
});

const router = createBrowserRouter(routes, { basename: "/console" });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
      <PwaUpdate />
    </QueryClientProvider>
  </StrictMode>,
);

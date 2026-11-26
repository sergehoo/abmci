import "./index.css";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { routes } from "./app/routes";
import { ToastProvider } from "./components/ui/toast";
import { ApiError } from "./lib/api";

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

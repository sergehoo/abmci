/// <reference types="vitest/config" />
import { fileURLToPath, URL } from "node:url";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";

// Django sert la build sous /console/ ; en développement, tout le reste (API, ancien back-office,
// /static, /media, /admin) est relayé vers le serveur Django local pour garder la même origine
// (cookies de session + CSRF).
const DJANGO = process.env.DJANGO_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  base: "/console/",
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: "prompt",
      injectRegister: false,
      includeAssets: ["icons/favicon-64.png", "icons/apple-touch-icon.png"],
      manifest: {
        id: "/console/",
        name: "Alliance Connect — Administration",
        short_name: "AC Admin",
        description: "Administration Alliance Connect (ABMCI)",
        lang: "fr",
        start_url: "/console/",
        scope: "/console/",
        display: "standalone",
        background_color: "#ffffff",
        theme_color: "#3730A3",
        icons: [
          { src: "icons/icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "icons/icon-512.png", sizes: "512x512", type: "image/png" },
          { src: "icons/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ],
      },
      workbox: {
        // Coquille applicative uniquement : aucune réponse d'API (données personnelles, pastorales,
        // financières) n'est mise en cache (cahier des charges §5.6).
        globPatterns: ["**/*.{js,css,html,png,svg,woff2,webmanifest}"],
        // Polices : seuls les jeux latins sont pré-chargés (les autres restent servis à la demande)
        globIgnores: ["**/inter-{cyrillic,cyrillic-ext,greek,greek-ext,vietnamese}-*.woff2"],
        navigateFallback: "index.html",
        navigateFallbackAllowlist: [/^\/console\//],
        runtimeCaching: [],
        cleanupOutdatedCaches: true,
      },
    }),
  ],
  server: {
    port: 5173,
    proxy: {
      "^/(?!console(/|$)).*": { target: DJANGO, changeOrigin: false },
    },
  },
  build: { outDir: "dist", sourcemap: false },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
    // Tests d'interface lourds (jsdom + saisies) : moins de processus simultanés et marge de temps, pour ne plus
    // dépasser le délai quand la machine est chargée (échecs intermittents constatés en recette finale)
    maxWorkers: 4,
    testTimeout: 30000,
  },
});

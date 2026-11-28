/// <reference types="vitest/config" />
import { fileURLToPath, URL } from "node:url";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";

// Django sert la build sous /portail/ (avec balises SEO injectées) ; en développement, l'API et /media
// sont relayées vers le serveur Django local (même origine : cookie de session + CSRF).
const DJANGO = process.env.DJANGO_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  base: "/portail/",
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      // Mise à jour différée : la nouvelle version attend (l'ancienne continue de servir ses fragments en cache) et
      // ne s'applique qu'hors séance de prière, onglet masqué (src/main.tsx) — une séance active n'est jamais coupée.
      registerType: "prompt",
      injectRegister: false,
      includeAssets: ["icons/favicon-64.png", "icons/apple-touch-icon.png", "icons/og-image.png"],
      manifest: {
        id: "/portail/",
        name: "ABMCI — Alliance Connect",
        short_name: "ABMCI",
        description: "Assemblées, événements, formations et Bible de l'ABMCI",
        lang: "fr",
        start_url: "/portail/",
        scope: "/portail/",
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
        globPatterns: ["**/*.{js,css,html,png,svg,woff2,webmanifest}"],
        globIgnores: ["**/inter-{cyrillic,cyrillic-ext,greek,greek-ext,vietnamese}-*.woff2", "icons/og-image.png"],
        navigateFallback: "index.html",
        navigateFallbackAllowlist: [/^\/portail\//],
        navigateFallbackDenylist: [/^\/portail\/sitemap\.xml$/],
        // Seules les données publiques sont gardées hors ligne ; l'espace membre (/api/v2/portail/) jamais.
        runtimeCaching: [
          {
            urlPattern: ({ url }) =>
              (url.pathname.startsWith("/api/v2/public/") && !url.pathname.includes("/invitations/")) ||
              url.pathname.startsWith("/api/v2/mediatheque/") ||
              (url.pathname.startsWith("/api/v2/campagnes/") && !url.pathname.endsWith("/don/")),
            handler: "NetworkFirst",
            options: {
              cacheName: "portail-public",
              networkTimeoutSeconds: 6,
              expiration: { maxEntries: 300, maxAgeSeconds: 7 * 24 * 3600 },
            },
          },
        ],
        cleanupOutdatedCaches: true,
      },
    }),
  ],
  server: {
    port: 5174,
    proxy: {
      "^/(api|media|static|robots\\.txt)(/|$)": { target: DJANGO, changeOrigin: false },
      "/ws": { target: DJANGO.replace(/^http/, "ws"), ws: true },
    },
  },
  build: { outDir: "dist", sourcemap: false },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
    testTimeout: 15000,
  },
});

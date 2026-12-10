/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { VitePWA } from "vite-plugin-pwa";

// In development the API runs on :8000 and Vite passes /api to it, so the page and the API
// share one origin, as they do in production (one container serves both).
const api = { "/api": { target: process.env.VITE_API ?? "http://127.0.0.1:8000" } };

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: "autoUpdate",
      includeAssets: ["icon.svg"],
      manifest: {
        name: "Rehearse",
        short_name: "Rehearse",
        description: "Solve exam questions on paper and get them marked step by step.",
        theme_color: "#312e81",
        background_color: "#fafaf7",
        display: "standalone",
        start_url: "/",
        scope: "/",
        icons: [
          { src: "icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png" },
        ],
      },
      workbox: {
        navigateFallback: "/index.html",
        // Never answer the API from the cache: marks and sign-in must be current.
        navigateFallbackDenylist: [/^\/api\//],
      },
    }),
  ],
  server: { port: 5173, proxy: api },
  preview: { port: 4173, proxy: api },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test-setup.ts"],
    globals: true,
  },
});

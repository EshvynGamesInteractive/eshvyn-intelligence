/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "node:path";

export default defineConfig({
  // GitHub Pages serves the site under /<repo>/; set VITE_BASE=/<repo>/ when building for it.
  base: process.env.VITE_BASE || "/",
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "src"),
      "@eshvyn/shared": path.resolve(__dirname, "../../packages/shared/src"),
      "@eshvyn/charts": path.resolve(__dirname, "../../packages/charts/src"),
    },
  },
  server: {
    host: true,
    port: 5173,
    // Same-origin API in dev so the httpOnly session cookie just works.
    proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: false } },
  },
  test: { environment: "jsdom", setupFiles: ["./src/test/setup.ts"], globals: true },
});

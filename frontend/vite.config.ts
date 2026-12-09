/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In Docker the API is the `backend` service; outside Docker it is localhost.
const apiTarget = process.env.VITE_API_PROXY_TARGET ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: true,
    port: 5173,
    strictPort: true,
    // Windows/macOS bind mounts do not deliver file events into containers.
    watch: { usePolling: process.env.CHOKIDAR_USEPOLLING === "true", interval: 300 },
    // Same-origin API in development: no CORS, and the WebSocket Origin matches.
    proxy: { "/api": { target: apiTarget, ws: true } },
  },
  preview: { port: 4173, strictPort: true },
  build: { sourcemap: false, target: "es2023" },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
    restoreMocks: true,
  },
});

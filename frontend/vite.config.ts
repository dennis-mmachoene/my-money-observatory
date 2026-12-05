/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // In development the API runs on port 8000; the browser talks to it through this proxy,
    // so no CORS setup is needed locally.
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  build: {
    sourcemap: false,
    rollupOptions: {
      output: {
        // Big libraries in their own files: they change rarely, so browsers keep them cached across app updates.
        manualChunks(id) {
          if (!id.includes("node_modules")) return undefined;
          if (/recharts|d3-|victory-vendor/.test(id)) return "charts";
          if (/react-dom|react-router|scheduler|@tanstack/.test(id)) return "react";
          return "vendor";
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});

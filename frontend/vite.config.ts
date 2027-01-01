import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In development the portal API runs on the backend (port 8000); in production Caddy
// serves the built files and forwards /api to the backend on the same origin.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: { "/api": "http://localhost:8000" },
    // A type-check rewrites *.tsbuildinfo; without this Vite reloads every open page.
    watch: { ignored: ["**/*.tsbuildinfo"] },
  },
});

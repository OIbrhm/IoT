import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the API runs separately: uv run python -m gateway.server --dev
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8765",
      "/ws": { target: "ws://127.0.0.1:8765", ws: true },
    },
  },
});

import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // En desarrollo (npm run dev), lo que empieza por /api va a la API en C#.
  server: { host: "127.0.0.1", port: 5173, proxy: { "/api": "http://127.0.0.1:5080" } },
  // Compilado, lo sirve la propia API: una sola dirección.
  build: { outDir: "../api/RagForge.Api/wwwroot", emptyOutDir: true, assetsInlineLimit: 0 },
  test: { environment: "jsdom" },
});

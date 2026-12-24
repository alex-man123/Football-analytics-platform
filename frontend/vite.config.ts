import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    // The browser talks only to Vite, which forwards /api to FastAPI. No CORS needed.
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});

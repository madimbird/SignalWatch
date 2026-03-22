import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // Match the Uvicorn port. Use 8010 if 8000 is blocked on Windows (e.g. Hyper-V reserved range).
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8010",
        changeOrigin: true,
      },
      "/ws": {
        target: "ws://127.0.0.1:8010",
        ws: true,
        changeOrigin: true,
      },
    },
  },
});

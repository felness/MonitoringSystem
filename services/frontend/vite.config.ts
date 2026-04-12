import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "path";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 3000,
    proxy: {
      "/api": {
        target: process.env.VITE_API_TARGET || "http://localhost:8001",
        changeOrigin: true,
      },
      "/dashboard": {
        target: process.env.VITE_DASHBOARD_TARGET || "http://localhost:8004",
        changeOrigin: true,
        rewrite: (path: string) => path.replace(/^\/dashboard/, ""),
      },
      "/alerting": {
        target: process.env.VITE_ALERTING_TARGET || "http://localhost:8005",
        changeOrigin: true,
        rewrite: (path: string) => path.replace(/^\/alerting/, ""),
        ws: true,
      },
    },
  },
});

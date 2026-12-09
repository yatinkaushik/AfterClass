import path from "path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const apiPort = process.env.AFTERCLASS_API_PORT ?? "8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 5173,
    host: "127.0.0.1",
    fs: { allow: [path.resolve(__dirname)] },
    watch: { ignored: /(^|[/\\])(playwright-report|test-results)([/\\]|$)/ },
    proxy: {
      "/api": {
        ws: true,
        target: `http://127.0.0.1:${apiPort}`,
        changeOrigin: true,
      },
      "/uploads": {
        target: `http://127.0.0.1:${apiPort}`,
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: "./tests/setup.ts",
    include: ["tests/**/*.test.{ts,tsx}"],
  },
});

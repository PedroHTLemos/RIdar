/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  // VITE_SITE_URL é opcional: com ela, og:image vira URL absoluta; sem ela, fica relativa.
  const env = loadEnv(mode, ".", "VITE_");
  const site = (env.VITE_SITE_URL ?? "").replace(/\/$/, "");
  return {
    plugins: [
      react(),
      tailwindcss(),
      {
        name: "ridar-site-url",
        transformIndexHtml: (html) => html.replaceAll("__SITE_URL__", site),
      },
    ],
    server: { port: 5173 },
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
    },
  };
});

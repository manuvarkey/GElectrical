// SPDX-License-Identifier: GPL-3.0-or-later
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";
import { defaultClientConditions } from "vite";
import vue from "@vitejs/plugin-vue";
import { quasar, transformAssetUrls } from "@quasar/vite-plugin";
import { backendBridge } from "./vite/backendBridge.ts";

export default defineConfig({
  plugins: [vue({ template: { transformAssetUrls } }), quasar({ sassVariables: false }), backendBridge()],
  // "source" resolves @kavilgroup/engineering-ui to its sources during development,
  // so the workspace needs no library build before `npm run dev`.
  resolve: { conditions: ["source", ...defaultClientConditions] },
  server: {
    host: "127.0.0.1",
    port: 1420,
    strictPort: true,
    // Transform the app and its imports when the dev server starts (during
    // `tauri dev` while the shell still compiles), not on the window's first load
    warmup: { clientFiles: ["./src/main.ts"] },
  },
  build: {
    target: "es2022",
    rolldownOptions: {
      // schematic-poc.html: M7 schematic editor proof of concept (both candidates)
      input: {
        main: fileURLToPath(new URL("index.html", import.meta.url)),
        "schematic-poc": fileURLToPath(new URL("schematic-poc.html", import.meta.url)),
      },
    },
  },
  test: {
    environment: "happy-dom",
    include: ["src/**/*.spec.ts"],
    server: { deps: { inline: ["quasar"] } },
  },
});

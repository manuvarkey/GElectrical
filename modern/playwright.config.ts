// SPDX-License-Identifier: GPL-3.0-or-later
// Playwright workflows of the shell against the real Python backend (M9).
// The Vite dev server runs with the backend bridge (vite/backendBridge.ts),
// which replaces only the Tauri transport (frontend.md §8). Needs pixi on
// PATH (or GELECTRICAL_BACKEND_CMD) and `npx playwright install chromium-headless-shell`.
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig, devices } from "@playwright/test";

const port = 1431;
const userData = process.env.GELECTRICAL_USER_DATA_DIR ?? mkdtempSync(join(tmpdir(), "gelectrical-e2e-"));
process.env.GELECTRICAL_USER_DATA_DIR = userData;

export default defineConfig({
  testDir: "e2e",
  outputDir: process.env.GELECTRICAL_E2E_OUTPUT ?? join(tmpdir(), "gelectrical-e2e-results"),
  timeout: 180_000,
  expect: { timeout: 30_000 },
  // One backend process serves every test: run them one at a time
  workers: 1,
  fullyParallel: false,
  retries: 0,
  reporter: process.env.CI ? [["list"], ["github"]] : "list",
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    viewport: { width: 1440, height: 900 },
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
  webServer: {
    // --bypass-lock: allows a separate `npm run dev` server to keep running
    command: `npx vite --host 127.0.0.1 --port ${port} --strictPort --bypass-lock`,
    url: `http://127.0.0.1:${port}`,
    reuseExistingServer: false,
    timeout: 120_000,
    env: { GELECTRICAL_USER_DATA_DIR: userData, GELECTRICAL_BRIDGE: "1" },
  },
});

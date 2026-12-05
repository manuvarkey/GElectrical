// SPDX-License-Identifier: GPL-3.0-or-later
// Helpers of the M9 workflows: user actions through the shell, plus direct
// backend requests through the dev bridge for set-up and for reading the
// document structure (never for the actions under test).
import { existsSync, readFileSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, type APIRequestContext, type Page } from "@playwright/test";

export const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");

export const SAMPLES = [
  { name: "sample__sample", file: "sample_files/sample.gepro" },
  {
    name: "sample__kerala_inspectorate_sample",
    file: "sample_files/short_circuit_calculation_kerala_insp/kerala_inspectorate_sample.gepro",
  },
  { name: "sample__voltage_test", file: "sample_files/cable_voltage_drop_test/voltage_test.gepro" },
];

/** Settings of the baseline `pf_bal` mode (tests/services/test_analysis_baseline.py). */
export const PF_BAL = {
  run_diagnostics: true,
  run_powerflow: true,
  pf_method: "Power flow",
  power_flow_3ph: false,
  run_sc_sym: true,
  run_sc_gf: true,
};

export async function backend<T>(
  request: APIRequestContext,
  method: string,
  params: Record<string, unknown> = {},
  session?: string,
): Promise<T> {
  const response = await request.post("/__backend/request", { data: { method, params, session } });
  const reply = (await response.json()) as { result?: T; error?: { code: string; message: string } };
  if (reply.error) throw new Error(`${method}: ${reply.error.code} ${reply.error.message}`);
  return reply.result as T;
}

/** Closes every backend session so that each test starts with one new project. */
export async function resetBackend(request: APIRequestContext) {
  const list = await backend<{ sessions: { session: string }[] }>(request, "session.list");
  for (const { session } of list.sessions) await backend(request, "session.close", { session });
}

export async function activeSession(request: APIRequestContext): Promise<string> {
  const list = await backend<{ active: string | null }>(request, "session.list");
  if (!list.active) throw new Error("No active session");
  return list.active;
}

export async function startApp(page: Page) {
  await resetBackend(page.request);
  // Sheets open fitted (default 120 %), so drawing coordinates stay on screen
  await backend(page.request, "settings.set_view", { values: { drawing_zoom: 0 } });
  await page.goto("/");
  await expect(statusBar(page)).toContainText("Nothing selected");
  await expect(page.getByTestId("schematic")).toBeVisible();
}

export function statusBar(page: Page) {
  return page.locator('footer[aria-label="Status bar"]');
}

export async function ribbon(page: Page, tab: string, command: string) {
  await page.getByRole("tablist", { name: "GElectrical ribbon" }).getByRole("tab", { name: tab, exact: true }).click();
  await page.locator(`.eui-ribbon [data-command="${command}"]`).click();
}

/** A common action of the header bar (New, Open, Save, Undo, Redo, …). */
export async function header(page: Page, command: string) {
  await page.locator(`.eui-header-bar [data-command="${command}"]`).click();
}

/** A command of the application menu. */
export async function appMenu(page: Page, command: string) {
  await page.getByRole("button", { name: "Application menu" }).click();
  await page.locator(`[role="menu"] [data-menu-command="${command}"]`).click();
}

export async function answerPath(page: Page, path: string) {
  const input = page.getByTestId("path-input");
  await expect(input).toBeVisible();
  await input.fill(path);
  await input.press("Enter");
  await expect(input).toBeHidden();
}

export async function openProject(page: Page, file: string) {
  await header(page, "open");
  await page.getByRole("button", { name: "Other projects…" }).click();
  await answerPath(page, join(ROOT, file));
  const name = file.split("/").pop()!;
  await expect(page).toHaveTitle(`${name} – GElectrical`);
}

export async function waitForNotice(page: Page, title: string | RegExp) {
  await expect(page.getByRole("region", { name: "Notifications" })).toContainText(title, { timeout: 120_000 });
}

export function fileSize(path: string): number {
  return existsSync(path) ? statSync(path).size : 0;
}

export interface BaselineField {
  value: unknown;
  unit?: string;
  decimal?: number;
  type?: string;
}

export function baseline(name: string, artefact: string): Record<string, Record<string, unknown>> {
  return JSON.parse(readFileSync(join(ROOT, "tests", "baseline", name, "pf_bal", artefact), "utf-8")) as Record<
    string,
    Record<string, unknown>
  >;
}

/** Displayed number (first token of a cell such as "0.0941 MW"). */
export function displayedNumber(text: string): number {
  return Number.parseFloat(text.trim().split(/\s+/)[0] ?? "");
}

/** The display rounds to `decimal` places; allow that plus the baseline's relative tolerance. */
export function matches(displayed: number, expected: number, decimal: number): boolean {
  const rounding = 0.5 * 10 ** -decimal;
  return Math.abs(displayed - expected) <= rounding * 1.0001 + 1e-6 * Math.abs(expected) + 1e-12;
}

/** Sets a Quasar toggle of the analysis settings dialog. */
export async function setToggle(page: Page, testId: string, value: boolean) {
  const toggle = page.getByTestId(testId);
  if ((await toggle.getAttribute("aria-checked")) !== String(value)) await toggle.click();
  await expect(toggle).toHaveAttribute("aria-checked", String(value));
}

export interface AnalysisOptions {
  diagnostics?: boolean;
  powerflow?: boolean;
  method?: "Power flow" | "Power flow with diversity" | "Time series";
  threePhase?: boolean;
  scSym?: boolean;
  scGf?: boolean;
  /** Export results to this folder (F06); `false` turns export off. */
  exportFolder?: string | false;
}

/** Runs the analysis through the analysis settings dialog (E01, F5). */
export async function runAnalysis(page: Page, options: AnalysisOptions = {}) {
  await ribbon(page, "Analysis", "analyse");
  const dialog = page.getByRole("dialog", { name: "Analysis settings" });
  await expect(dialog).toBeVisible();
  const toggles: [keyof AnalysisOptions, string][] = [
    ["diagnostics", "analysis-diagnostics"],
    ["powerflow", "analysis-powerflow"],
    ["threePhase", "analysis-three-phase"],
    ["scSym", "analysis-sc-sym"],
    ["scGf", "analysis-sc-gf"],
  ];
  for (const [key, testId] of toggles) {
    const value = options[key];
    if (typeof value === "boolean") await setToggle(page, testId, value);
  }
  if (options.method) {
    await page.getByTestId("analysis-pf-method").click();
    await page.getByRole("option", { name: options.method, exact: true }).click();
  }
  if (options.exportFolder === false) await setToggle(page, "analysis-export", false);
  else if (options.exportFolder) {
    await setToggle(page, "analysis-export", true);
    await page.getByTestId("analysis-folder").locator("input").fill(options.exportFolder);
  }
  await page.getByTestId("analysis-run").click();
  await expect(dialog).toBeHidden();
}

/** The settings of the baseline `pf_bal` mode in the dialog. */
export const PF_BAL_DIALOG: AnalysisOptions = {
  diagnostics: true,
  powerflow: true,
  method: "Power flow",
  threePhase: false,
  scSym: true,
  scGf: true,
  exportFolder: false,
};

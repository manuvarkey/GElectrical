// SPDX-License-Identifier: GPL-3.0-or-later
// Report tab (ADR 0083): report settings beside the preview, stored after a
// pause as one undo entry and without making the results stale; the last
// preview stays and exports wait while the results are out of date.
import { expect, test } from "@playwright/test";
import {
  activeSession,
  backend,
  openProject,
  PF_BAL_DIALOG,
  ribbon,
  runAnalysis,
  startApp,
  statusBar,
} from "./harness";
import { historyOf } from "./editing";

interface ReportDefinitionDto {
  title: string;
  font: string;
  graph_font: string;
  sections: {
    id: string;
    kind: string;
    body?: string;
    options?: Record<string, unknown>;
    enabled: boolean;
    tables?: Record<string, { enabled: boolean; columns: string[] | null }>;
  }[];
}

test("report settings: cover, notes section and preview", async ({ page }) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");
  await runAnalysis(page, PF_BAL_DIALOG);
  await expect(statusBar(page)).toContainText("Results current", { timeout: 120_000 });
  const session = await activeSession(page.request);
  const storedDefinition = async () =>
    (await backend<{ definition: ReportDefinitionDto }>(page.request, "report.definition", {}, session)).definition;

  await page.getByRole("tab", { name: "Report", exact: true }).click();
  const panel = page.getByTestId("report-settings");
  await expect(panel).toBeVisible();
  await expect(page.getByTestId("schematic")).toHaveCount(0);
  const preview = page.getByTestId("report-preview");
  await expect(preview).toHaveAttribute("srcdoc", /id="analysis"/);
  await expect(page.getByTestId("report-banner")).toHaveCount(0);

  // Every section is on; an option drawn from the backend
  await expect(preview).toHaveAttribute("srcdoc", /id="schedules"/);
  await expect(preview).toHaveAttribute("srcdoc", /id="coordination"/);
  await expect(preview).toHaveAttribute("srcdoc", /The rules check was not run for these results\./);

  // An edit is stored after a pause, as one undo entry
  const count = (await historyOf(page.request)).undo_count;
  await panel.getByTestId("report-title").fill("Electrical design report");
  await expect(preview).toHaveAttribute("srcdoc", /Electrical design report/);
  expect((await historyOf(page.request)).undo_count).toBe(count + 1);
  expect((await historyOf(page.request)).undo_text).toBe("Undo Update report settings");

  await panel.getByRole("button", { name: "Edit Rules check" }).click();
  await panel.getByRole("checkbox", { name: "List the passed checks" }).uncheck();
  await panel.getByTestId("report-add-notes").click();
  await panel.locator('[data-section="notes-1"] textarea').fill("Design basis.\n\nSecond paragraph.");
  await panel.getByRole("button", { name: "Move Notes up" }).click();
  await panel.getByRole("checkbox", { name: "Include Load Profiles" }).uncheck();
  await expect(preview).toHaveAttribute("srcdoc", /Design basis\./);

  // Report font size and bill of quantities tables and columns (ADR 0032)
  await panel.getByTestId("report-font-size").click();
  await page.getByRole("option", { name: "9 pt", exact: true }).click();
  await panel.getByRole("button", { name: "Edit Bill of Quantities" }).click();
  await panel.getByRole("checkbox", { name: "Include Switchgear and protection devices table" }).uncheck();
  await panel.getByRole("checkbox", { name: "Customize Cables, lines and bus trunking columns" }).check();
  await panel.getByRole("checkbox", { name: "Include Cables, lines and bus trunking Designation column" }).uncheck();
  await panel.getByRole("button", { name: "Move Cables, lines and bus trunking Type column up" }).click();
  await expect(preview).toHaveAttribute("srcdoc", /font-size: 9pt;/);
  await expect(preview).not.toHaveAttribute("srcdoc", /columns boq_switchgear/);

  await expect.poll(async () => (await storedDefinition()).sections.at(-2)?.id).toBe("notes-1");
  const stored = await storedDefinition();
  expect(stored.title).toBe("Electrical design report");
  expect(stored.sections.map((s) => s.id).slice(-3)).toEqual(["graphs", "notes-1", "analysis"]);
  expect(stored.sections.find((s) => s.kind === "loadprofiles")!.enabled).toBe(false);
  expect(stored.sections.find((s) => s.kind === "rulescheck")!.options).toEqual({ passed: false });
  expect(stored.font).toBe("9");
  const tables = stored.sections.find((s) => s.kind === "boq")!.tables!;
  expect(tables.boq_switchgear!.enabled).toBe(false);
  expect(tables.boq_lines!.columns!.slice(0, 3)).toEqual(["slno", "type", "item"]);
  expect(tables.boq_lines!.columns).not.toContain("designation");
  // Report settings do not make the results stale
  const status = await backend<{ results: { stale: boolean } }>(page.request, "analysis.status", {}, session);
  expect(status.results.stale).toBe(false);
});

test("the last preview stays and exports wait while the results are out of date", async ({ page }) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");
  await page.getByRole("tab", { name: "Report", exact: true }).click();
  const banner = page.getByTestId("report-banner");
  await expect(banner).toContainText("No analysis results.");
  await runAnalysis(page, PF_BAL_DIALOG);
  await expect(statusBar(page)).toContainText("Results current", { timeout: 120_000 });
  await page.getByRole("tab", { name: "Report", exact: true }).click();
  const preview = page.getByTestId("report-preview");
  await expect(preview).toHaveAttribute("srcdoc", /id="analysis"/);
  await expect(banner).toHaveCount(0);
  const last = await preview.getAttribute("srcdoc");

  // An engineering change elsewhere
  const session = await activeSession(page.request);
  await backend(page.request, "project.set_settings", { values: { Simulation: { r_fault_ohm: 1 } } }, session);
  await expect(banner).toContainText("Results changed since the last run.");
  await expect(statusBar(page)).toContainText("Results out of date");
  await page.waitForTimeout(1500);
  expect(await preview.getAttribute("srcdoc")).toBe(last);

  const command = (id: string) => page.locator(`.eui-ribbon [data-command="${id}"]`);
  for (const id of ["export-report-pdf", "export-report-html", "export-all"]) await expect(command(id)).toBeDisabled();
  for (const id of ["export-drawing", "print"]) await expect(command(id)).toBeEnabled();

  await banner.getByTestId("report-analyse").click();
  await page.getByTestId("analysis-run").click();
  await expect(banner).toHaveCount(0, { timeout: 120_000 });
  await expect.poll(() => preview.getAttribute("srcdoc")).not.toBe(last);
});

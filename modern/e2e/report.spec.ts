// SPDX-License-Identifier: GPL-3.0-or-later
// Report settings (ADR 0031): cover fields, sections and preview; Apply is
// one undo entry and keeps analysis results current.
import { expect, test } from "@playwright/test";
import { activeSession, backend, openProject, PF_BAL_DIALOG, ribbon, runAnalysis, startApp } from "./harness";
import { expectUndo, historyOf } from "./editing";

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

test("report settings: cover, notes section, preview and apply", async ({ page }) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");
  await runAnalysis(page, PF_BAL_DIALOG);
  const count = (await historyOf(page.request)).undo_count;

  await ribbon(page, "Analysis", "report-settings");
  const dialog = page.getByRole("dialog", { name: "Report settings" });
  await expect(dialog).toBeVisible();
  const preview = dialog.getByTestId("report-preview");
  await expect(preview).toHaveAttribute("srcdoc", /id="analysis"/);

  // Sections of ADR 0070: off in a file that never set them, an option drawn from the backend
  await expect(preview).not.toHaveAttribute("srcdoc", /id="summary"/);
  await dialog.getByRole("checkbox", { name: "Include Summary" }).check();
  await dialog.getByRole("checkbox", { name: "Include Rules check" }).check();
  await expect(preview).toHaveAttribute("srcdoc", /The rules check was not run for these results\./);
  await dialog.getByRole("button", { name: "Edit Rules check" }).click();
  await dialog.getByRole("checkbox", { name: "List the passed checks" }).uncheck();

  await dialog.getByTestId("report-title").fill("Electrical design report");
  await dialog.getByTestId("report-add-notes").click();
  await dialog.locator('[data-section="notes-1"] textarea').fill("Design basis.\n\nSecond paragraph.");
  await dialog.getByRole("button", { name: "Move Notes up" }).click();
  await dialog.getByRole("button", { name: "Move Notes up" }).click();
  await dialog.getByRole("checkbox", { name: "Include Load Profiles" }).uncheck();
  await expect(preview).toHaveAttribute("srcdoc", /Design basis\./);
  await expect(preview).toHaveAttribute("srcdoc", /Electrical design report/);

  // Report font size and bill of quantities tables and columns (ADR 0032)
  await dialog.getByTestId("report-font-size").click();
  await page.getByRole("option", { name: "9 pt", exact: true }).click();
  await dialog.getByRole("button", { name: "Edit Bill of Quantities" }).click();
  await dialog.getByRole("checkbox", { name: "Include Switches table" }).uncheck();
  await dialog.getByRole("checkbox", { name: "Customize Lines columns" }).check();
  await dialog.getByRole("checkbox", { name: "Include Lines Designation column" }).uncheck();
  await dialog.getByRole("button", { name: "Move Lines Name column up" }).click();
  await expect(preview).toHaveAttribute("srcdoc", /font-size: 9pt;/);
  await expect(preview).not.toHaveAttribute("srcdoc", /boq element_switches/);

  await dialog.getByTestId("report-apply").click();
  await expect(dialog).toBeHidden();
  await expectUndo(page.request, "Update report settings", count + 1);
  const session = await activeSession(page.request);
  const stored = await backend<{ definition: ReportDefinitionDto }>(page.request, "report.definition", {}, session);
  expect(stored.definition.title).toBe("Electrical design report");
  expect(stored.definition.sections.map((s) => s.id).slice(0, 6)).toEqual([
    "summary",
    "elements",
    "boq",
    "loadprofiles",
    "notes-1",
    "analysis",
  ]);
  expect(stored.definition.sections.find((s) => s.kind === "loadprofiles")!.enabled).toBe(false);
  expect(stored.definition.sections.find((s) => s.kind === "rulescheck")!.options).toEqual({ passed: false });
  expect(stored.definition.font).toBe("9");
  const tables = stored.definition.sections.find((s) => s.kind === "boq")!.tables!;
  expect(tables.element_switches!.enabled).toBe(false);
  expect(tables.boq_lines!.columns!.slice(0, 3)).toEqual(["slno", "name", "ref"]);
  expect(tables.boq_lines!.columns).not.toContain("designation");
  // Report settings do not make the results stale
  const status = await backend<{ results: { stale: boolean } }>(page.request, "analysis.status", {}, session);
  expect(status.results.stale).toBe(false);
});

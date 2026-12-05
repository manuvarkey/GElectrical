// SPDX-License-Identifier: GPL-3.0-or-later
// Report settings (ADR 0031): cover fields, sections and preview; Apply is
// one undo entry and keeps analysis results current.
import { expect, test } from "@playwright/test";
import { activeSession, backend, openProject, PF_BAL_DIALOG, ribbon, runAnalysis, startApp } from "./harness";
import { expectUndo, historyOf } from "./editing";

interface ReportDefinitionDto {
  title: string;
  sections: { id: string; kind: string; body?: string; enabled: boolean }[];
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

  await dialog.getByTestId("report-title").fill("Electrical design report");
  await dialog.getByTestId("report-add-notes").click();
  await dialog.locator('[data-section="notes-1"] textarea').fill("Design basis.\n\nSecond paragraph.");
  await dialog.getByRole("button", { name: "Move Notes up" }).click();
  await dialog.getByRole("checkbox", { name: "Include Load Profiles" }).uncheck();
  await expect(preview).toHaveAttribute("srcdoc", /Design basis\./);
  await expect(preview).toHaveAttribute("srcdoc", /Electrical design report/);

  await dialog.getByTestId("report-apply").click();
  await expect(dialog).toBeHidden();
  await expectUndo(page.request, "Update report settings", count + 1);
  const session = await activeSession(page.request);
  const stored = await backend<{ definition: ReportDefinitionDto }>(page.request, "report.definition", {}, session);
  expect(stored.definition.title).toBe("Electrical design report");
  expect(stored.definition.sections.map((s) => s.id).slice(0, 5)).toEqual([
    "elements",
    "boq",
    "loadprofiles",
    "notes-1",
    "analysis",
  ]);
  expect(stored.definition.sections.find((s) => s.kind === "loadprofiles")!.enabled).toBe(false);
  // Report settings do not make the results stale
  const status = await backend<{ results: { stale: boolean } }>(page.request, "analysis.status", {}, session);
  expect(status.results.stale).toBe(false);
});

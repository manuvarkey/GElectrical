// SPDX-License-Identifier: GPL-3.0-or-later
// M12 workflows: analysis settings dialog (E01), export of all outputs (F06), result
// graphs (C05), message selection in the warning colour (B26), clear results
// (E10) and print through the system PDF viewer (F02 Changed), on the real
// backend through the dev bridge.
import { existsSync, mkdtempSync, readdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import {
  activeSession,
  answerPath,
  backend,
  openProject,
  PF_BAL_DIALOG,
  ribbon,
  runAnalysis,
  SAMPLES,
  setToggle,
  startApp,
  statusBar,
  waitForNotice,
} from "./harness";
import { sheetOf } from "./editing";

const MULTISHEET = "tests/projects/cov_multisheet.gepro";

async function clickItem(page: Page, id: string) {
  const item = page.locator(`[data-id="${id}"]`).first();
  await item.dispatchEvent("pointerdown", { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
  await item.dispatchEvent("pointerup", { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
}

test("analysis settings dialog shows the project settings", async ({ page }) => {
  await startApp(page);
  await openProject(page, SAMPLES[2]!.file);
  const session = await activeSession(page.request);
  const settings = await backend<{ values: Record<string, unknown> }>(page.request, "analysis.settings", {}, session);

  await ribbon(page, "Analysis", "analyse");
  const dialog = page.getByRole("dialog", { name: "Analysis settings" });
  await expect(dialog).toBeVisible();
  await expect(page.getByTestId("analysis-sc-sym")).toHaveAttribute("aria-checked", String(settings.values.sc_sym));
  await expect(page.getByTestId("analysis-pf-method")).toContainText(String(settings.values.pf_method));

  await page.getByTestId("analysis-pf-method").click();
  await page.getByRole("option", { name: "Time series", exact: true }).click();
  await setToggle(page, "analysis-three-phase", true);

  // The run writes no files: the outputs are on the Report tab (ADR 0083)
  await expect(dialog).not.toContainText("Export");

  // Cancel changes nothing
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  await expect(page).toHaveTitle("voltage_test.gepro – GElectrical");
  const after = await backend<{ values: Record<string, unknown> }>(page.request, "analysis.settings", {}, session);
  expect(after.values).toEqual(settings.values);
});

test("Export all writes every output into a folder", async ({ page }) => {
  const out = mkdtempSync(join(tmpdir(), "gelectrical-e2e-export-"));
  await startApp(page);
  await openProject(page, SAMPLES[0]!.file);
  await runAnalysis(page, PF_BAL_DIALOG);
  await expect(statusBar(page)).toContainText("Results current", { timeout: 120_000 });
  expect(readdirSync(out)).toEqual([]);
  await ribbon(page, "Report", "export-all");
  await answerPath(page, out);
  await waitForNotice(page, "Export of all outputs finished");
  expect(readdirSync(out).sort()).toEqual(
    [
      "drawing.pdf",
      "earth_network.html",
      "network.html",
      "network.json",
      "report.css",
      "report.html",
      "report.pdf",
    ].sort(),
  );
  // Run stored the dialog values in the project (one undo entry, legacy label)
  await expect(page).toHaveTitle(/^\*sample\.gepro/);
  const session = await activeSession(page.request);
  const state = await backend<{ history: { undo_text: string } }>(page.request, "project.state", {}, session);
  expect(state.history.undo_text).toBe("Undo Update analysis settings");
});

test("time-series results show their graphs in the inspector", async ({ page }) => {
  await startApp(page);
  await openProject(page, SAMPLES[0]!.file);
  await runAnalysis(page, { ...PF_BAL_DIALOG, method: "Time series" });
  await expect(statusBar(page)).toContainText("Results current", { timeout: 120_000 });
  const session = await activeSession(page.request);
  const results = await backend<{ elements: Record<string, { code: string; type: string }[]> }>(
    page.request,
    "analysis.results",
    {},
    session,
  );
  const state = await backend<{ sheets: { uid: string }[] }>(page.request, "project.state", {}, session);
  const sheet = await backend<{ elements: { uid: string }[] }>(
    page.request,
    "drawing.sheet",
    { sheet: state.sheets[0]!.uid },
    session,
  );
  const uid = sheet.elements.map((e) => e.uid).find((id) => results.elements[id]?.some((f) => f.type === "graph"));
  expect(uid).toBeTruthy();
  const code = results.elements[uid!]!.find((f) => f.type === "graph")!.code;
  await clickItem(page, uid!);
  await page.getByRole("tab", { name: /^Results/ }).click();
  const graph = page.locator(`[data-result-graph="${code}"]`);
  await expect(graph).toBeVisible();
  await expect(graph.locator("canvas, svg").first()).toBeVisible();
  await expect(page.locator(`[data-result="${code}"] td`)).toContainText(/min.*mean.*max/i);

  // In the narrowest panel each number and unit of the table stays whole and visible
  await page.getByRole("separator", { name: "Resize inspector" }).press("Home");
  const broken = await page.getByTestId("results").evaluate((table) => {
    const { left, right } = table.getBoundingClientRect();
    const words: string[] = [];
    for (const span of table.querySelectorAll(".inspector__summary span, .inspector__summary-unit")) {
      for (const { index, 0: word } of span.textContent!.matchAll(/\S+/g)) {
        const range = document.createRange();
        const text = document.createTreeWalker(span, NodeFilter.SHOW_TEXT).nextNode()!;
        range.setStart(text, index);
        range.setEnd(text, index + word.length);
        const boxes = [...range.getClientRects()];
        if (boxes.length !== 1 || boxes[0]!.left < left || boxes[0]!.right > right) words.push(word);
      }
    }
    return words;
  });
  expect(broken).toEqual([]);
});

test("messages select their elements in the warning colour", async ({ page }) => {
  await startApp(page);
  await openProject(page, MULTISHEET);
  await runAnalysis(page, PF_BAL_DIALOG);
  await waitForNotice(page, "Analysis finished");
  const session = await activeSession(page.request);
  const results = await backend<{ diagnostics: { text: string; nodes: string[]; node_uids: string[] }[] }>(
    page.request,
    "analysis.results",
    {},
    session,
  );
  const message = results.diagnostics.find((m) => m.nodes.length && m.node_uids.length);
  expect(message).toBeTruthy();
  const panel = page.locator("section.messages");
  await panel
    .locator(".messages__item", { hasText: message!.text.slice(0, 20) })
    .first()
    .click();
  const canvas = page.getByTestId("schematic");
  await expect(canvas).toHaveClass(/sch-host--highlight/);
  for (const uid of message!.node_uids) {
    const shown = page.locator(`.sch-element[data-id="${uid}"]`);
    if (await shown.count()) await expect(shown).toHaveAttribute("aria-selected", "true");
  }
  // A selection on the drawing is drawn normally again
  await canvas.focus();
  await canvas.press("Escape");
  await expect(canvas).not.toHaveClass(/sch-host--highlight/);
});

test("a sheet seen before shows its node markers after a second analysis", async ({ page }) => {
  const sheets = page.getByRole("tablist", { name: "Sheets" });
  const markers = page.locator(".sch-overlay [data-id]");
  await startApp(page);
  await openProject(page, MULTISHEET);
  await waitForNotice(page, "Project opened");
  await runAnalysis(page, PF_BAL_DIALOG);
  await expect(statusBar(page)).toContainText("Results current", { timeout: 120_000 });
  await sheets.getByRole("tab", { name: "Board" }).click();
  await expect(markers.first()).toBeAttached();
  const count = await markers.count();
  // An edit removes the results, and sheet Board is seen without them
  const session = await activeSession(page.request);
  const supply = await sheetOf(page.request);
  const load = supply.elements.find((element) => element.code === "element_load")!;
  await backend(page.request, "drawing.set_fields", { uids: [load.uid], values: { ref: "X99" } }, session);
  await expect(markers).toHaveCount(0);
  await sheets.getByRole("tab", { name: "Supply" }).click();
  await runAnalysis(page, PF_BAL_DIALOG);
  await expect(statusBar(page)).toContainText("Results current", { timeout: 120_000 });
  await expect(markers.first()).toBeAttached();
  await sheets.getByRole("tab", { name: "Board" }).click();
  await expect(markers).toHaveCount(count);
});

test("clear results removes results and node markers", async ({ page }) => {
  await startApp(page);
  await openProject(page, SAMPLES[2]!.file);
  await waitForNotice(page, "Project opened");
  await runAnalysis(page, PF_BAL_DIALOG);
  await expect(statusBar(page)).toContainText("Results current", { timeout: 120_000 });
  await expect(page.locator(".sch-overlay [data-id]").first()).toBeAttached();
  await ribbon(page, "Analysis", "clear-results");
  await waitForNotice(page, "Analysis results cleared");
  await expect(statusBar(page)).not.toContainText("Results");
  await expect(page.locator(".sch-overlay [data-id]")).toHaveCount(0);
  await expect(page.locator("section.messages")).toContainText("No analysis results");
  await expect(page.locator('[data-command="clear-results"]')).toBeDisabled();
});

test("print opens the drawing PDF for printing", async ({ page }) => {
  await startApp(page);
  await openProject(page, SAMPLES[2]!.file);
  await ribbon(page, "Home", "print");
  await waitForNotice(page, "Drawing opened for printing");
  const notice = page.getByRole("region", { name: "Notifications" });
  const text = await notice.innerText();
  const path = text.match(/\S*gelectrical-print\S*\.pdf/)?.[0];
  expect(path).toBeTruthy();
  expect(existsSync(path!)).toBe(true);
});

test("cancel stays available while the analysis runs", async ({ page }) => {
  await startApp(page);
  await openProject(page, SAMPLES[0]!.file);
  // A time series analysis runs long enough to cancel between stages
  await runAnalysis(page, { ...PF_BAL_DIALOG, method: "Time series" });
  await page.getByRole("tablist", { name: "GElectrical ribbon" }).getByRole("tab", { name: "Analysis" }).click();
  const cancel = page.locator('.eui-ribbon [data-command="cancel"]');
  const analyse = page.locator('.eui-ribbon [data-command="analyse"]');
  await expect(cancel).toBeEnabled();
  await expect(analyse).toBeDisabled();
  await cancel.click();
  await waitForNotice(page, "Analysis cancelled");
  await expect(cancel).toBeDisabled();
});

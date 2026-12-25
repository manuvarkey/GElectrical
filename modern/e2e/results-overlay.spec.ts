// SPDX-License-Identifier: GPL-3.0-or-later
// Results overlay, mode panel and network graphs (ADR 0067): results shown on
// the drawing with their limits, the panel of mouse actions and keys while
// inserting and pasting, and the two graph exports.
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test } from "@playwright/test";
import {
  activeSession,
  answerPath,
  backend,
  openProject,
  PF_BAL_DIALOG,
  ribbon,
  runAnalysis,
  startApp,
} from "./harness";
import { canvas, clickAt, historyOf, insertFromPalette } from "./editing";

test.use({ permissions: ["clipboard-read", "clipboard-write"] });

interface Overlay {
  quantities: { id: string; values: { key: string; text: string; state: string | null; at: unknown[] }[] }[];
}

test("results overlay and network graph exports", async ({ page }) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");
  const toggle = page.locator('[data-command="toggle-results"]');
  await page.getByRole("tab", { name: "Analysis", exact: true }).click();
  await expect(toggle).toBeDisabled();
  await runAnalysis(page, PF_BAL_DIALOG);

  // The panel and the badges show the values of the backend
  await ribbon(page, "Analysis", "toggle-results");
  const panel = page.getByTestId("results-panel");
  const quantity = panel.getByTestId("results-quantity");
  await expect(quantity).toHaveValue("voltage_drop");
  const session = await activeSession(page.request);
  const overlay = await backend<Overlay>(page.request, "analysis.overlay", {}, session);
  for (const id of ["loading", "voltage_drop"]) {
    await quantity.selectOption(id);
    const values = overlay.quantities.find((item) => item.id === id)!.values;
    const rows = panel.getByTestId("results-values").getByRole("button");
    await expect(rows).toHaveCount(values.length);
    await expect(rows.first()).toContainText(values[0]!.text);
    const badges = page.locator(".sch-result-badge");
    expect(await badges.count()).toBeGreaterThan(0);
    for (const badge of await badges.all()) {
      const key = await badge.getAttribute("data-value");
      expect(values.find((item) => item.key === key)!.text).toBe((await badge.textContent())!.trim());
    }
  }

  // Phase currents need the unbalanced power flow; the panel says so
  await quantity.selectOption("current");
  await expect(panel).toContainText("Only the unbalanced (three phase) power flow calculates this result.");
  await quantity.selectOption("voltage_drop");

  // A value of the list selects its node or element
  await panel.getByTestId("results-values").getByRole("button").first().click();
  await expect(page.locator('[aria-selected="true"][data-id]')).toHaveCount(1);

  // One overlay at a time
  await ribbon(page, "Analysis", "toggle-earthing");
  await expect(panel).toHaveCount(0);
  await ribbon(page, "Analysis", "toggle-results");
  await expect(page.getByTestId("earthing-panel")).toHaveCount(0);

  // Graphs of the power and earth networks
  const folder = mkdtempSync(join(tmpdir(), "gelectrical-e2e-"));
  for (const [command, name, text] of [
    ["export-network-graph", "network.html", "Power network"],
    ["export-earth-graph", "earth.html", "Earth network"],
  ] as const) {
    const path = join(folder, name);
    await ribbon(page, "Report", command);
    await answerPath(page, path);
    await expect.poll(() => readIf(path), { timeout: 20_000 }).toContain(text);
  }

  // After an edit the values are gone until the next analysis
  await page.getByRole("tab", { name: "Home", exact: true }).click();
  await insertFromPalette(page, "element_load");
  await clickAt(page, 200, 700);
  await expect(panel).toContainText("Results are out of date");
  await expect(page.locator(".sch-result-badge")).toHaveCount(0);
});

function readIf(path: string): string {
  try {
    return readFileSync(path, "utf-8");
  } catch {
    return "";
  }
}

test("mode panel while inserting and pasting", async ({ page }) => {
  await startApp(page);
  // Shown on the drawing although the inspector is hidden
  await ribbon(page, "View", "toggle-right");
  await insertFromPalette(page, "element_circuitbreaker");
  const panel = page.getByTestId("mode-panel");
  await expect(panel.getByRole("heading").first()).toContainText("Insert");
  const keys = panel.locator("kbd");
  await expect(keys).toHaveText(["Click", "Shift+click", "R", "C", "Escape", "Right click"]);
  await panel.getByTestId("mode-cancel").click();
  await expect(canvas(page)).toHaveAttribute("data-tool", "select");
  await expect(panel).toHaveCount(0);

  await insertFromPalette(page, "element_load");
  await clickAt(page, 400, 240);
  await expect(page.locator(".sch-element--selected")).toHaveCount(1);
  await expect.poll(async () => (await historyOf(page.request)).undo_count).toBe(1);
  await page.keyboard.press("Control+c");
  await page.keyboard.press("Control+v");
  await expect(panel.getByRole("heading").first()).toHaveText("Paste");
  await canvas(page).press("Escape");
  await expect(panel).toHaveCount(0);

  // Pressed in the palette and dragged onto the drawing: releasing does not place it, a click does
  const item = (await page.locator('.palette__item[data-code="element_load"]').boundingBox())!;
  const drawing = (await canvas(page).boundingBox())!;
  await page.mouse.move(item.x + 20, item.y + 10);
  await page.mouse.down();
  await page.mouse.move(drawing.x + 300, drawing.y + 300, { steps: 8 });
  await page.mouse.up();
  await expect(canvas(page)).toHaveAttribute("data-tool", "place");
  await expect(page.getByTestId("floating")).toBeVisible();
  expect((await historyOf(page.request)).undo_count).toBe(1);
  await page.mouse.click(drawing.x + 300, drawing.y + 300);
  await expect.poll(async () => (await historyOf(page.request)).undo_count).toBe(2);
});

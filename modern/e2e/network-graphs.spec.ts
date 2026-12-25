// SPDX-License-Identifier: GPL-3.0-or-later
// The exported network graph pages (ADR 0067, 0069), opened from the export
// folder as a user would: zoom, pan, and the tooltip that a click pins.
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { expect, test, type Page } from "@playwright/test";
import {
  answerPath,
  openProject,
  PF_BAL_DIALOG,
  ribbon,
  runAnalysis,
  SAMPLES,
  startApp,
  statusBar,
  waitForNotice,
} from "./harness";

const viewBox = async (page: Page) =>
  (await page.locator(".view > svg").getAttribute("viewBox"))!.split(" ").map(Number);

/** The bottom of the tooltip is inside the window. */
async function expectInWindow(page: Page) {
  const box = (await page.locator(".tip").boundingBox())!;
  expect(box.y).toBeGreaterThanOrEqual(0);
  expect(box.y + box.height).toBeLessThanOrEqual(page.viewportSize()!.height);
}

test("network graph pages zoom, pan and show all data of an item", async ({ page }) => {
  const out = mkdtempSync(join(tmpdir(), "gelectrical-e2e-graphs-"));
  await startApp(page);
  await openProject(page, SAMPLES[0]!.file);
  await runAnalysis(page, PF_BAL_DIALOG);
  await expect(statusBar(page)).toContainText("Results current", { timeout: 120_000 });
  await ribbon(page, "Report", "export-all");
  await answerPath(page, out);
  await waitForNotice(page, "Export of all outputs finished");
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));

  for (const file of ["network.html", "earth_network.html"]) {
    await page.goto(pathToFileURL(join(out, file)).href);
    await expect(page.locator(".item").first()).toBeVisible();

    // Zoom buttons and Show all
    const opened = await viewBox(page);
    await page.getByRole("button", { name: "Zoom in" }).click();
    expect((await viewBox(page))[2]).toBeCloseTo(opened[2]! * 0.8, 3);
    await page.getByRole("button", { name: "Show all" }).click();
    const all = await viewBox(page);

    // A drag that starts on an item pans, and pins nothing
    const item = page.locator(".item").first();
    const tip = page.locator(".tip");
    const at = (await item.locator(".hit").boundingBox())!;
    const [x, y] = [at.x + at.width / 2, at.y + at.height / 2];
    await page.mouse.move(x, y);
    await expect(tip).toBeVisible();
    await page.mouse.down();
    await page.mouse.move(x + 60, y + 30, { steps: 4 });
    await page.mouse.up();
    expect((await viewBox(page))[0]).toBeLessThan(all[0]!);
    await expect(tip).not.toHaveClass(/pinned/);
    await page.getByRole("button", { name: "Show all" }).click();
  }

  // The item with the most data does not fit in a small window
  await page.goto(pathToFileURL(join(out, "network.html")).href);
  await page.setViewportSize({ width: 1000, height: 500 });
  await page.getByRole("button", { name: "Show all" }).click();
  const [index, rows] = await page.evaluate(() => {
    const data = JSON.parse(document.getElementById("details")!.textContent!) as [string, [string, string[][]][]][];
    const counts = data.map(([, groups]) => groups.reduce((sum, [, list]) => sum + list.length, 0));
    const most = Math.max(...counts);
    return [counts.indexOf(most), most];
  });
  const item = page.locator(`.item[data-item="${index}"]`);
  const tip = page.locator(".tip");

  // Hover: as many rows as fit, and how many more there are
  await item.locator(".hit").hover();
  await expect(tip).toContainText(/\d+ more, click to show all/);
  await expectInWindow(page);
  const shown = await tip.locator("tr").count();
  expect(Number((await tip.innerText()).match(/(\d+) more/)![1])).toBe(rows - shown);

  // Click: every row, in a panel that scrolls and stays open
  await item.locator(".hit").click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(tip.locator("tr")).toHaveCount(rows);
  await expectInWindow(page);
  expect(await tip.evaluate((node) => node.scrollHeight > node.clientHeight)).toBe(true);
  await tip.locator("tr").last().scrollIntoViewIfNeeded();
  await tip.locator("tr").last().click();
  await expect(tip).toBeVisible();
  // A click elsewhere closes it
  await page.locator("h1").click();
  await expect(tip).toBeHidden();

  // Keyboard: focus shows, Enter pins, Escape closes and goes back to the item
  await page.getByRole("button", { name: "Show all" }).focus();
  await page.keyboard.press("Tab");
  await expect(tip).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(tip).toBeHidden();
  await expect(page.locator('.item[data-item="0"]')).toBeFocused();
  expect(errors).toEqual([]);
});

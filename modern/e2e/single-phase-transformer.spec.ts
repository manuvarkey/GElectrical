// SPDX-License-Identifier: GPL-3.0-or-later
// Single-phase transformers (ADR 0086 stage 5): the element with its library, the
// results of the circuit behind it, and the coordination view across it.
import { expect, test, type Page } from "@playwright/test";
import { activeSession, backend, openProject, ribbon, runAnalysis, startApp, statusBar } from "./harness";
import { clickAt, expectUndo, insertFromPalette, sheetOf, type SheetDto } from "./editing";

type Element = SheetDto["elements"][number] & { bounds?: number[] };

const CODE = "element_transformer_1ph";

async function select(page: Page, element: Element) {
  const [x, y, , h] = element.bounds!;
  await clickAt(page, x! + 16, y! + h! / 2);
}

async function transformers(page: Page): Promise<Element[]> {
  return ((await sheetOf(page.request)).elements as Element[]).filter((element) => element.code === CODE);
}

test("insert a single-phase transformer and take its data from the library", async ({ page }) => {
  await startApp(page);
  await insertFromPalette(page, CODE);
  await clickAt(page, 200, 200);
  await page.keyboard.press("Escape");
  const [element] = await transformers(page);
  await select(page, element!);
  await page.getByTestId("load-database").click();
  const dialog = page.getByRole("dialog", { name: /Load from database/ });
  await expect(dialog).toContainText("transformer_1ph.csv");
  await dialog.getByTestId("database-search").fill("10kVA");
  await dialog.getByTestId("database-items").locator("[data-item]").first().click();
  await expect(dialog.getByTestId("database-values")).toBeVisible();
  await dialog.getByRole("button", { name: "Apply" }).click();
  await expect(dialog).toBeHidden();
  await expectUndo(page.request, "Update data from database");
  const { fields } = await backend<{ fields: Record<string, unknown> }>(
    page.request,
    "drawing.element",
    { uid: element!.uid },
    await activeSession(page.request),
  );
  expect(fields).toMatchObject({ sn_kva: 10, vn_hv_kv: 0.23, vn_lv_kv: 0.23, vk_percent: 3 });
});

test("results behind a single-phase transformer and its protection path", async ({ page }) => {
  await startApp(page);
  await openProject(page, "tests/projects/cov_two_wire.gepro");
  await runAnalysis(page);
  await expect(statusBar(page)).toContainText("Results current", { timeout: 120_000 });
  const [element] = await transformers(page);
  await select(page, element!);
  await page.getByRole("tab", { name: /^Results/ }).click();
  await expect(page.getByRole("row", { name: "% Loading 58.7 %" })).toBeVisible();
  await ribbon(page, "Analysis", "protection-path");
  await expect(page.getByTestId("coordination-plot").locator(".eui-chart svg").first()).toBeVisible();
});

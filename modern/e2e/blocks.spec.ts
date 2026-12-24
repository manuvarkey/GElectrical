// SPDX-License-Identifier: GPL-3.0-or-later
// Reusable blocks (ADR 0085) on the real backend: place a bundled block,
// save the selection as a block, place it in another project, delete it.
import { expect, test } from "@playwright/test";
import { canvas, clickAt, expectUndo, hoverAt, sheetOf } from "./editing";
import { ribbon, startApp } from "./harness";

test("places, saves and deletes blocks", async ({ page, request }) => {
  await startApp(page);
  const openBlocks = () => page.getByRole("tab", { name: "Blocks", exact: true }).click();

  // A bundled board, found by a search
  await openBlocks();
  await page.getByTestId("blocks-search").fill("spn rccb 4 way");
  await page.locator('[data-block="spn-rccb-4"]').click();
  await expect(canvas(page)).toHaveAttribute("data-tool", "place");
  // Its options select another variant: 6 ways, the RCCB stays
  const options = page.getByTestId("insert-properties");
  const choose = async (value: string) => {
    await options.getByRole("combobox", { name: "Ways" }).click();
    await page.getByRole("option", { name: value, exact: true }).click();
    await expect(options.getByRole("combobox", { name: "Ways" })).toHaveValue(value);
  };
  await choose("6");
  await expect(page.locator('[data-block="spn-rccb-4"]')).toHaveAttribute("aria-pressed", "true");
  await hoverAt(page, 400, 160);
  await expect(page.getByTestId("floating")).toBeVisible();
  await clickAt(page, 400, 160);
  await expectUndo(request, /.+/, 1);
  await expect(canvas(page)).toHaveAttribute("data-tool", "select");
  const board = await sheetOf(request);
  expect(board.elements.filter((element) => element.code === "element_assembly")).toHaveLength(1);
  expect(board.elements).toHaveLength(10);

  // The placed elements are selected: save them as a block of the user
  await ribbon(page, "Home", "save-block");
  await page.getByTestId("block-name").fill("Site board");
  await page.getByTestId("block-category").fill("Site");
  await page.getByRole("dialog").getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);

  // The same name again is refused in the dialog
  await ribbon(page, "Home", "save-block");
  await page.getByTestId("block-name").fill("Site board");
  await page.getByRole("dialog").getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "already a block" })).toBeVisible();
  await page.getByRole("dialog").getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);

  // The user's blocks stand first
  await page.getByTestId("blocks-search").fill("");
  await expect(page.locator(".blocks h3")).toHaveText(["My blocks", "Standard blocks"]);
  await expect(page.getByRole("region", { name: "My blocks" }).getByText("Site board")).toBeVisible();

  // Place it with the keyboard in the same project
  await page.getByTestId("blocks-search").fill("site board");
  await page.getByRole("button", { name: "Site board", exact: true }).press("Enter");
  await expect(canvas(page)).toHaveAttribute("data-tool", "place");
  await hoverAt(page, 400, 480);
  await expect(page.getByTestId("floating")).toBeVisible();
  await clickAt(page, 400, 480);
  await expect.poll(async () => (await sheetOf(request)).elements.length).toBe(20);

  // Delete it; the elements stay
  await page.getByRole("button", { name: "Delete block Site board" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page.getByText("No block matches")).toBeVisible();
  expect((await sheetOf(request)).elements).toHaveLength(20);
});

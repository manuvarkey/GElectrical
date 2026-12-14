// SPDX-License-Identifier: GPL-3.0-or-later
// Earthing overlay (ADR 0037): the View (or Analysis) ribbon toggle shows the
// resolved earthing system of every element as merged regions, the legend
// and zones card with the fill/hatch switch, and the inspector row with the
// origin; zones select their elements.
import { expect, test } from "@playwright/test";
import { activeSession, backend, openProject, ribbon, startApp, statusBar } from "./harness";

test("earthing overlay, zones and origin", async ({ page }) => {
  await startApp(page);
  await openProject(page, "tests/projects/cov_earthing.gepro");
  await expect(page.getByTestId("earthing-overlay")).toHaveCount(0);
  await ribbon(page, "View", "toggle-earthing");

  const overlay = page.getByTestId("earthing-overlay");
  for (const system of ["TN-C", "TN-C-S", "TT", "IT", "TN-S"]) {
    await expect(overlay.locator(`[data-system="${system}"]`).first()).toBeAttached();
  }
  const panel = page.getByTestId("earthing-panel");
  await expect(panel).toContainText("Earthing systems");
  const zones = panel.getByRole("list", { name: "Earthing zones" }).getByRole("button");
  await expect(zones.filter({ hasText: "IT" })).toContainText("from T2");
  // A busbar override is a zone row of its own below the zone of its source
  await expect(zones.filter({ hasText: "TN-C-S" })).toContainText("from B2 (override below TN-C)");

  // Colour fill by default; the legend switches to hatches
  await expect(page.locator(".sch-earthing--fill")).toBeAttached();
  await panel.getByRole("button", { name: "Hatch" }).click();
  await expect(page.locator(".sch-earthing--hatch")).toBeAttached();
  await expect(panel.getByRole("button", { name: "Hatch" })).toHaveAttribute("aria-pressed", "true");
  await panel.getByRole("button", { name: "Colour fill" }).click();

  // A zone selects its sources and elements; the inspector names the origin
  await zones.filter({ hasText: "from T3" }).click();
  await expect(statusBar(page)).toContainText("selected");
  const tt = page.locator('.sch-element[aria-label*="X5"]');
  await tt.dispatchEvent("pointerdown", { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
  await tt.dispatchEvent("pointerup", { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
  await expect(page.getByTestId("earthing-row")).toContainText("TT (from T3)");
  await page
    .getByTestId("earthing-row")
    .getByRole("button", { name: /Select the element/ })
    .click();
  await expect(page.getByTestId("earthing-row")).toHaveText(/^Earthing system: TT$/);

  // The Analysis tab has the same toggle; it hides the overlay again
  await ribbon(page, "Analysis", "toggle-earthing");
  await expect(page.getByTestId("earthing-overlay")).toHaveCount(0);
  await expect(panel).toHaveCount(0);
});

// Earth networks (ADR 0047): the editor from the ribbon and from an earth
// field of the inspector; Apply is one undo step
test("earth network editor", async ({ page }) => {
  await startApp(page);
  await openProject(page, "tests/projects/cov_earthing.gepro");
  await ribbon(page, "Settings", "earth-networks");
  const table = page.getByTestId("network-table");
  await expect(table.getByTestId("network-name").first()).toBeVisible();
  const rows = await table.getByTestId("network-name").count();
  await page.getByTestId("network-add").click();
  await expect(table.getByTestId("network-name")).toHaveCount(rows + 1);
  await table.getByTestId("network-name").last().fill("RA test");
  await expect(table.getByTestId("network-r").last()).toHaveValue("10");
  await table.getByTestId("network-r").last().fill("25");
  await page.getByTestId("networks-apply").click();
  await expect(table).toHaveCount(0);

  // The new network is offered in an earth field; its edit button opens the editor
  const t1 = page.locator('.sch-element[aria-label*="T1"]').first();
  await t1.dispatchEvent("pointerdown", { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
  await t1.dispatchEvent("pointerup", { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
  const inspector = page.getByTestId("element-properties");
  const edit = inspector.getByRole("button", { name: /^Edit earth networks – Substation earth RE/ });
  await edit.click();
  await expect(table.getByTestId("network-name")).toHaveCount(rows + 1);
  await expect(table.getByTestId("network-name").last()).toHaveValue("RA test");
  await expect(table.getByTestId("network-r").last()).toHaveValue("25");
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(table).toHaveCount(0);
});

test("earth network overlay", async ({ page, request }) => {
  await startApp(page);
  await openProject(page, "tests/projects/cov_earthing.gepro");
  // A busbar set to TT gets an electrode of its own
  const session = await activeSession(request);
  const b1 = await page.locator('.sch-element[aria-label*="B1"]').first().getAttribute("data-id");
  await backend(request, "drawing.set_fields", { uids: [b1], values: { earthing_system: "TT" } }, session);
  await ribbon(page, "View", "toggle-earth-networks");
  const overlay = page.getByTestId("earth-network-overlay");
  await expect(overlay).toBeVisible();
  // The busbar is outlined in its network's colour, not filled
  const bar = overlay.locator(".sch-network-bar");
  await expect(bar).toHaveCount(1);
  expect(await bar.evaluate((node) => getComputedStyle(node).fill)).toBe("none");
  // T1 has its neutral, protective conductor and substation earth marked
  for (const point of ["neutral", "pe", "body"]) {
    await expect(overlay.locator(`.sch-network-badge[data-point="${point}"]`).first()).toBeAttached();
  }
  // Themed tooltip on a badge: the connection point and its network
  await overlay.locator('.sch-network-badge[data-point="busbar"]').hover();
  await expect(page.getByRole("tooltip")).toContainText("Busbar earth");
  await expect(page.getByRole("tooltip")).toContainText("10 Ω");
  const panel = page.getByTestId("earth-network-panel");
  const first = panel.getByRole("button", { name: /^Select the \d+ elements on / }).first();
  await first.click();
  await expect(page.locator(".sch-element--selected").first()).toBeAttached();
  if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/earth-networks.png` });
  await panel.getByRole("button", { name: "Edit earth networks…" }).click();
  await expect(page.getByTestId("network-table")).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();
  await ribbon(page, "View", "toggle-earth-networks");
  await expect(overlay).toHaveCount(0);
});

// SPDX-License-Identifier: GPL-3.0-or-later
// Earthing overlay (ADR 0037): the View (or Analysis) ribbon toggle shows the
// resolved earthing system of every element as merged regions, the legend
// and zones card with the fill/hatch switch, and the inspector row with the
// origin; zones select their elements.
import { expect, test } from "@playwright/test";
import { activeSession, backend, openProject, ribbon, runAnalysis, startApp } from "./harness";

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

  // A zone shows alone without selecting; the inspector names the origin
  await zones.filter({ hasText: "from T3" }).click();
  await expect(zones.filter({ hasText: "from T3" })).toHaveAttribute("aria-pressed", "true");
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

  // Earth link between the first two networks (ADR 0047 phase 3c)
  const links = page.getByTestId("link-table");
  await expect(links.getByTestId("link-name")).toHaveCount(0);
  await page.getByTestId("link-add").click();
  await links.getByTestId("link-name").fill("Rung");
  await links.getByTestId("link-r").fill("0");
  await expect(page.getByTestId("networks-apply")).toBeDisabled();
  await links.getByTestId("link-r").fill("0.5");
  await links.getByTestId("link-x").fill("0.2");
  await page.getByTestId("networks-apply").click();
  await expect(table).toHaveCount(0);
  await ribbon(page, "Settings", "earth-networks");
  await expect(links.getByTestId("link-name")).toHaveValue("Rung");
  await expect(links.getByTestId("link-r")).toHaveValue("0.5");
  await expect(links.getByTestId("link-x")).toHaveValue("0.2");
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(table).toHaveCount(0);
});

test("earthing overlay shows one zone or one earth network alone", async ({ page, request }) => {
  await startApp(page);
  await openProject(page, "tests/projects/cov_earthing.gepro");
  // A busbar set to TT gets an electrode of its own
  const session = await activeSession(request);
  const b1 = await page.locator('.sch-element[aria-label*="B1"]').first().getAttribute("data-id");
  await backend(request, "drawing.set_fields", { uids: [b1], values: { earthing_system: "TT" } }, session);
  await ribbon(page, "View", "toggle-earthing");
  const regions = page.getByTestId("earthing-overlay").locator(".sch-earth");
  await expect(regions.first()).toBeAttached();
  const all = await regions.count();
  expect(all).toBeGreaterThan(1);
  const panel = page.getByTestId("earthing-panel");
  const networks = panel.getByTestId("earth-network-list").getByRole("button");
  const badges = page.getByTestId("earth-network-overlay").locator(".sch-network-badge");
  // Everything: all zones and a badge per connection point, naming its network
  // The LV busbar earth carries the installation earth designation RA
  const busbarBadge = badges.filter({ has: page.locator(".sch-network-badge__name", { hasText: "RA B1" }) });
  await expect(busbarBadge).toHaveCount(1);
  await expect(busbarBadge.locator(".sch-network-badge__designation")).toHaveText("RA");
  const allBadges = await badges.count();
  const allNetworks = await networks.count();
  const width = (await panel.boundingBox())!.width;

  // A zone alone: one region, its networks only; the selection does not change
  const zone = panel.getByRole("list", { name: "Earthing zones" }).getByRole("button").filter({ hasText: "from T3" });
  await zone.click();
  await expect(regions).toHaveCount(1);
  expect(await networks.count()).toBeLessThan(allNetworks);
  await expect(networks.filter({ hasText: "RE T3" })).toHaveCount(1);
  expect(await badges.count()).toBeLessThan(allBadges);
  await expect(page.locator(".sch-element--selected")).toHaveCount(0);
  // The panel keeps its width
  expect((await panel.boundingBox())!.width).toBe(width);
  await zone.click();
  await expect(regions).toHaveCount(all);

  // A network alone: no zones, only its badges
  await networks.filter({ hasText: "RA B1" }).click();
  await expect(regions).toHaveCount(0);
  await expect(badges).toHaveCount(1);
  await expect(badges).toHaveAttribute("data-point", "busbar");
  // Themed tooltip on a badge: the connection point and its network
  await badges.hover();
  await expect(page.getByRole("tooltip")).toContainText("Busbar earth");
  await expect(page.getByRole("tooltip")).toContainText("10 Ω");
  if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/earth-networks.png` });
  // Escape shows everything again
  await page.keyboard.press("Escape");
  await expect(regions).toHaveCount(all);
  await expect(badges).toHaveCount(allBadges);

  // A transformer's network: neutral and substation earth badges (no protective conductor point)
  await networks.filter({ hasText: "RE T1" }).click();
  const points = await badges.evaluateAll((nodes) => nodes.map((node) => node.getAttribute("data-point")));
  expect(new Set(points)).toEqual(new Set(["neutral", "body"]));
  await panel.getByTestId("earthing-show-all").click();
  await expect(regions).toHaveCount(all);

  await panel.getByRole("button", { name: "Edit earth networks…" }).click();
  await expect(page.getByTestId("network-table")).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();
});

// Worst earth potential rise per earth network (ADR 0047 §7, C29): shown
// after an analysis, and marked out of date after an edit
test("earth network rows show the worst earth potential rise", async ({ page }) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");
  await ribbon(page, "View", "toggle-earthing");
  const list = page.getByTestId("earth-network-list");
  await expect(list).toBeVisible();
  await expect(list.getByTestId("earth-network-epr")).toHaveCount(0);

  await runAnalysis(page, { exportFolder: false });
  const epr = list.getByRole("button").filter({ hasText: "RE T1" }).getByTestId("earth-network-epr");
  await expect(epr).toHaveText("UE max 2990 V", { timeout: 60_000 });
  if (process.env.C29_SHOTS) await page.screenshot({ path: `${process.env.C29_SHOTS}/light.png` });

  // An edit leaves the value but marks it out of date
  const t1 = page.locator('.sch-element[aria-label*="T1"]').first();
  await t1.dispatchEvent("pointerdown", { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
  await t1.dispatchEvent("pointerup", { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
  await page.keyboard.press("Delete");
  await expect(epr).toHaveText("UE max 2990 V (out of date)");
});

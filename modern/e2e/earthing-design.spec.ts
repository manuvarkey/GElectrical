// SPDX-License-Identifier: GPL-3.0-or-later
// Earthing design workbench (ADR 0080): from a new project to the touch
// voltage on the plan, through the shell and the real backend.
import { expect, test, type Page } from "@playwright/test";
import { activeSession, backend, openProject, runAnalysis, startApp, statusBar } from "./harness";

interface Layout {
  uid: string;
  electrodes: { uid: string; type: string; network: string; values: Record<string, number>; points?: number[][] }[];
  outlines: { uid: string; kind: string; points: number[][]; network: string | null; isolated: boolean }[];
  networks: { uid: string; name: string; r_earth: number; basis: string }[];
  result: { current: boolean; r: number[][] } | null;
}

interface MeasuredLayout {
  values: { soil: string };
  measurements: { readings: { use: boolean }[] };
}

async function layoutOf(page: Page): Promise<Layout> {
  const session = await activeSession(page.request);
  const { layouts } = await backend<{ layouts: { uid: string }[] }>(
    page.request,
    "earthing_design.layouts",
    {},
    session,
  );
  return backend<Layout>(page.request, "earthing_design.layout", { layout: layouts[0]!.uid }, session);
}

const plan = (page: Page) => page.getByTestId("earthing-plan");

/** Screen position of a point of the plan in metres. */
async function at(page: Page, x: number, y: number) {
  const box = (await plan(page).boundingBox())!;
  const [scale, tx, ty] = (await plan(page).getAttribute("data-view"))!.split(",").map(Number) as [
    number,
    number,
    number,
  ];
  return { x: box.x + x * 1000 * scale + tx, y: box.y - y * 1000 * scale + ty };
}
async function click(page: Page, x: number, y: number, modifiers: "Shift"[] = []) {
  const point = await at(page, x, y);
  for (const key of modifiers) await page.keyboard.down(key);
  await page.mouse.move(point.x, point.y);
  await page.mouse.click(point.x, point.y);
  for (const key of modifiers) await page.keyboard.up(key);
}
/** Yaw, pitch, scale and offset of the 3D view. */
async function cameraOf(page: Page) {
  const text = (await page.getByTestId("earthing-3d").getAttribute("data-camera"))!;
  const [yaw, pitch, scale, tx, ty] = text.split(",").map(Number) as [number, number, number, number, number];
  return { yaw, pitch, scale, tx, ty };
}
/** Screen position of a point in the 3D view. */
async function spaceAt(page: Page, x: number, y: number, z: number) {
  const box = (await page.getByTestId("earthing-3d").boundingBox())!;
  const c = await cameraOf(page);
  const away = x * Math.sin(c.yaw) + y * Math.cos(c.yaw);
  return {
    x: box.x + c.tx + c.scale * (x * Math.cos(c.yaw) - y * Math.sin(c.yaw)),
    y: box.y + c.ty - c.scale * (away * Math.sin(c.pitch) + z * Math.cos(c.pitch)),
  };
}
/** Button of an electrode or outline in the left panel. */
const draw = (page: Page, type: string) => page.getByTestId(`draw-${type}`);
const command = (page: Page, id: string) => page.locator(`.eui-ribbon [data-command="${id}"]`);

// A list opened again right after a choice took the focus back from the plan, so that shortcuts did nothing
test("the plan keeps the focus after a list of the properties", async ({ page }) => {
  await startApp(page);
  const session = await activeSession(page.request);
  const networks = [{ name: "Substation earth", r_earth: 10, notes: "" }];
  await backend(page.request, "earthnetworks.set", { networks, links: [] }, session);
  await page.getByRole("tab", { name: "Design", exact: true }).click();
  await page.getByTestId("layout-first").click();
  await page.getByTestId("layout-add-network").selectOption({ label: "Substation earth" });
  await draw(page, "equipment").click();
  for (const [x, y] of [
    [2, 2],
    [4, 2],
    [4, 3],
    [2, 3],
    [2, 2],
  ] as const)
    await click(page, x, y);
  await expect.poll(async () => (await layoutOf(page)).outlines.length).toBe(1);
  await click(page, 3, 2);
  const connected = page.getByTestId("design-properties").locator('[data-field="network"] .q-field');
  await expect(connected).toContainText("Nothing: isolated metal");
  for (const name of ["Nothing: not metal", "Substation earth"]) {
    await connected.click();
    await page.getByRole("option", { name }).click();
  }
  await click(page, 3, 2);
  await expect(plan(page)).toBeFocused();
  // Longer than the lists of Quasar are animated, as the focus was taken only after that
  await page.waitForTimeout(600);
  await expect(plan(page)).toBeFocused();
});

test("draws a layout, calculates it and shows the touch voltage", async ({ page }) => {
  await startApp(page);
  const session = await activeSession(page.request);
  await backend(
    page.request,
    "earthnetworks.set",
    {
      networks: [
        { name: "Substation earth", r_earth: 10, notes: "" },
        { name: "Neutral earth", r_earth: 10, notes: "" },
      ],
      links: [],
    },
    session,
  );

  // The Design tab opens the workbench; Home returns to the schematic
  await page.getByRole("tab", { name: "Design", exact: true }).click();
  await page.getByTestId("layout-first").click();
  await expect(plan(page)).toBeVisible();
  await page.getByRole("tab", { name: "Home", exact: true }).click();
  await expect(page.getByTestId("schematic")).toBeVisible();
  await page.getByRole("tab", { name: "Design", exact: true }).click();
  await expect(plan(page)).toBeVisible();
  // The Report tab takes the place of the workbench, which is there again afterwards
  await page.getByRole("tab", { name: "Report", exact: true }).click();
  await expect(command(page, "export-report-pdf")).toBeVisible();
  await expect(page.getByTestId("report-settings")).toBeVisible();
  await expect(plan(page)).toHaveCount(0);
  await page.getByRole("tab", { name: "Design", exact: true }).click();
  await expect(plan(page)).toBeVisible();

  // Earth networks of the project
  const networks = page.getByTestId("layout-networks");
  await page.getByTestId("layout-add-network").selectOption({ label: "Substation earth" });
  await expect(networks).toContainText("Substation earth");
  await page.getByTestId("layout-add-network").selectOption({ label: "Neutral earth" });
  await expect(networks).toContainText("Neutral earth");
  await networks.getByRole("button", { name: /^Substation earth/ }).click();

  // A closed strip, drawn on the grid and finished with Enter
  await draw(page, "strip").click();
  for (const [x, y] of [
    [1, 1],
    [5, 1],
    [5, 4],
    [1, 4],
    [1, 1],
  ] as const)
    await click(page, x, y);
  await page.keyboard.press("Enter");
  await expect.poll(async () => (await layoutOf(page)).electrodes.length).toBe(1);

  // Rods: Shift continues, the plain click ends
  await draw(page, "rod").click();
  await expect(page.getByTestId("mode-panel")).toBeVisible();
  await click(page, 1, 1, ["Shift"]);
  await expect.poll(async () => (await layoutOf(page)).electrodes.length).toBe(2);
  await click(page, 5, 4);
  await expect.poll(async () => (await layoutOf(page)).electrodes.length).toBe(3);
  // One rod for the other earth network
  await networks.getByRole("button", { name: /^Neutral earth/ }).click();
  await draw(page, "rod").click();
  await click(page, 9, 2);
  await expect.poll(async () => (await layoutOf(page)).electrodes.length).toBe(4);

  // Equipment connected to the substation earth
  await draw(page, "equipment").click();
  for (const [x, y] of [
    [2, 2],
    [4, 2],
    [4, 3],
    [2, 3],
    [2, 2],
  ] as const)
    await click(page, x, y);
  await expect.poll(async () => (await layoutOf(page)).outlines.length).toBe(1);
  // A fence is an open line: a click on its first point closes it
  await draw(page, "fence").click();
  for (const [x, y] of [
    [0, 0],
    [6, 0],
    [6, 5],
    [0, 5],
    [0, 0],
  ] as const)
    await click(page, x, y);
  await expect.poll(async () => (await layoutOf(page)).outlines.length).toBe(2);
  expect((await layoutOf(page)).outlines[1]!.points).toEqual([
    [0, 0],
    [6, 0],
    [6, 5],
    [0, 5],
    [0, 0],
  ]);
  await click(page, 3, 2);
  let layout = await layoutOf(page);
  const [grid, neutral] = layout.networks as [Layout["networks"][0], Layout["networks"][0]];
  expect(layout.electrodes[0]!.points).toEqual([
    [1, 1],
    [5, 1],
    [5, 4],
    [1, 4],
    [1, 1],
  ]);
  expect(layout.electrodes.map((e) => e.network)).toEqual([grid.uid, grid.uid, grid.uid, neutral.uid]);
  expect([layout.electrodes[1]!.values.x, layout.electrodes[2]!.values.y]).toEqual([1, 4]);
  // Metal without an earth network is checked as isolated metal, or left out as no metal
  const connected = page.getByTestId("design-properties").locator('[data-field="network"] .q-field');
  await expect(connected).toContainText("Nothing: isolated metal");
  await connected.click();
  await page.getByRole("option", { name: "Nothing: not metal" }).click();
  await expect.poll(async () => (await layoutOf(page)).outlines.map((o) => o.isolated)).toEqual([false, true]);
  await connected.click();
  await page.getByRole("option", { name: "Substation earth" }).click();
  await expect.poll(async () => (await layoutOf(page)).outlines[0]!.network).toBe(grid.uid);

  // Move with a drag and a click, then undo
  const rod = await at(page, 9, 2);
  await page.mouse.move(rod.x, rod.y);
  await page.mouse.down();
  await page.mouse.move(rod.x + 20, rod.y, { steps: 4 });
  await page.mouse.up();
  await expect(page.getByTestId("moving")).toBeVisible();
  await click(page, 10, 2);
  await expect.poll(async () => (await layoutOf(page)).electrodes[3]!.values.x).toBe(10);
  await page.keyboard.press("Control+z");
  await expect.poll(async () => (await layoutOf(page)).electrodes[3]!.values.x).toBe(9);

  // Copy and paste
  await page.keyboard.press("Control+c");
  await page.keyboard.press("Control+v");
  await click(page, 9, 4);
  await expect.poll(async () => (await layoutOf(page)).electrodes.length).toBe(5);
  await expect(statusBar(page)).toContainText("1 selected");
  await page.keyboard.press("Delete");
  await expect.poll(async () => (await layoutOf(page)).electrodes.length).toBe(4);

  // Calculate: the resistances go to the earth networks of the project
  await command(page, "design-solve").click();
  await expect.poll(async () => (await layoutOf(page)).result?.current).toBe(true);
  layout = await layoutOf(page);
  expect(layout.networks[0]!.r_earth).toBeCloseTo(layout.result!.r[0]![0]!, 5);
  // The summary opens over the plan. No analysis was run, so there is nothing to run again
  const panel = page.getByTestId("map-panel");
  await expect(panel.getByTestId("design-resistances")).toContainText("Substation earth");
  await expect(page.getByTestId("run-analysis")).toHaveCount(0);

  // Earth current and the touch voltage on the plan
  await command(page, "design-map-touch").click();
  await expect(panel).toContainText("Enter the earth current");
  await plan(page).press("Escape");
  await page.getByRole("tab", { name: "Properties", exact: true }).click();
  const current = page.getByTestId("earth-currents").getByLabel("Substation earth (A)", { exact: true });
  await current.fill("100");
  await current.press("Tab");
  await expect(page.getByTestId("earthing-map")).toBeVisible();
  await expect(page.getByTestId("map-panel")).toContainText("Highest");
  await expect(page.getByTestId("map-highest")).toContainText("limit 199 V");
  await expect(page.getByTestId("map-highest")).not.toContainText("above");
  // The current density of the electrodes, for 100 Ohm.m and 0.5 s
  await expect(panel.getByTestId("density")).toContainText("within the limit of 1071 A/m²");
  // Results of one part of the layout
  const results = page.getByTestId("design-results");
  await click(page, 3, 2);
  await page.getByRole("tab", { name: "Results", exact: true }).click();
  await expect(results).toContainText("Highest touch voltage");
  // It is worked out without the map too
  await command(page, "design-map-touch").click();
  await expect(page.getByTestId("earthing-map")).toHaveCount(0);
  await expect(results).toContainText("Highest touch voltage");
  // Voltages along a line drawn on the plan, from A to B
  await command(page, "design-profile").click();
  await click(page, 0, 3);
  await click(page, 6, 3);
  const profile = page.getByTestId("profile-dialog");
  await expect(profile).toContainText("A (0.0, 3.0 m) to B (6.0, 3.0 m), 6.00 m");
  await expect(profile.getByRole("group", { name: "Voltages along the line" })).toBeVisible();
  await expect(page.getByTestId("profile-line")).toBeVisible();
  // The dialog is modeless: moved by its title bar, it leaves the plan usable for a new line, which replaces the last
  // (after its opening animation, during which it takes no pointer events)
  await expect
    .poll(async () => (await page.getByRole("dialog").locator(".eui-dialog").boundingBox())?.width)
    .toBeCloseTo(720, 0);
  const heading = (await page.getByRole("dialog").locator(".eui-dialog__header").boundingBox())!;
  await page.mouse.move(heading.x + 20, heading.y + 10);
  await page.mouse.down();
  await page.mouse.move(heading.x + 320, heading.y + 140, { steps: 5 });
  await page.mouse.up();
  // A resized dialog keeps its size when it is moved
  const card = page.getByRole("dialog").locator(".eui-dialog");
  await card.evaluate((element) => (element.style.width = "640px"));
  await page.mouse.move(heading.x + 340, heading.y + 150);
  await page.mouse.down();
  await page.mouse.move(heading.x + 330, heading.y + 140, { steps: 3 });
  await page.mouse.up();
  await expect(card).toHaveCSS("width", "640px");
  await command(page, "design-profile").click();
  await expect(command(page, "design-profile")).toHaveAttribute("aria-pressed", "true");
  await click(page, 0, 3);
  await click(page, 4, 3);
  await expect(profile).toContainText("A (0.0, 3.0 m) to B (4.0, 3.0 m), 4.00 m");
  // Kept under a name: it is listed in the left panel, and can be removed again
  await page.getByLabel("Name of the line").fill("Gate");
  await page.getByTestId("profile-save").click();
  await expect(page.getByRole("dialog")).toContainText("Voltages along Gate");
  await expect(page.getByTestId("layout-lines")).toContainText("Gate");
  await page.getByTestId("profile-remove").click();
  await expect(profile).toHaveCount(0);
  await expect(page.getByTestId("layout-lines")).not.toContainText("Gate");
  await click(page, 5, 4);
  await expect(results).toContainText("IE");
  await expect(results).toContainText("Current density within the limit of 1");
  await plan(page).press("Escape");
  await expect(results).toContainText("RT to Substation earth");
  // A map opens the results, with more steps and without the contour lines
  await page.getByRole("tab", { name: "Properties", exact: true }).click();
  await command(page, "design-map-potential").click();
  await expect(results).toBeVisible();
  const bands = page.getByTestId("earthing-map").locator("path[fill]");
  await expect(bands.first()).toBeVisible();
  const before8 = await bands.count();
  await page.getByTestId("map-steps").fill("20");
  await page.getByTestId("map-steps").press("Tab");
  await expect.poll(() => bands.count()).toBeGreaterThan(before8);
  const contours = page.getByTestId("earthing-map").locator("path:not([fill])");
  await expect(contours.first()).toBeVisible();
  await command(page, "design-lines").click();
  await expect(contours).toHaveCount(0);

  // The 3D view takes the place of the plan and turns with the mouse and keys
  await command(page, "design-3d").click();
  const space = page.getByTestId("earthing-3d");
  await expect(space).toBeVisible();
  await expect(plan(page)).toHaveCount(0);
  const before = await cameraOf(page);
  const box = (await space.boundingBox())!;
  await page.mouse.move(box.x + 200, box.y + 250);
  await page.mouse.down();
  await page.mouse.move(box.x + 260, box.y + 270, { steps: 3 });
  await page.mouse.up();
  const turned = await cameraOf(page);
  expect(turned.yaw).not.toBeCloseTo(before.yaw, 2);
  expect(turned.pitch).not.toBeCloseTo(before.pitch, 2);
  // Also until the electrodes are seen from below
  await page.mouse.move(box.x + 200, box.y + 400);
  await page.mouse.down();
  await page.mouse.move(box.x + 200, box.y + 100, { steps: 3 });
  await page.mouse.up();
  expect((await cameraOf(page)).pitch).toBeLessThan(0);
  await page.mouse.move(box.x + 200, box.y + 100);
  await page.mouse.down();
  await page.mouse.move(box.x + 200, box.y + 400, { steps: 3 });
  await page.mouse.up();
  expect((await cameraOf(page)).pitch).toBeGreaterThan(0.5);
  const upright = await cameraOf(page);
  // The right button moves the view, Ctrl with the wheel zooms, F fits it again
  await page.mouse.move(box.x + 200, box.y + 250);
  await page.mouse.down({ button: "right" });
  await page.mouse.move(box.x + 230, box.y + 260, { steps: 3 });
  await page.mouse.up({ button: "right" });
  const moved = await cameraOf(page);
  expect([moved.tx - upright.tx, moved.ty - upright.ty, moved.yaw]).toEqual([
    expect.closeTo(30, 1),
    expect.closeTo(10, 1),
    upright.yaw,
  ]);
  await page.keyboard.down("Control");
  await page.mouse.wheel(0, -100);
  await page.keyboard.up("Control");
  await expect.poll(async () => (await cameraOf(page)).scale).toBeGreaterThan(moved.scale);
  await page.keyboard.press("f");
  // The pointer reads the current of the rod of the neutral earth, a click selects it
  const buried = await spaceAt(page, 9, 2, -2);
  await page.mouse.move(buried.x, buried.y);
  const readout = page.getByTestId("space-readout");
  await expect(readout).toContainText("Neutral earth");
  await expect(readout).toContainText(/Current into the soil: 0 A/);
  await page.mouse.click(buried.x, buried.y);
  await expect(statusBar(page)).toContainText("1 selected");
  await page.getByRole("tab", { name: "Properties", exact: true }).click();
  // The surface gives the voltage at the pointer
  const top = await spaceAt(page, 3, 2.5, 0);
  await page.mouse.move(top.x, top.y - 60);
  await expect(readout).toContainText(/Surface potential: .* V at X/);
  await space.press("Escape");
  await expect(statusBar(page)).toContainText("Nothing selected");
  // The current density of the pieces of the electrodes, with its colours in the results panel
  await command(page, "design-density").click();
  await expect(page.getByLabel("Colours of the current density").locator("li").first()).toContainText("A/m²");
  // A drawing tool returns to the plan, and the button of the map turns it off
  await draw(page, "rod").click();
  await expect(plan(page)).toBeVisible();
  await plan(page).press("Escape");
  await command(page, "design-map-potential").click();
  await expect(page.getByTestId("earthing-map")).toHaveCount(0);

  // The network dialog of the ribbon shows calculated resistances locked
  await command(page, "earth-networks").click();
  const row = page.getByTestId("network-table").locator("tbody tr").first();
  await expect(row.getByTestId("network-r")).toHaveAttribute("readonly", "");
  await expect(row.getByTestId("network-delete")).toBeDisabled();
  // and what the networks do to each other through the soil
  const coupling = page.getByTestId("coupling-table").locator("tbody tr");
  await expect(coupling).toHaveCount(1);
  await expect(coupling).toContainText("Substation earth");
  await expect(coupling).toContainText("Neutral earth");
});

test("takes the earth currents from a fault of the analysis", async ({ page }) => {
  await startApp(page);
  await openProject(page, "tests/projects/cov_earth_cases.gepro");
  const session = await activeSession(page.request);
  const call = <T>(method: string, params: Record<string, unknown>) =>
    backend<T>(page.request, method, params, session);
  const { value: layout } = await call<{ value: string }>("earthing_design.add_layout", { name: "Site" });
  const networks = (await call<{ uid: string; r_earth: number }[]>("earthnetworks.get", {})).filter((n) => n.r_earth);
  for (const [index, network] of networks.entries()) {
    await call("earthing_design.add_network", { layout, network: network.uid });
    await call("earthing_design.add", {
      layout,
      electrodes: [{ type: "rod", network: network.uid, values: { x: 10 * index, y: 0 } }],
    });
  }
  await page.getByRole("tab", { name: "Design", exact: true }).click();
  await command(page, "design-solve").click();
  await expect.poll(async () => (await layoutOf(page)).result?.current).toBe(true);
  await runAnalysis(page);
  await expect(statusBar(page)).toContainText("Results current", { timeout: 60_000 });

  await page.getByRole("tab", { name: "Design", exact: true }).click();
  // The faults are in the properties of the layout, and in the results panel
  const source = page.getByTestId("design-properties").getByTestId("current-source");
  await source.selectOption({ index: 1 });
  // The currents of a fault and its data are read-only fields
  const currents = page.getByTestId("earth-currents");
  await expect(currents.getByLabel("Earth fault current (kA)", { exact: true })).toHaveAttribute("readonly", "");
  // The limits are for the time of this fault, until the user enters another one
  const duration = page.getByTestId("fault-duration");
  await expect(duration).toContainText("Earth fault at");
  await page.getByRole("combobox", { name: "Fault duration from" }).click();
  await page.getByRole("option", { name: "Value entered here" }).click();
  await expect(currents.getByLabel("Fault duration for the limits", { exact: true })).toHaveValue("0.5 s");
  await expect(duration).toContainText("Entered in the layout");
  await page.getByRole("combobox", { name: "Fault duration from" }).click();
  await page.getByRole("option", { name: "Fault of the analysis" }).click();
  await expect(duration).not.toContainText("Entered in the layout");
  await command(page, "design-map-potential").click();
  await expect(page.getByTestId("map-panel")).toContainText("Highest");

  // Other resistances after a change: the program asks whether to run the analysis again
  const { electrodes } = await layoutOf(page);
  await call("earthing_design.set", { layout, uids: [electrodes[0]!.uid], changes: { values: { length: 6 } } });
  await command(page, "design-solve").click();
  await page.getByTestId("run-analysis").click();
  await expect(statusBar(page)).toContainText("Analysis:");
  await expect(statusBar(page)).not.toContainText("Analysis:", { timeout: 60_000 });
  // The fault gives its new currents, so nothing is out of date
  const panel = page.getByTestId("map-panel");
  await expect(panel).toContainText("Highest");
  await expect(panel).not.toContainText("has other currents");
  await expect(panel).not.toContainText("earlier analysis");
  await page.getByRole("tab", { name: "Home", exact: true }).click();
  await expect(statusBar(page)).toContainText("Results current");
  await page.getByRole("tab", { name: "Design", exact: true }).click();
  await panel.getByTestId("current-source").selectOption({ index: 0 });
  await page.getByRole("tab", { name: "Properties", exact: true }).click();
  // Typed values can be changed again
  const typed = page.getByTestId("earth-currents").getByRole("textbox").first();
  await expect(typed).toBeVisible();
  await expect(typed).not.toHaveAttribute("readonly", "");
});

test("the 3D view gets the elements after a new calculation of an unchanged layout", async ({ page }) => {
  await startApp(page);
  await openProject(page, "tests/projects/cov_earth_cases.gepro");
  const session = await activeSession(page.request);
  const call = <T>(method: string, params: Record<string, unknown>) =>
    backend<T>(page.request, method, params, session);
  const networks = (await call<{ uid: string; r_earth: number }[]>("earthnetworks.get", {})).filter((n) => n.r_earth);
  // The program keeps the last four solutions, so the fifth takes that of the first layout away
  for (const [index, network] of networks.slice(0, 5).entries()) {
    const { value: layout } = await call<{ value: string }>("earthing_design.add_layout", { name: `Site ${index}` });
    await call("earthing_design.add_network", { layout, network: network.uid });
    await call("earthing_design.add", {
      layout,
      electrodes: [{ type: "rod", network: network.uid, values: { x: 0, y: 0, length: 2 + index / 2 } }],
    });
    const { job } = await call<{ job: string }>("earthing_design.solve", { layout });
    await expect.poll(async () => (await call<{ status: string }>("analysis.job", { job })).status).toBe("finished");
  }
  await page.getByRole("tab", { name: "Design", exact: true }).click();
  await command(page, "design-layout").click();
  await page.getByRole("menuitemradio", { name: /^Site 0/ }).click();
  // The current density opens the 3D view
  await command(page, "design-density").click();
  await expect(page.getByTestId("earthing-3d")).toBeVisible();
  const panel = page.getByTestId("map-panel");
  await expect(panel).toContainText("not in memory");
  await command(page, "design-solve").click();
  await expect(panel).not.toContainText("not in memory");
});

test("soil in two layers: the section among the fields, the results and the 3D view", async ({ page }) => {
  await startApp(page);
  const session = await activeSession(page.request);
  const call = <T>(method: string, params: Record<string, unknown>) =>
    backend<T>(page.request, method, params, session);
  await call("earthnetworks.set", { networks: [{ name: "Site earth", r_earth: 10, notes: "" }], links: [] });
  const [network] = await call<{ uid: string }[]>("earthnetworks.get", {});
  const { value: layout } = await call<{ value: string }>("earthing_design.add_layout", { name: "Site" });
  await call("earthing_design.add_network", { layout, network: network!.uid });
  const corners = [0, 20].flatMap((x) => [0, 20].map((y) => ({ x, y })));
  await call("earthing_design.add", {
    layout,
    electrodes: [
      { type: "mesh", network: network!.uid, values: { length_x: 20, length_y: 20, n_x: 5, n_y: 5 } },
      ...corners.map((place) => ({ type: "rod", network: network!.uid, values: { ...place, length: 6 } })),
    ],
  });
  await page.getByRole("tab", { name: "Design", exact: true }).click();

  // The soil is chosen with the keyboard; each value is one undo step
  await command(page, "design-data").click();
  const data = page.getByTestId("design-data");
  await expect(data.getByRole("img", { name: /Uniform soil of 100/ })).toBeVisible();
  await data.getByRole("combobox", { name: "Soil resistivity from" }).focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  const depth = data.getByRole("textbox", { name: "Upper layer depth (m)" });
  await expect(depth).toBeVisible();
  await expect(data).toContainText("Both layers have the same resistivity");
  for (const [name, value] of [
    ["Upper layer (Ω·m)", "103"],
    ["Lower layer (Ω·m)", "462"],
    ["Upper layer depth (m)", "3.14"],
  ] as const) {
    const box = data.getByRole("textbox", { name });
    await box.fill(value);
    await box.press("Enter");
    await expect(box).toHaveValue(value);
  }
  await expect(data.getByRole("img", { name: /103 Ω·m down to 3.14 m, 462 Ω·m below/ })).toBeVisible();
  await expect(data).toContainText("4 of 5 electrodes reach the lower layer.");
  await page.getByRole("button", { name: "Close", exact: true }).last().click();

  await command(page, "design-solve").click();
  await expect.poll(async () => (await layoutOf(page)).result?.r[0]?.[0] ?? 0).toBeCloseTo(5.3, 1);

  // The switch belongs to the 3D view and is on at first
  const soil = command(page, "design-soil");
  await expect(soil).toBeDisabled();
  await command(page, "design-3d").click();
  await expect(soil).toBeEnabled();
  await expect(soil).toHaveAttribute("aria-pressed", "true");
  const badge = page.getByTestId("earthing-3d").locator('[data-badge="soil"]');
  await expect(badge).toHaveText("Lower layer from 3.14 m");
  await soil.click();
  await expect(badge).toHaveCount(0);
  await soil.click();
  await expect(badge).toBeVisible();
});

test("backfill: its fields by keyboard, the plan, the 3D view, the results and the current density at the metal", async ({
  page,
}) => {
  await startApp(page);
  const session = await activeSession(page.request);
  const call = <T>(method: string, params: Record<string, unknown>) =>
    backend<T>(page.request, method, params, session);
  await call("earthnetworks.set", { networks: [{ name: "Site earth", r_earth: 10, notes: "" }], links: [] });
  const [network] = await call<{ uid: string }[]>("earthnetworks.get", {});
  const { value: layout } = await call<{ value: string }>("earthing_design.add_layout", { name: "Site" });
  await call("earthing_design.add_network", { layout, network: network!.uid });
  await call("earthing_design.add", {
    layout,
    electrodes: [
      { type: "rod", network: network!.uid, values: { x: 0, y: 0 } },
      { type: "plate", network: network!.uid, values: { x: 3, y: 0, backfill: "Bentonite" } },
    ],
  });
  await call("earthing_design.set_layout", { layout, currents: { [network!.uid]: 1500 } });
  await page.getByRole("tab", { name: "Design", exact: true }).click();
  const drawn = page.getByTestId("backfill").locator("path");
  await expect(drawn).toHaveCount(1);

  // Chosen with the keyboard; only the fields of the material and the shape are shown
  await click(page, 0, 0);
  const fields = page.getByTestId("design-properties");
  await expect(fields.getByRole("textbox", { name: "Hole diameter (mm)" })).toHaveCount(0);
  await fields.getByRole("combobox", { name: /^Backfill/ }).focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  const hole = fields.getByRole("textbox", { name: "Hole diameter (mm)" });
  await expect(hole).toHaveValue("150");
  await expect(drawn).toHaveCount(2);
  await expect(fields).toContainText(
    /This rod alone: .* without backfill\. The effect on the whole layout is smaller\./,
  );
  // A hole that does not enclose the rod is explained at the field and among the warnings
  await hole.fill("5");
  await hole.press("Enter");
  await expect(fields).toContainText("hole must be wider");
  await hole.fill("200");
  await hole.press("Enter");
  await expect(fields).not.toContainText("hole must be wider");

  await command(page, "design-solve").click();
  await expect.poll(async () => (await layoutOf(page)).result?.current ?? false).toBe(true);
  const panel = page.getByTestId("map-panel");
  await expect(panel.getByTestId("density")).toContainText("at the metal), above the limit of");
  await page.getByRole("tab", { name: "Results", exact: true }).last().click();
  const results = page.getByTestId("design-results");
  await expect(results.getByTestId("component-results")).toContainText("Current density, at the edge of the backfill");
  await expect(results.getByTestId("component-verdict")).toContainText(
    "Current density at the metal above the limit of",
  );

  // In 3D the pieces with a current density are those of the edge of the backfill, not of the metal
  await command(page, "design-3d").click();
  await expect(page.getByTestId("earthing-3d")).toBeVisible();
  await command(page, "design-density").click();
  await expect(panel).toContainText("Current density of each piece");
  const middle = await spaceAt(page, 0, 0, -2);
  await page.mouse.move(middle.x, middle.y);
  await expect(page.getByTestId("space-readout")).toContainText("This piece of the edge of the backfill");
});

test("the checks name the worst outline, the highest value of the map is no check, and the view fits beside the results", async ({
  page,
}) => {
  await startApp(page);
  const session = await activeSession(page.request);
  const call = <T>(method: string, params: Record<string, unknown>) =>
    backend<T>(page.request, method, params, session);
  await call("earthnetworks.set", { networks: [{ name: "Site earth", r_earth: 10, notes: "" }], links: [] });
  const [network] = await call<{ uid: string }[]>("earthnetworks.get", {});
  const { value: layout } = await call<{ value: string }>("earthing_design.add_layout", { name: "Site" });
  await call("earthing_design.add_network", { layout, network: network!.uid });
  await call("earthing_design.add", {
    layout,
    electrodes: [
      { type: "mesh", network: network!.uid, values: { length_x: 20, length_y: 20, n_x: 5, n_y: 5, element_size: 1 } },
    ],
  });
  await call("earthing_design.set_layout", {
    layout,
    values: { limit: "IEEE 80, 50 kg" },
    currents: { [network!.uid]: 500 },
  });
  await page.getByRole("tab", { name: "Design", exact: true }).click();
  await expect(page.getByTestId("earthing-plan")).toBeVisible();

  // The results open beside the drawing: it is fitted again, as nobody has moved it
  await command(page, "design-solve").click();
  const panel = page.getByTestId("map-panel");
  await expect(page.getByTestId("density")).toBeVisible();
  const mesh = page.getByTestId("earthing-plan").locator("[data-id]").first();
  const right = async () => {
    const [drawn, results] = [await mesh.boundingBox(), await panel.boundingBox()];
    return results!.x - (drawn!.x + drawn!.width);
  };
  await expect.poll(right).toBeGreaterThan(0);

  // Without outlines nothing is checked, and the value of the map is not judged
  await command(page, "design-map-touch").click();
  const highest = page.getByTestId("map-highest");
  await expect(highest).toContainText(/Highest on the map [\d.]+ V, limit [\d.]+ V/);
  const check = page.getByTestId("outlines-check");
  await expect(check).toContainText("Touch voltage not checked");

  // The worst of two outlines is named with its value
  const square = (a: number, b: number) => [
    [a, a],
    [b, a],
    [b, b],
    [a, b],
  ];
  await call("earthing_design.add", {
    layout,
    outlines: [
      { kind: "fence", name: "North fence", network: network!.uid, points: [...square(-6, 26), [-6, -6]] },
      { kind: "fence", network: network!.uid, points: [...square(-2, 22), [-2, -2]] },
    ],
  });
  await expect(check).toContainText(
    /North fence: touch voltage [\d.]+ V, above the limit of [\d.]+ V\. 1 more outline is above it/,
    { timeout: 30000 },
  );
  await expect(check.getByRole("button", { name: "Select" })).toBeVisible();

  // The step voltage can occur anywhere, so its highest value is a check, also without its map. Opening the map then
  // needs no calculation
  const step = page.getByTestId("step-check");
  await expect(step).toContainText(/Step voltage [\d.]+ V at X .*(within|above) the limit/, { timeout: 30000 });
  const value = (await step.textContent())!.match(/[\d.]+ V/)![0];
  await command(page, "design-map-step").click();
  await expect(page.getByTestId("map-highest")).toContainText(`Highest on the map ${value}`, { timeout: 1000 });
  // Another earth current: worked out again by itself
  await call("earthing_design.set_layout", { layout, currents: { [network!.uid]: 250 } });
  await expect(step).not.toContainText(value);
  await expect(step).toContainText(/Step voltage [\d.]+ V at X .*(within|above) the limit/);
});

test("the chart of the soil measurements follows the size of the window", async ({ page }) => {
  await startApp(page);
  const session = await activeSession(page.request);
  const call = <T>(method: string, params: Record<string, unknown>) =>
    backend<T>(page.request, method, params, session);
  const { value: layout } = await call<{ value: string }>("earthing_design.add_layout", { name: "Site" });
  const readings = Array.from({ length: 20 }, (_item, index) => ({
    use: true,
    spacing: index + 1,
    resistance: Number((20 / (index + 1)).toPrecision(3)),
  }));
  await call("earthing_design.set_measurements", { layout, readings });
  await page.getByRole("tab", { name: "Design", exact: true }).click();
  await command(page, "design-data").click();
  await page
    .getByTestId("design-data")
    .getByRole("button", { name: /^Soil measurements/ })
    .click();
  const card = page.getByRole("dialog", { name: "Soil measurements" }).locator(".eui-dialog");
  const chart = page.getByTestId("measurements-chart");
  await expect(chart).toBeVisible();
  const height = async (item: typeof card) => Math.round((await item.boundingBox())!.height);
  await page.waitForTimeout(500); // the opening animation scales the window
  const opened = [await height(card), await height(chart)];
  // The window keeps its size while the rows scroll in the table
  await page.waitForTimeout(700);
  expect([await height(card), await height(chart)]).toEqual(opened);

  const box = (await card.boundingBox())!;
  const grip = [box.x + box.width - 4, box.y + box.height - 4] as const;
  await page.mouse.move(...grip);
  await page.mouse.down();
  await page.mouse.move(grip[0] - 40, grip[1] - 60, { steps: 6 });
  await page.mouse.up();
  await expect.poll(() => height(card)).toBeLessThan(opened[0]! - 40);
  // The chart gives up what the window lost, and nothing has to be scrolled but the rows
  await expect.poll(async () => (await height(chart)) - (await height(card))).toBe(opened[1]! - opened[0]!);
  await expect
    .poll(() => card.locator(".eui-dialog__content").evaluate((item) => item.scrollHeight - item.clientHeight))
    .toBe(0);
});

test.describe("soil measurements", () => {
  test.use({ permissions: ["clipboard-read", "clipboard-write"] });

  test("readings by keyboard and paste, the soil found, and taking it as one undo step", async ({ page }) => {
    await startApp(page);
    const session = await activeSession(page.request);
    await backend(page.request, "earthing_design.add_layout", { name: "Site" }, session);
    const detail = () => layoutOf(page) as unknown as Promise<MeasuredLayout>;
    await page.getByRole("tab", { name: "Design", exact: true }).click();
    await command(page, "design-data").click();
    const data = page.getByTestId("design-data");
    await data.getByRole("button", { name: /^Soil measurements…/ }).click();
    const window = page.getByTestId("soil-measurements");
    const take = page.getByTestId("use-measurements");
    const cell = (name: string, row: number) => window.getByRole("textbox", { name: `${name}, row ${row}` });
    const spacing = (row: number) => cell("Spacing (m)", row);
    const resistance = (row: number) => cell("Resistance (Ω)", row);
    await expect(take).toBeDisabled();

    // Step 1: two readings with the keyboard alone. The first one is stored when both values are there
    await spacing(1).focus();
    await page.keyboard.type("1");
    await page.keyboard.press("Tab");
    await page.keyboard.type("16.4");
    await page.keyboard.press("Enter");
    await expect(spacing(2)).toBeFocused();
    await page.keyboard.type("2");
    await page.keyboard.press("Enter");
    await expect(resistance(2)).toBeFocused();
    await page.keyboard.type("9.2");
    await page.keyboard.press("Enter");
    await expect.poll(async () => (await detail()).measurements.readings.length).toBe(2);
    await expect(window).toContainText("Use readings of at least 3 different spacings");
    await expect(take).toBeDisabled();

    // Step 2: the others from a spreadsheet that shows decimal commas
    await page.evaluate(() => navigator.clipboard.writeText("4\t5,95\r\n8\t4,35\r\n16\t3,1\r\n32\t1,94\r\n"));
    await expect(spacing(3)).toBeFocused();
    await page.keyboard.press("Control+V");
    await expect(window).toContainText("Commas were read as decimal signs: 5,95 as 5.95.");
    const soil = page.getByTestId("measurements-soil");
    await expect(soil).toContainText("103.1");
    await expect(soil).toContainText("461.7");
    await expect(soil).toContainText("1.9 %");
    await expect(page.getByTestId("measurements-chart").locator("canvas")).toBeVisible();
    expect((await detail()).values.soil).toBe("Project value");

    // Step 3: wrong text stays with its error, and Escape takes it back without closing the window
    await resistance(3).fill("-5");
    await resistance(3).press("Enter");
    await expect(resistance(3)).toHaveAttribute("aria-invalid", "true");
    await expect(resistance(3)).toHaveValue("-5");
    await resistance(3).press("Escape");
    await expect(resistance(3)).toHaveValue("5.95");
    await expect(resistance(3)).not.toHaveAttribute("aria-invalid");

    // Step 4: the box in the heading switches all readings
    const all = window.getByRole("checkbox", { name: "Use, all rows" });
    await all.uncheck();
    await expect(take).toBeDisabled();
    await all.check();
    await window.getByRole("checkbox", { name: "Use, row 6" }).uncheck();
    await expect(all).toHaveJSProperty("indeterminate", true);
    await expect(soil).toContainText("450.5");

    // Step 5: the layers become the soil of the layout, and one undo takes them back
    await take.click();
    await expect(window).toBeHidden();
    await expect(data).toContainText("The soil values are from the soil measurements.");
    const lower = data.getByRole("textbox", { name: "Lower layer (Ω·m)" });
    await expect(lower).toHaveValue("450.5");
    expect((await detail()).values.soil).toBe("Two layers");
    await lower.fill("400");
    await lower.press("Enter");
    await expect(data).toContainText("The soil values were changed by hand");
    await backend(page.request, "history.undo", {}, session);
    await backend(page.request, "history.undo", {}, session);
    const undone = await detail();
    expect(undone.values.soil).toBe("Project value");
    expect(undone.measurements.readings.map((item) => item.use)).toEqual([true, true, true, true, true, false]);
  });
});

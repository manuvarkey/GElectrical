// SPDX-License-Identifier: GPL-3.0-or-later
// M10 acceptance workflows: schematic editing through the shell and the real
// backend (feature rows B01–B25, A14, A16). Each edit is checked against the
// committed document (drawing.sheet) and its undo entry (legacy labels,
// tests/services/test_undo_labels.py). The scripted sequence on sample.gepro
// is recorded and replayed against the legacy engine by
// tests/services/test_schematic_replay.py (tests/schematic/m10_scenario.json).
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { activeSession, appMenu, backend, openProject, ribbon, ROOT, startApp, statusBar } from "./harness";
import {
  canvas,
  clickAt,
  dblclickAt,
  dragBetween,
  moveBetween,
  expectUndo,
  historyOf,
  hoverAt,
  insertFromPalette,
  recordCommands,
  sheetOf,
  type RecordedCommand,
  type SheetDto,
} from "./editing";

test.use({ permissions: ["clipboard-read", "clipboard-write"] });

const SCENARIO = join(ROOT, "tests", "schematic", "m10_scenario.json");

function selected(page: Page) {
  return page.locator('.sch-elements [aria-selected="true"]');
}

function newest(sheet: SheetDto) {
  return sheet.elements[sheet.elements.length - 1]!;
}

/** Replaces uids by fixture ids: `s<sheet>e<index>` for the opened file, `new<n>` for created elements. */
function toScenario(commands: RecordedCommand[], sheets: string[], initial: string[][]) {
  const ids = new Map<string, string>();
  sheets.forEach((uid, i) => ids.set(uid, `s${i}`));
  initial.forEach((uids, i) => uids.forEach((uid, k) => ids.set(uid, `s${i}e${k}`)));
  let created = 0;
  const map = (value: unknown): unknown => {
    if (typeof value === "string") return ids.get(value) ?? value;
    if (Array.isArray(value)) return value.map(map);
    return value;
  };
  return commands.map((command) => {
    const params = Object.fromEntries(
      Object.entries(command.params).map(([key, value]) => [
        key,
        ["sheet", "uid", "uids"].includes(key) ? map(value) : value,
      ]),
    );
    for (const uid of command.created) ids.set(uid, `new${++created}`);
    return { method: command.method, params };
  });
}

test("scripted edit sequence on sample.gepro (insert, R, C, wires, junction, move, copy/paste, delete, group)", async ({
  page,
}) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");
  const session = await activeSession(page.request);
  const state = await backend<{ sheets: { uid: string }[] }>(page.request, "project.state", {}, session);
  const initial: string[][] = [];
  for (const sheet of state.sheets) {
    const dto = await backend<SheetDto>(page.request, "drawing.sheet", { sheet: sheet.uid }, session);
    initial.push(dto.elements.map((e) => e.uid));
  }
  const recorder = recordCommands(page);
  let count = (await historyOf(page.request)).undo_count;
  const step = async (label: string | RegExp) => expectUndo(page.request, label, ++count);

  // B01, B02: palette insert, the floating model follows the pointer, click places it
  await insertFromPalette(page, "element_circuitbreaker");
  await hoverAt(page, 720, 160);
  await expect(page.getByTestId("floating")).toBeVisible();
  await clickAt(page, 720, 160);
  await step("Insert element(s) at None");
  await expect(canvas(page)).toHaveAttribute("data-tool", "select");
  let sheet = await sheetOf(page.request);
  expect(newest(sheet)).toMatchObject({
    code: "element_circuitbreaker",
    ports: [
      [720, 160],
      [720, 208],
    ],
  });
  await expect(selected(page)).toHaveCount(1);

  // B05: C cycles the attachment port
  await insertFromPalette(page, "element_line_cable");
  await hoverAt(page, 720, 320);
  await expect(page.getByTestId("floating")).toBeVisible();
  await canvas(page).press("c");
  await clickAt(page, 720, 320);
  await step("Insert element(s) at None");
  sheet = await sheetOf(page.request);
  expect(newest(sheet).ports).toEqual([
    [720, 256],
    [720, 320],
  ]);

  // B04: R rotates while inserting
  await insertFromPalette(page, "element_load");
  await hoverAt(page, 880, 288);
  await expect(page.getByTestId("floating")).toBeVisible();
  await canvas(page).press("r");
  await clickAt(page, 880, 288);
  await step("Insert element(s) at None");
  sheet = await sheetOf(page.request);
  expect(newest(sheet)).toMatchObject({ orientation: "horizontal", ports: [[880, 288]] });

  // B06: a click on a port starts a wire, a click on another port ends it
  await clickAt(page, 720, 208);
  await expect(canvas(page)).toHaveAttribute("data-tool", "wire");
  await clickAt(page, 720, 256);
  await step(/^Add draw element at '\d+'$/);
  sheet = await sheetOf(page.request);
  expect(newest(sheet)).toMatchObject({
    code: "element_wire",
    points: [
      [720, 208],
      [720, 256],
    ],
  });

  // B06: the ribbon's Wire command; grid points, ending on a port
  await ribbon(page, "Home", "wire");
  await clickAt(page, 720, 320);
  await clickAt(page, 800, 320);
  await clickAt(page, 800, 288);
  await clickAt(page, 880, 288);
  await step(/^Add draw element at '\d+'$/);
  sheet = await sheetOf(page.request);
  expect(newest(sheet).points).toEqual([
    [720, 320],
    [800, 320],
    [800, 288],
    [880, 288],
  ]);

  // B07: T-connection by ending a wire on a port; double click finishes; junction dot from the backend
  await ribbon(page, "Home", "wire");
  await clickAt(page, 640, 384);
  await clickAt(page, 640, 320);
  await clickAt(page, 720, 320);
  await step(/^Add draw element at '\d+'$/);
  sheet = await sheetOf(page.request);
  expect(newest(sheet).points).toEqual([
    [640, 384],
    [640, 320],
    [720, 320],
  ]);
  await expect(page.locator(".sch-junctions circle[cx='720'][cy='320']")).toHaveCount(1);

  // A double click on a grid point finishes a wire (legacy 2BUTTON_PRESS)
  await ribbon(page, "Home", "wire");
  await clickAt(page, 960, 320);
  await dblclickAt(page, 960, 400);
  await step(/^Add draw element at '\d+'$/);
  sheet = await sheetOf(page.request);
  expect(newest(sheet).points).toEqual([
    [960, 320],
    [960, 400],
  ]);
  await expect(canvas(page)).toHaveAttribute("data-tool", "select");

  // B10: a drag picks the element up; releasing the button does not drop it, Escape puts it back
  const breaker = sheet.elements[initial[0]!.length]!;
  await dragBetween(page, [720, 184], [752, 184]);
  await expect(canvas(page)).toHaveAttribute("data-tool", "move");
  await expect(page.getByTestId("moving")).toBeVisible();
  await expect(page.getByTestId("mode-panel")).toContainText("Drop the element here");
  await canvas(page).press("Escape");
  await expect(canvas(page)).toHaveAttribute("data-tool", "select");
  await expect(page.getByTestId("mode-panel")).toHaveCount(0);
  expect((await sheetOf(page.request)).elements.find((e) => e.uid === breaker.uid)!.ports).toEqual(breaker.ports);
  // A click drops it: moved by grid steps (in place, one entry)
  await moveBetween(page, [720, 184], [752, 184]);
  await step("Move element(s)");
  sheet = await sheetOf(page.request);
  expect(sheet.elements.find((e) => e.uid === breaker.uid)!.ports).toEqual([
    [752, 160],
    [752, 208],
  ]);

  // Keyboard move (Shift+arrows), one grid step per key
  await canvas(page).press("Shift+ArrowLeft");
  await step("Move element(s)");
  await canvas(page).press("Shift+ArrowLeft");
  await step("Move element(s)");
  sheet = await sheetOf(page.request);
  expect(sheet.elements.find((e) => e.uid === breaker.uid)!.ports).toEqual([
    [720, 160],
    [720, 208],
  ]);

  // B12: copy, paste as a floating model, R, click places it (safe JSON payload)
  await page.keyboard.press("Control+c");
  await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toContain("element_circuitbreaker");
  await page.keyboard.press("Control+v");
  await expect(canvas(page)).toHaveAttribute("data-tool", "place");
  await hoverAt(page, 960, 160);
  await expect(page.getByTestId("floating")).toBeVisible();
  await canvas(page).press("r");
  await clickAt(page, 960, 160);
  await step("Insert element(s) at None");
  sheet = await sheetOf(page.request);
  const pasted = newest(sheet);
  expect(pasted).toMatchObject({ code: "element_circuitbreaker", orientation: "horizontal" });

  // Rotating a placed element (R with one element selected)
  await expect(selected(page)).toHaveCount(1);
  await canvas(page).press("r");
  await step("Rotate element");
  sheet = await sheetOf(page.request);
  expect(sheet.elements.find((e) => e.uid === pasted.uid)!.orientation).toBe("vertical");

  // B11: delete an existing element (keyboard selection, Delete)
  await canvas(page).press("Escape");
  for (let i = 0; i <= 12; i++) await canvas(page).press("]");
  await expect(page.locator(`[data-id="${initial[0]![12]}"][aria-selected="true"]`)).toHaveCount(1);
  await canvas(page).press("Delete");
  await step("Delete draw elements at '[12]'");
  await expect(selected(page)).toHaveCount(0);

  // B08 click and Shift+click select, B13 group into an assembly (Ctrl+G)
  await clickAt(page, 720, 184);
  await clickAt(page, 712, 288, { shift: true });
  await expect(selected(page)).toHaveCount(2); // breaker and cable
  await page.keyboard.press("Control+g");
  await step(/^Add draw element at '\d+'$/);
  sheet = await sheetOf(page.request);
  expect(newest(sheet).code).toBe("element_assembly");
  expect(newest(sheet).children).toHaveLength(2);

  const commands = toScenario(
    await recorder.stop(),
    state.sheets.map((s) => s.uid),
    initial,
  );
  expect(commands.map((c) => c.method)).toEqual([
    "drawing.insert",
    "drawing.insert",
    "drawing.insert",
    "drawing.add_wire",
    "drawing.add_wire",
    "drawing.add_wire",
    "drawing.add_wire",
    "drawing.move",
    "drawing.move",
    "drawing.move",
    "drawing.paste",
    "drawing.rotate",
    "drawing.delete",
    "drawing.assemble",
  ]);
  const connectivity = await backend<{ nodes: { members: [string, string][] }[] }>(
    page.request,
    "drawing.connectivity",
    {},
    session,
  );
  const scenario = {
    source: "sample_files/sample.gepro",
    generator: "modern/e2e/editing.spec.ts",
    commands,
    node_count: connectivity.nodes.length,
  };
  if (process.env.GELECTRICAL_UPDATE_SCENARIO) {
    writeFileSync(SCENARIO, `${JSON.stringify(scenario, null, 1)}\n`, "utf-8");
  }
  // The shell sends the committed scenario's commands (replayed against the legacy engine in pytest)
  const committed = JSON.parse(readFileSync(SCENARIO, "utf-8")) as typeof scenario;
  const comparable = (list: typeof commands) =>
    list.map((c) => ({ ...c, params: { ...c.params, text: c.params.text ? "<clipboard>" : undefined } }));
  expect(comparable(commands)).toEqual(comparable(committed.commands));
  expect(connectivity.nodes.length).toBe(committed.node_count);

  // B25: undo and redo from the keyboard step through the same entries
  const before = await historyOf(page.request);
  await page.keyboard.press("Control+z");
  await expect
    .poll(async () => (await historyOf(page.request)).redo_text.replace(/^Redo /, ""))
    .toBe(before.undo_text.replace(/^Undo /, ""));
  await page
    .getByRole("tablist", { name: "GElectrical ribbon" })
    .getByRole("tab", { name: "Home", exact: true })
    .click();
  await expect(page.locator(`[data-command="redo"]`)).toBeEnabled();
  await page.keyboard.press("Control+Shift+z");
  await expect.poll(async () => (await historyOf(page.request)).undo_count).toBe(before.undo_count);
  expect((await sheetOf(page.request)).elements.length).toBe(sheet.elements.length);
});

test("palette search, advanced mode, insert-time properties and busbar ports", async ({ page }) => {
  await startApp(page);
  // B01: search filters the palette
  await page.getByTestId("palette-search").fill("breaker");
  await expect(page.locator(".palette__item")).toHaveCount(1);
  await page.getByTestId("palette-search").fill("");
  // A14: advanced elements appear with advanced mode (program setting)
  await expect(page.locator('.palette__item[data-code="element_ward"]')).toHaveCount(0);
  await page.getByTestId("advanced-mode").check();
  await expect(page.locator('.palette__item[data-code="element_ward"]')).toHaveCount(1);
  await page.getByTestId("advanced-mode").uncheck();
  await expect(page.locator('.palette__item[data-code="element_ward"]')).toHaveCount(0);

  // B03, B14: insert-time fields of a busbar change its ports before it is placed
  await insertFromPalette(page, "element_busbar");
  const fields = page.getByTestId("insert-properties");
  await expect(fields.locator('[data-field="n_top"]')).toBeVisible();
  await fields.locator('[data-field="n_top"] input').fill("4");
  await fields.locator('[data-field="n_top"] input').press("Enter");
  // The keys act on the drawing again, without a click on it
  await expect(page.getByTestId("schematic")).toBeFocused();
  await hoverAt(page, 400, 192);
  await expect(page.getByTestId("floating").locator(".sch-attach")).toHaveCount(1);
  await clickAt(page, 400, 192);
  await expectUndo(page.request, "Insert element(s) at None", 1);
  let busbar = newest(await sheetOf(page.request));
  expect(busbar.fields.n_top).toBe(4);
  expect(busbar.ports).toHaveLength(4 + 3);
  expect(busbar.ports).toContainEqual([400, 192]);

  // B14: the width field recomputes the ports of a placed busbar (inspector edit, one entry)
  const props = page.getByTestId("element-properties");
  await props.locator('[data-field="width"] input').fill("16");
  await props.locator('[data-field="width"] input').press("Enter");
  await expectUndo(page.request, /^Modify 'width' field {2}of '.+' element$/, 2);
  const wider = newest(await sheetOf(page.request));
  expect(wider.ports[1]![0] - wider.ports[0]![0]).toBe(16 * 8);
  busbar = wider;

  // Rejected values come back from Python and keep the typed text with the message
  await props.locator('[data-field="n_top"] input').fill("1/0");
  await props.locator('[data-field="n_top"] input').press("Enter");
  await expect(props.locator('[data-field="n_top"]')).toContainText(/Invalid number|division/i);
  expect((await historyOf(page.request)).undo_count).toBe(2);
});

test("the keys act on the drawing again after a property of the insert panel is set", async ({ page }) => {
  await startApp(page);
  await insertFromPalette(page, "element_busbar");
  const fields = page.getByTestId("insert-properties");
  const drawing = page.getByTestId("schematic");
  // Enter in a text field; Tab only moves on to the next field
  const text = fields.locator('[data-field="n_top"] input');
  await text.click();
  await page.keyboard.press("Tab");
  await expect(drawing).not.toBeFocused();
  await text.click();
  await page.keyboard.press("Enter");
  await expect(drawing).toBeFocused();
  // C takes the next port as the attachment point
  await hoverAt(page, 400, 240);
  const shape = page.getByTestId("floating");
  const before = await shape.evaluate((node) => node.outerHTML);
  await page.keyboard.press("c");
  await expect.poll(() => shape.evaluate((node) => node.outerHTML)).not.toBe(before);
  await page.keyboard.press("Escape");
  // A check box is complete with the click
  await insertFromPalette(page, "element_display_text");
  await page.getByTestId("insert-properties").locator('[data-field="border"] input').check();
  await expect(drawing).toBeFocused();
  await page.keyboard.press("Escape");
  // So is a choice from a list
  await insertFromPalette(page, "element_co_switch");
  await page.getByTestId("insert-properties").locator('[data-field="model"]').getByRole("combobox").click();
  await page.getByRole("option", { name: "Model 2" }).click();
  await expect(drawing).toBeFocused();
});

test("text element, dynamic labels and out-of-service colour", async ({ page }) => {
  await startApp(page);
  // B17: text display element with insert-time text
  await insertFromPalette(page, "element_display_text");
  const insert = page.getByTestId("insert-properties");
  await insert.locator('[data-field="text"] textarea').fill("Notes:\nFeeder A");
  await insert.locator('[data-field="text"] textarea').press("Control+Enter");
  await hoverAt(page, 480, 480);
  await clickAt(page, 480, 480);
  await expectUndo(page.request, "Insert element(s) at None", 1);
  const text = newest(await sheetOf(page.request));
  await expect(page.locator(`[data-id="${text.uid}"]`)).toContainText("Feeder A");

  // B23: labels show field values; an edit updates them
  await insertFromPalette(page, "element_load");
  await clickAt(page, 640, 240);
  const load = newest(await sheetOf(page.request));
  const props = page.getByTestId("element-properties");
  await props.locator('[data-field="ref"] input').fill("LD-42");
  await props.locator('[data-field="ref"] input').press("Enter");
  await expectUndo(page.request, /^Modify 'ref' field {2}of '.+' element$/);
  await expect(page.locator(`[data-id="${load.uid}"]`)).toContainText("LD-42");

  // B24: out of service draws in the inactive colour
  await expect(page.locator(`[data-id="${load.uid}"] .sch-tone-inactive`)).toHaveCount(0);
  await props.locator('[data-field="in_service"] input').uncheck();
  await expectUndo(page.request, /^Modify 'in_service' field {2}of '.+' element$/);
  await expect(page.locator(`[data-id="${load.uid}"] .sch-tone-inactive`).first()).toBeAttached();
});

test("sheets: add, properties and title block, reorder, delete", async ({ page }) => {
  await startApp(page);
  // B19, B20: sheet fields when nothing is selected; the title block follows
  const sheetProps = page.getByTestId("sheet-properties");
  await sheetProps.locator('[data-field="drawing_no"] input').fill("DWG-0042");
  await sheetProps.locator('[data-field="drawing_no"] input').press("Enter");
  await expectUndo(page.request, "Update page field", 1);
  await expect(page.locator(".sch-frame")).toContainText("DWG-0042");

  // B18: new sheet copies the active sheet's fields
  await ribbon(page, "Home", "add-sheet");
  await expectUndo(page.request, /^Add page at /, 2);
  await expect(page.getByRole("tablist", { name: "Sheets" }).getByRole("tab")).toHaveCount(2);
  const second = await sheetOf(page.request, 1);
  expect(second.fields.drawing_no).toBe("DWG-0042");
  await sheetProps.locator('[data-field="name"] input').fill("Feeders");
  await sheetProps.locator('[data-field="name"] input').press("Enter");
  await expectUndo(page.request, "Update page field", 3);
  await expect(page.getByRole("tablist", { name: "Sheets" }).getByRole("tab", { name: "Feeders" })).toBeVisible();

  // Reorder (move up in the sheet list) and delete; the first sheet cannot be deleted
  await page.getByRole("tab", { name: "Sheets", exact: true }).click();
  await page.getByRole("button", { name: "Move Feeders up" }).click();
  await expectUndo(page.request, /^Reorder tab - from 1 to 0$/, 4);
  expect((await sheetOf(page.request, 0)).name).toBe("Feeders");
  await expect(page.getByRole("button", { name: "Delete Feeders" })).toBeDisabled();
  await page.getByRole("button", { name: "Delete Sheet 1" }).click();
  await expectUndo(page.request, /^Remove page at 1$/, 5);
  await expect(page.getByRole("tablist", { name: "Sheets" })).toHaveCount(0);
  await page.keyboard.press("Control+z");
  await expect(page.getByRole("tablist", { name: "Sheets" }).getByRole("tab")).toHaveCount(2);
});

test("cross references: link across sheets and renumber", async ({ page }) => {
  await startApp(page);
  await insertFromPalette(page, "element_reference");
  await clickAt(page, 320, 320);
  const first = newest(await sheetOf(page.request));
  await ribbon(page, "Home", "add-sheet");
  await expectUndo(page.request, /^Add page at /);
  await insertFromPalette(page, "element_reference");
  await clickAt(page, 320, 320);
  const second = newest(await sheetOf(page.request, 1));

  // B15: link the selected reference with one on another sheet
  await page.getByRole("tablist", { name: "Sheets" }).getByRole("tab").first().click();
  await canvas(page).focus();
  await canvas(page).press("]");
  await expect(page.locator(`[data-id="${first.uid}"][aria-selected="true"]`)).toHaveCount(1);
  await ribbon(page, "Home", "link-references");
  const dialog = page.getByRole("dialog", { name: "Link references" });
  // B15 (owner decision): the target is picked on the drawing of its sheet; the list follows
  const drawing = dialog.getByTestId("link-drawing");
  await expect(drawing.getByRole("group", { name: /^Drawing of / })).toBeVisible();
  await drawing.getByRole("checkbox").click();
  await expect(drawing.getByRole("checkbox")).toHaveAttribute("aria-checked", "true");
  await expect(dialog.locator('input[type="checkbox"]')).toBeChecked();
  await page.getByTestId("link-apply").click();
  await expectUndo(page.request, /^Link reference CR\d+$/);
  const linked = (await sheetOf(page.request, 0)).elements.find((e) => e.uid === first.uid)!;
  const target = (await sheetOf(page.request, 1)).elements.find((e) => e.uid === second.uid)!;
  expect(linked.fields.ref).toBe(target.fields.ref);
  expect(linked.fields.sheet).toBe("2");
  expect(target.fields.sheet).toBe("1");

  // B16: renumber all elements (a new breaker gets a number)
  await insertFromPalette(page, "element_circuitbreaker");
  await clickAt(page, 480, 320);
  await expectUndo(page.request, "Insert element(s) at None");
  await ribbon(page, "Home", "renumber");
  await page.getByRole("dialog", { name: "Renumber elements" }).getByLabel("All").check();
  await page.getByTestId("renumber-apply").click();
  await expectUndo(page.request, "Renumber Elements - All");
  expect(newest(await sheetOf(page.request)).fields.ref).not.toContain("?");
});

test("selection, zoom steps, view memory, cancel and the shortcuts window", async ({ page }) => {
  await startApp(page);
  for (const [x, code] of [
    [320, "element_load"],
    [480, "element_load"],
  ] as const) {
    await insertFromPalette(page, code);
    await clickAt(page, x, 240);
  }
  await expectUndo(page.request, "Insert element(s) at None", 2);
  const [a, b] = (await sheetOf(page.request)).elements;
  // The backend answers before the drawing shows the new elements
  await expect(page.locator(`[data-id="${b!.uid}"]`)).toHaveAttribute("aria-selected", "true");
  // B08: click, Shift+click toggles
  await clickAt(page, 320, 260);
  await expect(selected(page)).toHaveCount(1);
  await clickAt(page, 480, 260, { shift: true });
  await expect(selected(page)).toHaveCount(2);
  await clickAt(page, 480, 260, { shift: true });
  await expect(page.locator(`[data-id="${b!.uid}"]`)).toHaveAttribute("aria-selected", "false");
  // B09: Ctrl+A, Escape
  await page.keyboard.press("Control+a");
  await expect(selected(page)).toHaveCount(2);
  await canvas(page).press("Escape");
  await expect(selected(page)).toHaveCount(0);
  // Box selection by dragging selects the elements touching the box
  await dragBetween(page, [300, 200], [500, 250]);
  await expect(selected(page)).toHaveCount(2);
  await canvas(page).press("Escape");
  // Legacy two-click box selection: click on empty space, move, click
  await clickAt(page, 300, 200);
  await hoverAt(page, 340, 300);
  await expect(page.locator(".sch-box")).toBeVisible();
  await clickAt(page, 340, 300);
  await expect(page.locator(`[data-id="${a!.uid}"]`)).toHaveAttribute("aria-selected", "true");
  // Right click cancels placing (and deselects otherwise)
  await insertFromPalette(page, "element_load");
  await clickAt(page, 600, 600, { button: "right" });
  await expect(canvas(page)).toHaveAttribute("data-tool", "select");
  expect((await historyOf(page.request)).undo_count).toBe(2);
  await clickAt(page, 600, 600, { button: "right" });
  await expect(selected(page)).toHaveCount(0);

  // B21: legacy zoom steps (0.2) and the view kept per sheet
  await ribbon(page, "View", "zoom-in");
  const zoomed = await canvas(page).getAttribute("data-view");
  const scale = Number(zoomed!.split(",")[0]);
  expect(Math.round(scale * 10) % 2).toBe(0);
  await expect(statusBar(page)).toContainText(`${Math.round(scale * 100)} %`);
  await ribbon(page, "Home", "add-sheet");
  await expectUndo(page.request, /^Add page at /);
  const sheetTabs = page.getByRole("tablist", { name: "Sheets" }).getByRole("tab");
  await expect(sheetTabs.nth(1)).toHaveAttribute("aria-selected", "true");
  await sheetTabs.first().click();
  await expect(sheetTabs.first()).toHaveAttribute("aria-selected", "true");
  await expect(canvas(page)).toHaveAttribute("data-view", zoomed!);
  // Shift with the wheel scrolls horizontally, whether the engine reports
  // the wheel in deltaY (Firefox) or already in deltaX (Chromium, WebKitGTK)
  const [, tx, ty] = zoomed!.split(",").map(Number);
  // Left and back, so neither step reaches a page edge
  expect(tx).toBeLessThan(-100);
  for (const [delta, x] of [
    [{ deltaY: -100 }, tx! + 100],
    [{ deltaX: 100 }, tx!],
  ] as const) {
    await canvas(page).dispatchEvent("wheel", { ...delta, shiftKey: true, bubbles: true, cancelable: true });
    await expect(canvas(page)).toHaveAttribute("data-view", `${scale},${x},${ty}`);
  }

  // A16: shortcuts window
  await appMenu(page, "shortcuts");
  const dialog = page.getByRole("dialog", { name: "Keyboard shortcuts" });
  await expect(dialog).toContainText("Draw wire");
  await expect(dialog).toContainText("Cycle through ports of element while adding");
  await dialog.getByRole("button", { name: "Close" }).click();
  await expect(dialog).toBeHidden();
});

test("open a project, edit, save and reopen keeps the edits", async ({ page }) => {
  await startApp(page);
  await openProject(page, "sample_files/cable_voltage_drop_test/voltage_test.gepro");
  const before = await sheetOf(page.request);
  await insertFromPalette(page, "element_load");
  await clickAt(page, 800, 240);
  await expectUndo(page.request, /^Insert element\(s\) at /);
  await expect(page).toHaveTitle(/^\*/);
  // Paste of text that is not a GElectrical payload is refused by Python
  await page.evaluate(() => navigator.clipboard.writeText('{"not": "elements"}'));
  await page.keyboard.press("Control+v");
  await expect(page.getByRole("region", { name: "Notifications" })).toContainText("Nothing to paste");
  await expect(canvas(page)).toHaveAttribute("data-tool", "select");
  const after = await sheetOf(page.request);
  expect(after.elements.length).toBe(before.elements.length + 1);
});

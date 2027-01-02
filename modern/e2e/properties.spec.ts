// SPDX-License-Identifier: GPL-3.0-or-later
// M11 acceptance workflows: properties, settings, databases, load profiles
// and protection through the shell and the real backend (feature rows
// A10-A13, C01-C10, D01-D07). Each change is checked against the committed
// document and its undo entry (legacy labels, tests/services/test_undo_labels.py).
import { existsSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import {
  activeSession,
  answerPath,
  backend,
  openProject,
  ribbon,
  runAnalysis,
  startApp,
  statusBar,
  waitForNotice,
} from "./harness";
import { canvas, clickAt, expectUndo, historyOf, sheetOf, type SheetDto } from "./editing";

type Element = SheetDto["elements"][number] & { bounds?: number[] };

function center(element: Element): [number, number] {
  const [x, y, w, h] = element.bounds ?? [0, 0, 0, 0];
  return [x! + w! / 2, y! + h! / 2];
}

async function elementsOf(page: Page, code: string): Promise<Element[]> {
  return ((await sheetOf(page.request)).elements as Element[]).filter((e) => e.code === code);
}

async function select(page: Page, element: Element, shift = false) {
  await clickAt(page, ...center(element), { shift });
}

async function fieldsOf(page: Page, uid: string): Promise<Record<string, unknown>> {
  const session = await activeSession(page.request);
  return (await backend<{ fields: Record<string, unknown> }>(page.request, "drawing.element", { uid }, session)).fields;
}

async function chooseOption(page: Page, field: ReturnType<Page["locator"]>, option: string) {
  await field.locator(".q-field").click();
  await page.getByRole("option", { name: option, exact: true }).click();
}

test("project settings (A10) and program settings with theme (A11, A13)", async ({ page }) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");
  const count = (await historyOf(page.request)).undo_count;

  await ribbon(page, "Settings", "project-settings");
  const dialog = page.getByRole("dialog", { name: "Project settings" });
  await expect(dialog).toBeVisible();
  const name = dialog.locator('[data-field="project_name"] input');
  await name.fill("SAMPLE PLANT");
  await name.press("Enter");
  await dialog.locator('[data-page="Rules Check"]').click();
  const discTime = dialog.locator('[data-field="max_disc_time"] input');
  await discTime.fill("abc");
  await discTime.press("Enter");
  await dialog.getByTestId("pages-apply").click();
  // Rejected by Python: the dialog stays with the message, nothing is recorded
  await expect(dialog.locator('[data-field="max_disc_time"]')).toContainText("Invalid number");
  expect((await historyOf(page.request)).undo_count).toBe(count);
  await discTime.fill("0.4*10");
  await discTime.press("Enter");
  // The voltage limits at loads, which the sample does not have yet (ADR 0096)
  await expect(dialog.locator('[data-field="max_load_voltage"] input')).toHaveValue("110");
  const minVoltage = dialog.locator('[data-field="min_load_voltage"] input');
  await expect(minVoltage).toHaveValue("90");
  await minVoltage.fill("94");
  await minVoltage.press("Enter");
  await dialog.getByTestId("pages-apply").click();
  await expect(dialog).toBeHidden();
  await expectUndo(page.request, "Update project settings", count + 1);
  const session = await activeSession(page.request);
  const settings = await backend<{ pages: Record<string, { values: Record<string, unknown> }> }>(
    page.request,
    "project.settings",
    {},
    session,
  );
  expect(settings.pages.Information!.values.project_name).toBe("SAMPLE PLANT");
  expect(settings.pages["Rules Check"]!.values.max_disc_time).toBe(4);
  expect(settings.pages["Rules Check"]!.values.min_load_voltage).toBe(94);

  // The Reports page edits the report definition (ADR 0031) in the same command
  await ribbon(page, "Settings", "project-settings");
  await dialog.locator('[data-page="Reports"]').click();
  const reportPage = dialog.getByTestId("project-report");
  await expect(reportPage).toBeVisible();
  await reportPage.getByTestId("report-title").fill("Design report");
  await reportPage.locator('[data-section="boq"] input[type="checkbox"]').uncheck();
  await dialog.getByTestId("pages-apply").click();
  await expect(dialog).toBeHidden();
  await expectUndo(page.request, "Update project settings", count + 2);
  const report = await backend<{ definition: { title: string; sections: { kind: string; enabled: boolean }[] } }>(
    page.request,
    "report.definition",
    {},
    session,
  );
  expect(report.definition.title).toBe("Design report");
  expect(report.definition.sections.find((s) => s.kind === "boq")?.enabled).toBe(false);

  // Search across pages, changed markers and reset to default
  await ribbon(page, "Settings", "project-settings");
  await expect(dialog).toBeVisible();
  await dialog.getByTestId("settings-search").fill("disconnection");
  await expect(dialog.getByTestId("page-group-Rules Check")).toBeVisible();
  await expect(dialog.locator('[data-field="project_name"]')).toHaveCount(0);
  await dialog.getByTestId("settings-search").fill("");
  await dialog.getByTestId("settings-changed").click();
  await expect(dialog.locator('[data-field="max_disc_time"]')).toBeVisible();
  await dialog.getByRole("button", { name: /Reset to default – Maximum disconnection time/ }).click();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  expect((await historyOf(page.request)).undo_count).toBe(count + 2);

  await ribbon(page, "Settings", "settings");
  const program = page.getByRole("dialog", { name: "Settings" });
  await expect(program).toBeVisible();
  const dept = program.locator('[data-field="drawing_field_dept"] input');
  await dept.fill("Electrical");
  await dept.press("Enter");
  await program.locator('[data-page="Interface"]').click();
  await program.getByRole("radio", { name: "Dark", exact: true }).click();
  await expect(program.getByRole("radio", { name: "Dark", exact: true })).toHaveAttribute("aria-checked", "true");
  await program.locator('[data-page="Paths"]').click();
  await expect(program.locator('[data-field="library_path"]')).toContainText("database");
  await program.getByTestId("pages-apply").click();
  await expect(program).toBeHidden();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  const stored = await backend<{ pages: Record<string, { values: Record<string, unknown> }> }>(
    page.request,
    "settings.get",
  );
  expect(stored.pages.Defaults!.values.drawing_field_dept).toBe("Electrical");
  expect(stored.pages.Interface!.values.dark_mode).toBe(true);
  // Program settings are not part of the project history
  expect((await historyOf(page.request)).undo_count).toBe(count + 2);
});

test("multiple selection editing (C02) and load from database (C07)", async ({ page }) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");
  const cables = (await elementsOf(page, "element_line_cable")).slice(0, 2);
  await select(page, cables[0]!);
  await select(page, cables[1]!, true);
  await expect(statusBar(page)).toContainText("2 selected");
  const inspector = page.getByTestId("multiple-properties");
  await expect(inspector).toBeVisible();
  await expect(inspector.locator('[data-field="ref"] input')).toHaveAttribute("placeholder", "Multiple values");
  const length = inspector.locator('[data-field="length_km"] input');
  await length.fill("0.25*2");
  await length.press("Enter");
  await expectUndo(page.request, "Modify 'length_km' field  of 'LV Cable (IEC)' (multiple) elements");
  for (const cable of cables) expect((await fieldsOf(page, cable.uid)).length_km).toBe(0.5);

  // Load from database for one cable
  await select(page, cables[0]!);
  await page.getByTestId("load-database").click();
  const dialog = page.getByRole("dialog", { name: /Load from database/ });
  await expect(dialog).toContainText("cable_iec.csv");
  await dialog.getByTestId("database-search").fill("240");
  // A search opens every category of the tree
  const items = dialog.getByTestId("database-items");
  await items.locator("[data-item]").first().click();
  await expect(dialog.getByTestId("database-values")).toBeVisible();
  // A long source text leaves room for the captions, which wrap between words
  const share = await dialog
    .getByTestId("database-values")
    .evaluate((table) => table.querySelector("th")!.offsetWidth / (table as HTMLElement).offsetWidth);
  expect(share).toBeGreaterThan(0.35);
  await dialog.getByRole("button", { name: "Apply" }).click();
  await expect(dialog).toBeHidden();
  await expectUndo(page.request, "Update data from database");
  const designation = String((await fieldsOf(page, cables[0]!.uid)).designation ?? "");
  expect(designation).toContain("240");
});

test("load profile editor (D01), profile choice and inline graph (D02, C09)", async ({ page }) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");
  const count = (await historyOf(page.request)).undo_count;
  await ribbon(page, "Settings", "load-profiles");
  const dialog = page.getByRole("dialog", { name: "Load profiles" });
  await expect(dialog.getByTestId("profile-list")).toBeVisible();
  const rows = dialog.getByTestId("profile-list").getByRole("option");
  const before = await rows.count();
  // Library: search, the category tree and a preview; Add copies the profile
  await dialog.getByTestId("profile-from-library").click();
  const library = page.getByRole("dialog", { name: "Add load profile from library" });
  await library.getByTestId("profile-library-search").fill("Hospital");
  await library.getByTestId("profile-library").locator("[data-item]").first().click();
  await expect(library.getByTestId("profile-about")).toContainText("Basis:");
  await expect(library.getByTestId("profile-about")).toContainText("Source");
  await library.getByRole("button", { name: "Add" }).click();
  await expect(library).toBeHidden();
  await expect(rows).toHaveCount(before + 1);
  await expect(rows.filter({ hasText: "Hospital" }).first()).toHaveAttribute("aria-selected", "true");
  await dialog.getByTestId("profile-title").fill("Imported profile");
  await dialog.getByTestId("profile-title").press("Tab");
  await dialog.getByTestId("profile-add").click();
  await dialog.getByTestId("profile-title").fill("Copied profile");
  await dialog.getByTestId("profile-title").press("Tab");
  await dialog.getByTestId("profiles-apply").click();
  await expect(dialog).toBeHidden();
  // All editor changes are one entry, as the legacy editor
  await expectUndo(page.request, "Update load profiles", count + 1);
  const session = await activeSession(page.request);
  const profiles = await backend<Record<string, [string, unknown[]]>>(page.request, "loadprofiles.get", {}, session);
  const titles = Object.values(profiles).map((p) => p[0]);
  expect(titles).toContain("Imported profile");
  expect(titles).toContain("Copied profile");

  const load = (await elementsOf(page, "element_load"))[0]!;
  await select(page, load);
  const field = page.getByTestId("element-properties").locator('[data-field="load_profile"]');
  await chooseOption(page, field, "Imported profile");
  await expectUndo(page.request, "Modify 'load_profile' field  of 'Load 3ph' element", count + 2);
  const key = Object.entries(profiles).find(([, p]) => p[0] === "Imported profile")![0];
  expect((await fieldsOf(page, load.uid)).load_profile).toBe(key);
  await expect(
    page.locator('[data-preview="load_profile"] canvas, [data-preview="load_profile"] svg').first(),
  ).toBeVisible();
});

test("coordination view: plot, field and parameter changes, ground mode, settings export (D03-D06)", async ({
  page,
}) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");
  await canvas(page).click({ position: { x: 5, y: 5 } });
  await page.keyboard.press("Control+a");
  await ribbon(page, "Analysis", "coordination");
  const dialog = page.getByRole("dialog", { name: "Coordination view" });
  await expect(dialog.getByTestId("coordination-plot").locator(".eui-chart svg").first()).toBeVisible();
  const tabs = dialog.getByTestId("coordination-tab");
  await tabs.click();
  const menu = page.getByRole("listbox");
  const titles = await menu.getByRole("option").allTextContents();
  const session = await activeSession(page.request);
  const uids = (await sheetOf(page.request)).elements.map((e) => e.uid);
  const data = await backend<{ tabs: { title: string; uid: string }[] }>(
    page.request,
    "protection.coordination",
    { uids },
    session,
  );
  expect(titles.map((t) => t.trim())).toEqual(data.tabs.map((t) => t.title));

  await menu.getByRole("option", { name: "A1-Q1 - L", exact: true }).click();
  await expect(tabs).toHaveValue("A1-Q1 - L");
  const parameter = dialog.getByTestId("coordination-parameters").locator('[data-field="i_r"] input');
  await parameter.fill("0.8");
  await parameter.press("Enter");
  await expectUndo(page.request, "Update protection parameters - Circuit Breaker");
  await expect(parameter).toHaveValue(/^0\.8/);

  const isc = dialog.getByTestId("coordination-fields").locator('[data-field="Isc"] input');
  await isc.fill("36");
  await isc.press("Enter");
  await expectUndo(page.request, "Modify 'Isc' field  of 'Circuit Breaker' element");
  const index = data.tabs.findIndex((t) => t.title === "A1-Q1 - L");
  expect((await fieldsOf(page, data.tabs[index]!.uid)).Isc).toBe(36);

  await dialog.getByLabel("Ground protection").check();
  await expect(dialog.getByTestId("coordination-plot").locator(".eui-chart svg").first()).toBeVisible();

  const folder = mkdtempSync(join(tmpdir(), "gelectrical-m11-"));
  await dialog.getByTestId("coordination-export").click();
  await answerPath(page, join(folder, "settings.xlsx"));
  await waitForNotice(page, "File saved");
  expect(existsSync(join(folder, "settings.xlsx"))).toBe(true);
});

test("combined coordination view of earth faults: ground curves, checks and a cleared selection (ADR 0076)", async ({
  page,
}) => {
  test.setTimeout(60_000);
  await startApp(page);
  await openProject(page, "tests/projects/cov_earthing.gepro");
  await runAnalysis(page);
  await canvas(page).click({ position: { x: 5, y: 5 } });
  await page.keyboard.press("Control+a");
  await ribbon(page, "Analysis", "coordination");
  const dialog = page.getByRole("dialog", { name: "Coordination view" });
  await dialog.getByTestId("coordination-combined").check();
  const checks = dialog.getByTestId("coordination-checks");
  await expect(checks.getByRole("button", { name: /^Selectivity/ })).toBeVisible();
  await expect(checks.getByRole("button", { name: /^Earth fault/ })).toHaveCount(0);
  await dialog.getByTestId("coordination-faults-ground").check();
  const heading = checks.getByRole("button", { name: /^Earth fault selectivity \(2\)/ });
  await expect(heading).toBeVisible();
  await expect(checks.getByRole("button", { name: /^Selectivity/ })).toHaveCount(0);
  await expect(dialog.getByRole("checkbox", { name: "Cut-off peak" })).toHaveCount(0);
  const pair = checks.getByRole("button", { name: /Q1 → Q2.*Partial selectivity/ });
  await pair.click();
  await expect(pair).toHaveAttribute("aria-pressed", "true");
  // Closing the group clears the selection in it, so nothing stays dimmed
  await heading.click();
  await heading.click();
  await expect(pair).toHaveAttribute("aria-pressed", "false");
});

test("combined coordination view: protection path, checks, voltage, edit (ADR 0075)", async ({ page }) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");
  const transformer = (await elementsOf(page, "element_transformer"))[0]!;
  await select(page, transformer);
  // The path from the HV fuse to the main LV breaker, before an analysis
  await ribbon(page, "Analysis", "protection-path");
  const dialog = page.getByRole("dialog", { name: "Coordination view" });
  const checks = dialog.getByTestId("coordination-checks");
  await expect(dialog.getByTestId("coordination-combined")).toBeChecked();
  await expect(dialog.getByTestId("coordination-plot").locator(".eui-chart svg").first()).toBeVisible();
  await expect(checks).toContainText("Run the analysis");
  await dialog.getByRole("button", { name: "Close" }).last().click();
  await expect(statusBar(page)).toContainText("4 selected");

  await runAnalysis(page);
  await ribbon(page, "Analysis", "coordination");
  // Every group is open; the path has a transformer that is not protected
  const protection = checks.getByRole("button", { name: /Q1 → T1.*protected/i });
  await expect(protection).toContainText("Not protected");
  // A cleared selection leaves the curves as they were, each still above its own edge
  const curves = () =>
    dialog
      .getByTestId("coordination-plot")
      .locator(".eui-chart svg path[stroke-linejoin=round]")
      .evaluateAll((all) =>
        all.map((path) =>
          ["stroke", "stroke-opacity", "stroke-width"].map((name) => path.getAttribute(name)).join(" "),
        ),
      );
  const unselected = await curves();
  expect(unselected.length).toBeGreaterThan(4);
  await protection.click();
  await expect.poll(curves).not.toEqual(unselected);
  await protection.click();
  await expect.poll(curves).toEqual(unselected);
  await protection.click();
  await expect(protection).toHaveAttribute("aria-pressed", "true");
  // The rules that do not pass are in the tooltip
  await expect(protection).toHaveAttribute("data-tooltip", /T-02/);
  await expect(dialog.locator(".eui-stacked__status")).toContainText("Q1 → T1");
  await expect(dialog.getByTestId("coordination-plot")).toContainText("Ik max = 20.1 kA");
  await checks.getByRole("button", { name: /Q1 → A1-Q1/ }).click();
  // The chart takes the click at a place, not on the text itself
  const clickText = async (text: string) => {
    const entry = dialog.getByTestId("coordination-plot").locator("svg text").filter({ hasText: text });
    const box = (await entry.boundingBox())!;
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  };
  // A click in the legend switches an element off in the graph and in the list of curves
  await clickText("W5 (Bus Trunking)");
  await expect(dialog.getByTestId("coordination-curves")).toContainText("hidden");
  await clickText("W5 (Bus Trunking)");
  await expect(dialog.getByTestId("coordination-curves")).not.toContainText("hidden");
  await dialog.getByTestId("coordination-help").click();
  await expect(page.getByText("Selectivity limit: up to this current")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeVisible();
  await expect(checks.getByRole("button", { name: /Q1 → A1-Q1/ })).toContainText("Total selectivity");

  // The low voltage is the default, as most of the elements are there
  const voltage = dialog.getByTestId("coordination-voltage");
  await expect(voltage).toHaveValue("0.415");
  await expect(dialog.getByTestId("coordination-plot")).toContainText("Current at 0.415 kV");
  await voltage.selectOption("11");
  await expect(dialog.getByTestId("coordination-plot")).toContainText("Current at 11 kV");

  // The checks follow an edited rating without a new analysis
  await dialog.getByTestId("coordination-tab").click();
  await page.getByRole("option", { name: "A1-Q1 - L", exact: true }).click();
  const isc = dialog.getByTestId("coordination-fields").locator('[data-field="Isc"] input');
  await isc.fill("36");
  await isc.press("Enter");
  await expect(checks).toContainText("The checks follow your changes");
  await expect(protection).toContainText("Not protected");

  // The separate graphs are as before, at the highest voltage unless one is chosen
  await dialog.getByTestId("coordination-separate").check();
  await expect(dialog.getByRole("radio", { name: "Line protection" })).toBeChecked();
  await expect(checks).toBeHidden();
});

test("curve field dialog: plot, parameters and data file (D07, C09)", async ({ page }) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");
  const breakers = await elementsOf(page, "element_circuitbreaker");
  const target = breakers[1]!;
  const source = breakers.find((b) => {
    const curve = b.fields.pcurve_l as { parameters?: Record<string, unknown> } | null;
    return b.uid !== target.uid && curve && Object.keys(curve.parameters ?? {}).length > 3;
  })!;
  const folder = mkdtempSync(join(tmpdir(), "gelectrical-m11-"));
  const file = join(folder, "curve.json");
  writeFileSync(file, JSON.stringify(source.fields.pcurve_l), "utf-8");

  await select(page, target);
  const inspector = page.getByTestId("element-properties");
  await inspector.locator('[data-field="custom"] input[type="checkbox"]').check();
  await expectUndo(page.request, "Modify 'custom' field  of 'Circuit Breaker' element");
  // Legacy field view buttons: load data from file, edit parameters, display graph
  await inspector.getByRole("button", { name: "Load data from file – Line Protection" }).click();
  await answerPath(page, file);
  await expectUndo(page.request, "Modify 'pcurve_l' field  of 'Circuit Breaker' element");
  const loaded = (await fieldsOf(page, target.uid)).pcurve_l as { parameters: Record<string, unknown> };
  expect(loaded.parameters).toEqual((source.fields.pcurve_l as { parameters: unknown }).parameters);

  await inspector.getByRole("button", { name: "Display graph – Line Protection" }).click();
  const graph = page.getByTestId("graph-dialog");
  await expect(graph).toBeVisible();
  await page
    .getByRole("dialog", { name: /Line Protection/ })
    .getByRole("button", { name: "Close" })
    .first()
    .click();
  await expect(graph).toBeHidden();

  await inspector.getByRole("button", { name: "Edit parameters – Line Protection" }).click();
  const dialog = page.getByRole("dialog", { name: /Line Protection/ });
  await expect(dialog).toBeVisible();

  const parameters = dialog.getByTestId("curve-parameters");
  await expect(parameters).toBeVisible();
  const float = parameters.locator("input[inputmode='decimal']:not([readonly])").first();
  const code = await float.locator("xpath=ancestor::*[@data-field][1]").getAttribute("data-field");
  const current = (loaded.parameters[code!] as unknown[])[2] as number;
  const next = Math.round((current * 0.5 + 0.01) * 1000) / 1000;
  await float.fill(String(next));
  await float.press("Enter");
  const count = (await historyOf(page.request)).undo_count;
  await dialog.getByTestId("curve-apply").click();
  await expectUndo(page.request, "Modify 'pcurve_l' field  of 'Circuit Breaker' element", count + 1);
  const edited = (await fieldsOf(page, target.uid)).pcurve_l as { parameters: Record<string, unknown[]> };
  expect(edited.parameters[code!]![2]).not.toEqual(current);
  await dialog.getByRole("button", { name: "Close" }).first().click();
  await expect(dialog).toBeHidden();

  // Damage curves are computed (no data file) but their parameters can be edited (legacy)
  const transformer = (await elementsOf(page, "element_transformer"))[0]!;
  await select(page, transformer);
  await expect(inspector.getByRole("button", { name: "Edit parameters – Damage curve" })).toBeEnabled();
  await expect(inspector.getByRole("button", { name: "Load data from file – Damage curve" })).toBeDisabled();
  await inspector.getByRole("button", { name: "Edit parameters – Damage curve" }).click();
  await expect(page.getByTestId("curve-parameters")).toBeVisible();
});

test("curve dialog: a parameter that the chosen trip curve hides is not applied", async ({ page }) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");
  const breaker = (await elementsOf(page, "element_circuitbreaker"))[0]!;
  const session = await activeSession(page.request);
  const values = { prot_curve_type: "Microprocessor" };
  await backend(page.request, "drawing.set_fields", { uids: [breaker.uid], values }, session);
  await backend(
    page.request,
    "protection.set_parameters",
    { uid: breaker.uid, curve: "pcurve_l", parameters: { curve_l: "I2T" } },
    session,
  );
  await select(page, breaker);
  await page
    .getByTestId("element-properties")
    .getByRole("button", { name: "Edit parameters – Line Protection" })
    .click();
  const dialog = page.getByRole("dialog", { name: /Line Protection/ });
  const curve = dialog.locator('[data-field="curve_l"]');
  const time = dialog.locator('[data-field="tr_i2t"]');
  const stored = async (code: string) => {
    const field = (await fieldsOf(page, breaker.uid)).pcurve_l as { parameters: Record<string, unknown[]> };
    return field.parameters[code]![2];
  };

  // Another trip curve and back to I2T: the typed time is still there and is applied
  await time.locator("input").fill("10");
  await time.locator("input").press("Enter");
  await chooseOption(page, curve, "IEC_V_INV");
  await expect(time).toBeHidden();
  await chooseOption(page, curve, "I2T");
  await expect(time.locator("input")).toHaveValue("10");
  await dialog.getByTestId("curve-apply").click();
  await expect.poll(() => stored("tr_i2t")).toBe(10);

  // A typed time and then a trip curve without it: only the trip curve is applied
  await time.locator("input").fill("12");
  await time.locator("input").press("Enter");
  await chooseOption(page, curve, "IEC_V_INV");
  await dialog.getByTestId("curve-apply").click();
  await expect.poll(() => stored("curve_l")).toBe("IEC_V_INV");
  await expect(dialog.getByTestId("curve-apply")).toBeDisabled();
  await expect(time).toBeHidden();
  await expect(dialog).not.toContainText("not editable");
});

test("let-through data: curve field dialog and let-through graphs of the coordination view (ADR 0059)", async ({
  page,
}) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");
  const breakers = await elementsOf(page, "element_circuitbreaker");
  const target = breakers[1]!;
  const rating = target.fields.In as number;
  // The breaker's own curve file with a let-through block for its rating. Let-through data holds
  // only for a breaker that clears within half a cycle, so the short-circuit time is set to 0.01 s
  const curve = target.fields.pcurve_l as { parameters: Record<string, unknown[]> };
  const shortTime = curve.parameters.t_m!.map((entry, index) => (index === 2 ? 0.01 : entry));
  const data = {
    ...curve,
    parameters: { ...curve.parameters, t_m: shortTime },
    let_through: {
      version: 1,
      source: "Test catalogue, page 1",
      limiting: true,
      icw: null,
      ii_min: null,
      charts: [
        {
          in_a: [rating],
          un_kv: [0.38, 0.415],
          i2t: [
            [1, 1e4],
            [25, 2.5e5],
          ],
          ipk: [
            [1, 1.2],
            [25, 9],
          ],
        },
      ],
    },
  };
  const folder = mkdtempSync(join(tmpdir(), "gelectrical-lt-"));
  const file = join(folder, "curve.json");
  writeFileSync(file, JSON.stringify(data), "utf-8");

  await select(page, target);
  const inspector = page.getByTestId("element-properties");
  await inspector.locator('[data-field="custom"] input[type="checkbox"]').check();
  await inspector.getByRole("button", { name: "Load data from file – Line Protection" }).click();
  await answerPath(page, file);
  await expectUndo(page.request, "Modify 'pcurve_l' field  of 'Circuit Breaker' element");

  await inspector.getByRole("button", { name: "Edit parameters – Line Protection" }).click();
  const dialog = page.getByRole("dialog", { name: /Line Protection/ });
  const facts = dialog.getByTestId("curve-let-through");
  await expect(facts).toContainText("Test catalogue, page 1");
  await expect(facts).toContainText("Current limiting");
  await dialog.getByLabel("Let-through I²t").check();
  await expect(dialog.locator(".eui-chart svg").first()).toBeVisible();
  await expect(dialog.locator(".eui-chart")).toContainText("Let-through I²t");
  await dialog.getByLabel("Cut-off peak").check();
  await expect(dialog.locator(".eui-chart")).toContainText("Cut-off peak");
  await dialog.getByRole("button", { name: "Close" }).first().click();

  // Coordination view of the whole sheet: the let-through graphs are offered
  await canvas(page).click({ position: { x: 5, y: 5 } });
  await page.keyboard.press("Control+a");
  await ribbon(page, "Analysis", "coordination");
  const view = page.getByRole("dialog", { name: "Coordination view" });
  await view.getByLabel("Let-through I²t").check();
  await expect(view.getByTestId("coordination-plot").locator(".eui-chart svg").first()).toBeVisible();
  await view.getByLabel("Cut-off peak").check();
  await expect(view.getByTestId("coordination-plot").locator(".eui-chart svg").first()).toBeVisible();

  // Combined view: the panels that the checks use open on their own
  await view.getByRole("button", { name: "Close" }).last().click();
  await runAnalysis(page);
  await ribbon(page, "Analysis", "coordination");
  await view.getByTestId("coordination-combined").check();
  await expect(view.getByRole("checkbox", { name: "Let-through I²t" })).toBeChecked();
  await expect(view.getByTestId("coordination-plot")).toContainText("I²t (A²s)");
  await expect(view.getByTestId("coordination-plot")).toContainText("> Ik max");
  await view.getByRole("checkbox", { name: "Let-through I²t" }).uncheck();
  await expect(view.getByTestId("coordination-plot")).not.toContainText("I²t (A²s)");
});

test("font chooser with bundled fonts (A11), interface font and selection list images (C01)", async ({ page }) => {
  await startApp(page);
  await openProject(page, "sample_files/sample.gepro");

  // A11 (owner decision): family from the installed and bundled fonts, size apart
  await ribbon(page, "Settings", "settings");
  const program = page.getByRole("dialog", { name: "Settings" });
  await program.locator(`[data-page="Interface"]`).click();
  const report = program.locator('[data-field="report_font"]');
  await expect(report.getByRole("spinbutton", { name: "Font size (pt)" })).toBeVisible();
  await report.locator(".q-field").click();
  await page.keyboard.type("Iose");
  await page.getByRole("option", { name: "Iosevka", exact: true }).click();
  await report.getByRole("spinbutton", { name: "Font size (pt)" }).fill("11");
  await report.getByRole("spinbutton", { name: "Font size (pt)" }).press("Tab");
  await program.getByTestId("pages-apply").click();
  await expect(program).toBeHidden();
  const stored = await backend<{
    pages: Record<string, { values: Record<string, unknown> }>;
    font_warnings: unknown[];
  }>(page.request, "settings.get");
  expect(stored.pages.Interface!.values.report_font).toBe("Iosevka 11");
  expect(stored.font_warnings).toEqual([]);

  // Interface font (M14): the system font by default, chosen from the same list
  await ribbon(page, "Settings", "settings");
  await program.locator(`[data-page="Interface"]`).click();
  const ui = program.locator('[data-field="interface_font"]');
  await expect(ui.getByRole("combobox")).toHaveValue("System font");
  await ui.locator(".q-field").click();
  await page.keyboard.type("Iose");
  await page.getByRole("option", { name: "Iosevka", exact: true }).click();
  await ui.getByRole("spinbutton", { name: "Font size (pt)" }).fill("12");
  await ui.getByRole("spinbutton", { name: "Font size (pt)" }).press("Tab");
  await program.getByTestId("pages-apply").click();
  await expect(program).toBeHidden();
  const rootStyle = (name: string) =>
    page.evaluate((property) => document.documentElement.style.getPropertyValue(property), name);
  expect(await rootStyle("--eui-font-family")).toContain("iosevka");
  expect(await rootStyle("--eui-font-size")).toBe("16px");
  // Back to the system font
  await ribbon(page, "Settings", "settings");
  await program.locator(`[data-page="Interface"]`).click();
  await ui.locator(".q-field").click();
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type("System");
  await page.getByRole("option", { name: "System font", exact: true }).click();
  await ui.getByRole("spinbutton", { name: "Font size (pt)" }).fill("");
  await ui.getByRole("spinbutton", { name: "Font size (pt)" }).press("Tab");
  await program.getByTestId("pages-apply").click();
  await expect(program).toBeHidden();
  const reset = await backend<{ pages: Record<string, { values: Record<string, unknown> }> }>(
    page.request,
    "settings.get",
  );
  expect(reset.pages.Interface!.values.interface_font).toBe("");
  expect(await rootStyle("--eui-font-family")).toBe("");

  // C01 (owner decision): the laying type list shows its pictures
  const cable = (await elementsOf(page, "element_line_cable"))[0]!;
  await select(page, cable);
  const laying = page.getByTestId("element-properties").locator('[data-field="laying_type"]');
  await expect(laying.locator("img")).toHaveAttribute("src", /^data:image\/svg\+xml,/);
  await laying.locator(".q-field").click();
  await expect(page.getByRole("option").first().locator("img")).toBeVisible();
  await page.keyboard.press("Escape");
});

// Edge, also as the WebView2 of the Windows app, sends pointer events to the charts in place of mouse events
test.describe("in Edge", () => {
  test.use({
    userAgent:
      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36 Edg/140.0.0.0",
  });

  test("box zoom does not pan a zoomed graph", async ({ page }) => {
    await startApp(page);
    await openProject(page, "sample_files/sample.gepro");
    await select(page, (await elementsOf(page, "element_transformer"))[0]!);
    await ribbon(page, "Analysis", "coordination");
    const plot = page.getByRole("dialog", { name: "Coordination view" }).getByTestId("coordination-plot");
    await expect(plot.locator("svg").first()).toBeVisible();
    await plot.getByRole("button", { name: /box/i }).click();
    const area = (await plot.locator(".eui-chart").boundingBox())!;
    const at = (x: number, y: number) => [area.x + area.width * x, area.y + area.height * y] as const;
    // Names and places of the axis ticks; the labels of the crosshair have a unit and follow the pointer
    const ticks = () =>
      plot.locator(".eui-chart svg text").evaluateAll((all) =>
        all
          .filter((text) => /^[\d.]+( [kM])?$/.test(text.textContent ?? ""))
          .map((text) => `${text.textContent} ${Math.round(text.getBoundingClientRect().x)}`)
          .join(", "),
      );
    for (let turn = 0; turn < 2; turn++) {
      const before = await ticks();
      await page.mouse.move(...at(0.3, 0.3));
      await page.mouse.down();
      await page.mouse.move(...at(0.6, 0.6), { steps: 5 });
      expect(await ticks()).toBe(before);
      await page.mouse.up();
      await expect.poll(ticks).not.toBe(before);
    }
  });
});

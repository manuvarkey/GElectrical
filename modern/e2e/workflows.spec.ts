// SPDX-License-Identifier: GPL-3.0-or-later
// M9 acceptance workflows: open → analyse → export on every sample project
// through the shell and the real backend; the results shown equal the
// regression baseline (tests/baseline/<project>/pf_bal). Since M12 the run
// goes through the analysis settings dialog and the rules check is its own
// command, as in the legacy app.
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test } from "@playwright/test";
import {
  activeSession,
  answerPath,
  appMenu,
  backend,
  baseline,
  displayedNumber,
  fileSize,
  header,
  matches,
  openProject,
  PF_BAL_DIALOG,
  ribbon,
  runAnalysis,
  SAMPLES,
  startApp,
  statusBar,
  waitForNotice,
} from "./harness";

interface SheetDto {
  uid: string;
  elements: { uid: string; code: string }[];
}

for (const sample of SAMPLES) {
  test(`open, analyse and export ${sample.name}`, async ({ page }) => {
    const out = mkdtempSync(join(tmpdir(), "gelectrical-e2e-out-"));
    await startApp(page);
    await openProject(page, sample.file);

    // The baseline mode through the analysis settings dialog (E01); Run stores it in the project
    const session = await activeSession(page.request);
    await runAnalysis(page, PF_BAL_DIALOG);
    await expect(statusBar(page)).toContainText("Results current", { timeout: 120_000 });
    await expect(page).toHaveTitle(/^\*/);

    // Results shown for every element with results equal the baseline
    const expected = baseline(sample.name, "results.json");
    const state = await backend<{ sheets: { uid: string }[] }>(page.request, "project.state", {}, session);
    await page.getByRole("tab", { name: /^Results/ }).click();
    let compared = 0;
    for (const [page_index, summary] of state.sheets.entries()) {
      const sheet = await backend<SheetDto>(page.request, "drawing.sheet", { sheet: summary.uid }, session);
      if (state.sheets.length > 1)
        await page.getByRole("tablist", { name: "Sheets" }).getByRole("tab").nth(page_index).click();
      const canvas = page.getByTestId("schematic");
      await expect(canvas).toHaveAttribute("aria-label", new RegExp(`${sheet.elements.length} elements`));
      await canvas.focus();
      for (const [index, element] of sheet.elements.entries()) {
        await canvas.press("]");
        await expect(page.locator(`[data-id="${element.uid}"][aria-selected="true"]`)).toHaveCount(1);
        const fields = expected[`${page_index},${index}`];
        if (!fields) continue;
        const table = page.getByTestId("results");
        for (const [code, field] of Object.entries(fields)) {
          if (code === "code" || typeof field !== "object" || field === null) continue;
          const { value, decimal } = field as { value: unknown; decimal?: number };
          if (typeof value !== "number") continue;
          const cell = table.locator(`[data-result="${code}"] td`);
          await expect(cell).toHaveCount(1);
          const shown = displayedNumber(await cell.innerText());
          expect(
            matches(shown, value, decimal ?? 3),
            `${sample.name} ${page_index},${index} ${code}: ${shown} vs ${value}`,
          ).toBe(true);
          compared++;
        }
      }
    }
    expect(compared).toBeGreaterThan(0);

    // Rules check (E11) and the Messages panel: the rules-check messages of the baseline
    await ribbon(page, "Analysis", "rules-check");
    await waitForNotice(page, "Rules check finished");
    const rules = Object.values(baseline(sample.name, "rules.json")).flat().length;
    if (rules) await expect(page.getByRole("heading", { name: "Rules check" })).toBeVisible();

    // Exports (F01, F03) and the network JSON
    await ribbon(page, "Home", "export-drawing");
    await answerPath(page, join(out, "drawing.pdf"));
    await waitForNotice(page, "Drawing export finished");
    expect(fileSize(join(out, "drawing.pdf"))).toBeGreaterThan(1000);

    for (const format of ["pdf", "html"]) {
      await ribbon(page, "Report", `export-report-${format}`);
      await answerPath(page, join(out, `report.${format}`));
      await waitForNotice(page, `Report ${format.toUpperCase()} export finished`);
    }
    expect(fileSize(join(out, "report.html"))).toBeGreaterThan(1000);
    expect(fileSize(join(out, "report.pdf"))).toBeGreaterThan(1000);

    await ribbon(page, "Report", "export-network");
    await answerPath(page, join(out, "network.json"));
    await waitForNotice(page, "Network export finished");
    expect(fileSize(join(out, "network.json"))).toBeGreaterThan(100);

    // Save as (A06), recent list (A04), unsaved mark cleared (A08)
    await appMenu(page, "save-as");
    await answerPath(page, join(out, "copy"));
    await expect(page).toHaveTitle("copy.gepro – GElectrical");
    expect(fileSize(join(out, "copy.gepro"))).toBeGreaterThan(1000);
    const recent = await backend<{ path: string }[]>(page.request, "recent.list");
    expect(recent[0]?.path).toBe(join(out, "copy.gepro"));

    // Save (A05, Ctrl+S) writes in place and keeps the previous file as .bak
    await backend(page.request, "project.set_settings", { values: { Simulation: { run_sc_gf: false } } }, session);
    await expect(page).toHaveTitle("*copy.gepro – GElectrical");
    await page.keyboard.press("Control+s");
    await expect(page).toHaveTitle("copy.gepro – GElectrical");
    expect(fileSize(join(out, "copy.gepro.bak"))).toBeGreaterThan(1000);
  });
}

test("result nodes show node results and messages select elements", async ({ page }) => {
  await startApp(page);
  await openProject(page, SAMPLES[0]!.file);
  await runAnalysis(page, PF_BAL_DIALOG);
  await expect(statusBar(page)).toContainText("Results current", { timeout: 120_000 });
  const node = page.locator(".sch-overlay [data-id]").first();
  await expect(node).toBeAttached();
  const key = (await node.getAttribute("data-id"))!;
  await node.dispatchEvent("pointerdown", { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
  await node.dispatchEvent("pointerup", { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
  await expect(page.locator(`[data-id="${key}"][aria-selected="true"]`)).toHaveCount(1);
  await expect(page.getByTestId("results")).toContainText("V");
  // A rules check opens the hidden messages pane
  await ribbon(page, "View", "toggle-bottom");
  const messages = page.locator("section.messages");
  await expect(messages).toBeHidden();
  await ribbon(page, "Analysis", "rules-check");
  await waitForNotice(page, "Rules check finished");
  await expect(messages).toBeVisible();
  const message = page.getByRole("region", { name: "Messages" }).locator("button:not([disabled])").first();
  await message.click();
  await expect(statusBar(page)).not.toContainText("Nothing selected");
});

test("unsaved changes guard, documents and errors", async ({ page }) => {
  await startApp(page);
  await openProject(page, SAMPLES[2]!.file);
  const session = await activeSession(page.request);
  const settings = await backend<{ pages: { Simulation: { values: { run_sc_gf: boolean } } } }>(
    page.request,
    "project.settings",
    {},
    session,
  );
  const runScGf = settings.pages.Simulation.values.run_sc_gf;
  await backend(page.request, "project.set_settings", { values: { Simulation: { run_sc_gf: !runScGf } } }, session);
  await expect(page).toHaveTitle("*voltage_test.gepro – GElectrical");
  // Undo through the ribbon clears the change (one entry per command)
  await header(page, "undo");
  await expect(page).toHaveTitle("voltage_test.gepro – GElectrical");
  // A18: the step taken is reported, as in the legacy infobar
  await expect(page.getByRole("region", { name: "Notifications" })).toContainText(/Undo \S/);
  await header(page, "redo");
  await expect(page).toHaveTitle("*voltage_test.gepro – GElectrical");

  // A second project opens in its own document; closing the changed one asks first
  await openProject(page, SAMPLES[0]!.file);
  const rail = page.getByRole("navigation", { name: "Open projects" });
  await expect(rail.locator(".eui-rail__tile")).toHaveCount(2);
  await rail.getByRole("button", { name: /^voltage_test/ }).click();
  await expect(page).toHaveTitle("*voltage_test.gepro – GElectrical");
  await rail.getByRole("button", { name: /^voltage_test/ }).hover();
  await rail.getByRole("button", { name: /Close voltage_test/ }).click();
  await expect(page.getByText("Save the changes to “voltage_test” before closing?")).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(rail.locator(".eui-rail__tile")).toHaveCount(2);
  await rail.getByRole("button", { name: /^voltage_test/ }).hover();
  await rail.getByRole("button", { name: /Close voltage_test/ }).click();
  await page.getByTestId("discard").click();
  await expect(rail.locator(".eui-rail__tile")).toHaveCount(1);
  await expect(page).toHaveTitle("sample.gepro – GElectrical");

  // Opening a file that is not a project reports the error and keeps the document
  await header(page, "open");
  await page.getByRole("button", { name: "Other projects…" }).click();
  await answerPath(page, join(tmpdir(), "missing-project.gepro"));
  await waitForNotice(page, "Could not open missing-project.gepro");
  await expect(rail.locator(".eui-rail__tile")).toHaveCount(1);
});

test("help and about", async ({ page }) => {
  await startApp(page);
  await appMenu(page, "about");
  const about = page.getByRole("dialog", { name: "About GElectrical" });
  await expect(about).toBeVisible();
  await expect(about.getByTestId("about-version")).toContainText("Version");
  await expect(about).toContainText("Central Public Works Department");
  await about.getByTestId("about-tab-components").click();
  await expect(about.getByTestId("about-components")).toContainText("pandapower");
  await about.getByTestId("about-tab-licence").click();
  await expect(about).toContainText("GNU General Public License");
  await about.getByRole("button", { name: "Close dialog" }).click();
  await expect(about).toBeHidden();
  const popup = page.waitForEvent("popup");
  await ribbon(page, "Settings", "help");
  expect((await popup).url()).toContain("gelectrical.readthedocs.io");
});

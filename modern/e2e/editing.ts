// SPDX-License-Identifier: GPL-3.0-or-later
// Helpers of the M10 editing workflows: pointer actions at drawing
// coordinates, backend reads for assertions, and a recorder of the commands
// the shell sends (for the connectivity replay, tests/services/test_schematic_replay.py).
import { expect, type APIRequestContext, type Page, type Request } from "@playwright/test";
import { activeSession, backend } from "./harness";

export interface SheetDto {
  uid: string;
  name: string;
  fields: Record<string, unknown>;
  elements: {
    uid: string;
    code: string;
    x: number;
    y: number;
    orientation: string;
    ports: [number, number][];
    points?: [number, number][];
    children?: string[];
    fields: Record<string, unknown>;
  }[];
}

export interface HistoryDto {
  can_undo: boolean;
  can_redo: boolean;
  undo_text: string;
  redo_text: string;
  undo_count: number;
}

export function canvas(page: Page) {
  return page.getByTestId("schematic");
}

/** Page coordinates of a drawing point (the view publishes its transform in `data-view`). */
export async function toClient(page: Page, x: number, y: number) {
  const view = (await canvas(page).getAttribute("data-view")) ?? "1,0,0";
  const [scale, tx, ty] = view.split(",").map(Number) as [number, number, number];
  const box = (await canvas(page).boundingBox())!;
  return { x: box.x + x * scale + tx, y: box.y + y * scale + ty };
}

export async function hoverAt(page: Page, x: number, y: number) {
  const p = await toClient(page, x, y);
  await page.mouse.move(p.x, p.y);
}

export async function clickAt(
  page: Page,
  x: number,
  y: number,
  options: { shift?: boolean; button?: "left" | "right" | "middle" } = {},
) {
  const p = await toClient(page, x, y);
  await page.mouse.move(p.x, p.y);
  if (options.shift) await page.keyboard.down("Shift");
  await page.mouse.click(p.x, p.y, { button: options.button ?? "left" });
  if (options.shift) await page.keyboard.up("Shift");
}

export async function dblclickAt(page: Page, x: number, y: number) {
  const p = await toClient(page, x, y);
  await page.mouse.move(p.x, p.y);
  await page.mouse.dblclick(p.x, p.y);
}

export async function dragBetween(page: Page, from: [number, number], to: [number, number]) {
  const a = await toClient(page, ...from);
  const b = await toClient(page, ...to);
  await page.mouse.move(a.x, a.y);
  await page.mouse.down();
  await page.mouse.move((a.x + b.x) / 2, (a.y + b.y) / 2, { steps: 4 });
  await page.mouse.move(b.x, b.y, { steps: 4 });
  await page.mouse.up();
}

/** Moves an element: the drag picks it up, a click drops it. */
export async function moveBetween(page: Page, from: [number, number], to: [number, number]) {
  await dragBetween(page, from, to);
  await expect(canvas(page)).toHaveAttribute("data-tool", "move");
  await clickAt(page, ...to);
}

export async function sheetOf(request: APIRequestContext, index = 0): Promise<SheetDto> {
  const session = await activeSession(request);
  const state = await backend<{ sheets: { uid: string }[] }>(request, "project.state", {}, session);
  return backend<SheetDto>(request, "drawing.sheet", { sheet: state.sheets[index]!.uid }, session);
}

export async function historyOf(request: APIRequestContext): Promise<HistoryDto> {
  const session = await activeSession(request);
  return backend<HistoryDto>(request, "history.state", {}, session);
}

/** Waits until the last undo entry has `label` (one command, one entry). */
export async function expectUndo(request: APIRequestContext, label: string | RegExp, count?: number) {
  await expect
    .poll(async () => ((await historyOf(request)).undo_text ?? "").replace(/^Undo /, ""), { timeout: 20_000 })
    .toMatch(typeof label === "string" ? new RegExp(`^${label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}$`) : label);
  if (count !== undefined) expect((await historyOf(request)).undo_count).toBe(count);
}

export async function insertFromPalette(page: Page, code: string) {
  await page.getByRole("tab", { name: "Elements", exact: true }).click();
  await page.locator(`.palette__item[data-code="${code}"]`).click();
  await expect(canvas(page)).toHaveAttribute("data-tool", "place");
}

const QUERIES = new Set([
  "drawing.scene",
  "drawing.sheet",
  "drawing.sheets",
  "drawing.element",
  "drawing.selection",
  "drawing.floating_scene",
  "drawing.copy",
  "drawing.connectivity",
  "drawing.hit_test",
]);

export interface RecordedCommand {
  method: string;
  params: Record<string, unknown>;
  created: string[];
}

/** Records the drawing commands the page sends through the dev bridge, with the uids they create. */
export function recordCommands(page: Page) {
  const pending: Promise<RecordedCommand | null>[] = [];
  const onRequest = (request: Request) => {
    if (!request.url().endsWith("/__backend/request") || request.method() !== "POST") return;
    const body = request.postDataJSON() as { method: string; params?: Record<string, unknown> };
    if (!body.method.startsWith("drawing.") || QUERIES.has(body.method)) return;
    pending.push(
      (async () => {
        const response = await request.response();
        const reply = (await response?.json()) as { result?: { value?: { uids?: string[]; uid?: string } } };
        const value = reply.result?.value;
        if (!reply.result) return null;
        const params = { ...(body.params ?? {}) };
        delete params.if_revision;
        const created = body.method === "drawing.assemble" ? [value?.uid ?? ""] : (value?.uids ?? []);
        return { method: body.method, params, created };
      })(),
    );
  };
  page.on("request", onRequest);
  return {
    async stop(): Promise<RecordedCommand[]> {
      page.off("request", onRequest);
      return (await Promise.all(pending)).filter((c): c is RecordedCommand => c !== null);
    },
  };
}

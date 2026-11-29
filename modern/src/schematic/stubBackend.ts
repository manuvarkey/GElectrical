// SPDX-License-Identifier: GPL-3.0-or-later
// PoC stand-in for the backend drawing service (M7 only).
//
// Records each edit as the M4 protocol command it would send and applies a
// provisional result to the scene so that both candidate editors can be
// exercised without a live backend. M9 replaces this with the real backend,
// which returns authoritative geometry and connectivity. The Python test
// tests/services/test_schematic_replay.py replays the recorded commands
// through the real services and checks the stub's final geometry.
import { shallowRef } from "vue";
import type { Catalog, Orientation, Point, RecordedCommand, SceneElement, SheetScene, SymbolType } from "./types";

/** Port pick box of the legacy editor (constants.SELECT_PORT_RECT). */
export const PORT_PICK = 16;

export interface StubChange {
  sheet: string;
  added: string[];
  updated: string[];
  removed: string[];
}

function fmt(value: number): string {
  return String(Math.round(value * 1000) / 1000 + 0);
}

export function elementTransform(x: number, y: number, orientation: Orientation): string {
  return orientation === "horizontal" ? `matrix(0 -1 1 0 ${fmt(x)} ${fmt(y)})` : `translate(${fmt(x)} ${fmt(y)})`;
}

/** Global position of a local point (element.get_ports_global). */
export function localToGlobal(x: number, y: number, orientation: Orientation, local: Point): Point {
  return orientation === "horizontal" ? [x + local[1], y - local[0]] : [x + local[0], y + local[1]];
}

function globalToLocal(element: SceneElement, point: Point): Point {
  const dx = point[0] - element.x;
  const dy = point[1] - element.y;
  return element.orientation === "horizontal" ? [-dy, dx] : [dx, dy];
}

/** Bounds of an element (element.get_dimensions) from its unrotated model size. */
function bounds(x: number, y: number, orientation: Orientation, w: number, h: number): SceneElement["bbox"] {
  return orientation === "horizontal" ? [x, y - w, h, w] : [x, y, w, h];
}

function modelSize(element: SceneElement): [number, number] {
  const [, , w, h] = element.bbox;
  return element.orientation === "horizontal" ? [h, w] : [w, h];
}

export function junctionsOf(elements: readonly SceneElement[]): Point[] {
  const counts = new Map<string, number>();
  for (const element of elements) {
    for (const [x, y] of element.ports) counts.set(`${x},${y}`, (counts.get(`${x},${y}`) ?? 0) + 1);
  }
  return [...counts.entries()]
    .filter(([, count]) => count >= 3)
    .map(([key]) => key.split(",").map(Number) as Point)
    .sort((a, b) => a[0] - b[0] || a[1] - b[1]);
}

export class StubBackend {
  readonly sheets = shallowRef<SheetScene[]>([]);
  readonly commands: RecordedCommand[] = [];
  readonly listeners = new Set<(change: StubChange) => void>();
  private readonly types: Map<string, SymbolType>;
  private created = 0;

  constructor(sheets: SheetScene[], catalog: Catalog) {
    this.sheets.value = structuredClone(sheets);
    this.types = new Map(catalog.types.map((t) => [t.code, t]));
  }

  sheet(id: string): SheetScene {
    const sheet = this.sheets.value.find((s) => s.id === id);
    if (!sheet) throw new Error(`Unknown sheet ${id}`);
    return sheet;
  }

  symbol(code: string): SymbolType {
    const type = this.types.get(code);
    if (!type) throw new Error(`Unknown element type ${code}`);
    return type;
  }

  private find(id: string): [SheetScene, SceneElement] {
    for (const sheet of this.sheets.value) {
      const element = sheet.elements.find((e) => e.id === id);
      if (element) return [sheet, element];
    }
    throw new Error(`Unknown element ${id}`);
  }

  /** Port or grid point used for a pointer position (legacy snapping order). */
  snap(sheetId: string, x: number, y: number): Point {
    const sheet = this.sheet(sheetId);
    const half = PORT_PICK / 2;
    for (const element of sheet.elements) {
      for (const port of element.ports) {
        if (Math.abs(port[0] - x) <= half && Math.abs(port[1] - y) <= half) return [port[0], port[1]];
      }
    }
    return [Math.round(x / sheet.grid) * sheet.grid + 0, Math.round(y / sheet.grid) * sheet.grid + 0];
  }

  /** Element placed so that its attachment port is at `at` (floating model placement). */
  placeSymbol(code: string, at: Point, orientation: Orientation, attachmentPort: number, id: string): SceneElement {
    const type = this.symbol(code);
    const port = type.ports[attachmentPort] ?? [0, 0];
    const offset = localToGlobal(0, 0, orientation, port);
    const x = at[0] - offset[0];
    const y = at[1] - offset[1];
    return {
      id,
      code,
      x,
      y,
      orientation,
      transform: elementTransform(x, y, orientation),
      ports: type.ports.map((p) => localToGlobal(x, y, orientation, p)),
      bbox: bounds(x, y, orientation, type.bbox[2], type.bbox[3]),
      layers: structuredClone(type.layers),
    };
  }

  /** Replaces a sheet's elements (new objects, so views can compare by identity). */
  private commit(sheetId: string, elements: SceneElement[], change: Omit<StubChange, "sheet">): void {
    this.sheets.value = this.sheets.value.map((s) =>
      s.id === sheetId ? { ...s, elements, junctions: junctionsOf(elements) } : s,
    );
    for (const listener of this.listeners) listener({ sheet: sheetId, ...change });
  }

  private record(method: string, params: Record<string, unknown>): void {
    this.commands.push({ method, params: structuredClone(params) });
  }

  insert(sheet: string, code: string, x: number, y: number, orientation: Orientation, attachmentPort: number): string {
    this.record("drawing.insert", { sheet, code, x, y, orientation, attachment_port: attachmentPort });
    const id = `new${++this.created}`;
    const element = this.placeSymbol(code, this.snap(sheet, x, y), orientation, attachmentPort, id);
    this.commit(sheet, [...this.sheet(sheet).elements, element], { added: [id], updated: [], removed: [] });
    return id;
  }

  move(ids: string[], dx: number, dy: number): void {
    if (ids.length === 0 || (dx === 0 && dy === 0)) return;
    this.record("drawing.move", { uids: ids, dx, dy });
    const [sheet] = this.find(ids[0] ?? "");
    const moved = new Set<string>();
    for (const id of ids) {
      moved.add(id);
      for (const child of this.find(id)[1].children ?? []) moved.add(child);
    }
    const elements = sheet.elements.map((item): SceneElement => {
      if (!moved.has(item.id)) return item;
      const x = item.x + dx;
      const y = item.y + dy;
      return {
        ...item,
        x,
        y,
        transform: elementTransform(x, y, item.orientation),
        ports: item.ports.map(([px, py]) => [px + dx, py + dy]),
        bbox: [item.bbox[0] + dx, item.bbox[1] + dy, item.bbox[2], item.bbox[3]],
        ...(item.points ? { points: item.points.map(([px, py]): Point => [px + dx, py + dy]) } : {}),
      };
    });
    this.commit(sheet.id, elements, { added: [], updated: [...moved], removed: [] });
  }

  rotate(id: string): void {
    const [sheet, element] = this.find(id);
    if (element.code === "element_wire" || element.code === "element_assembly") return;
    this.record("drawing.rotate", { uid: id });
    const local = element.ports.map((p) => globalToLocal(element, p));
    const [w, h] = modelSize(element);
    const first = element.ports[0];
    const orientation: Orientation = element.orientation === "horizontal" ? "vertical" : "horizontal";
    let { x, y } = element;
    if (first && local[0]) {
      const moved = localToGlobal(x, y, orientation, local[0]);
      x += first[0] - moved[0];
      y += first[1] - moved[1];
    }
    const rotated: SceneElement = {
      ...element,
      x,
      y,
      orientation,
      ports: local.map((p) => localToGlobal(x, y, orientation, p)),
      transform: elementTransform(x, y, orientation),
      bbox: bounds(x, y, orientation, w, h),
    };
    this.commit(
      sheet.id,
      sheet.elements.map((e) => (e.id === id ? rotated : e)),
      { added: [], updated: [id], removed: [] },
    );
  }

  addWire(sheet: string, points: Point[]): string {
    this.record("drawing.add_wire", { sheet, points: points.map((p) => [p[0], p[1]]) });
    const snapped = points.map(([x, y]) => this.snap(sheet, x, y));
    const xs = snapped.map((p) => p[0]);
    const ys = snapped.map((p) => p[1]);
    const x = Math.min(...xs);
    const y = Math.min(...ys);
    const local = snapped.map(([px, py]) => [px - x, py - y] as Point);
    const id = `new${++this.created}`;
    const items = local.slice(1).map((p, i) => {
      const prev = local[i] ?? p;
      return { d: `M ${prev[0]} ${prev[1]} L ${p[0]} ${p[1]}`, fill: false, dash: [], width: "normal" as const };
    });
    const wire: SceneElement = {
      id,
      code: "element_wire",
      x,
      y,
      orientation: "vertical",
      transform: elementTransform(x, y, "vertical"),
      ports: [snapped[0] ?? [x, y], snapped[snapped.length - 1] ?? [x, y]],
      bbox: [x, y, Math.max(...xs) - x, Math.max(...ys) - y],
      layers: [
        { kind: "schem", tone: "normal", items },
        { kind: "text", tone: "normal", lines: [] },
      ],
      points: snapped,
    };
    this.commit(sheet, [...this.sheet(sheet).elements, wire], { added: [id], updated: [], removed: [] });
    return id;
  }

  remove(ids: string[]): void {
    if (ids.length === 0) return;
    this.record("drawing.delete", { uids: ids });
    const [sheet] = this.find(ids[0] ?? "");
    const gone = new Set(ids);
    this.commit(
      sheet.id,
      sheet.elements.filter((e) => !gone.has(e.id)),
      { added: [], updated: [], removed: [...ids] },
    );
  }
}

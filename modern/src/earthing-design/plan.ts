// SPDX-License-Identifier: GPL-3.0-or-later
// Display helpers of the earthing plan (ADR 0080). Nothing here is an
// engineering calculation: shapes and voltages come from the backend.
//
// The drawing unit of the plan is one millimetre in whole numbers, with y
// downwards as on the screen. Snapped points are then exact, which they would
// not be with a grid of 0.1 m.
import type { EuiPoint, EuiRect, EuiViewport } from "@kavilgroup/engineering-ui/drawing";
import { snapPoint } from "@kavilgroup/engineering-ui/drawing";
import type { Electrode, ElectrodeShape, FieldValues, LayoutDetail, MapBand, PlanPoint, VoltageMap } from "./types";

/** What a click on the plan does. */
export type PlanTool =
  | { mode: "select" }
  /** An electrode that follows the pointer until a click places it. */
  | { mode: "place"; type: string; values: FieldValues }
  /** A strip or an outline, drawn point by point. */
  | { mode: "draw"; what: "strip" | "outline"; kind: string; points: PlanPoint[]; values: FieldValues }
  /** Picked up items: a click puts them down (`copy`: a copy of them). */
  | { mode: "move"; uids: string[]; start: PlanPoint; copy: boolean };

export const SELECT: PlanTool = { mode: "select" };

// -- Coordinates ----------------------------------------------------------------

export function toWorld([x, y]: PlanPoint): EuiPoint {
  return { x: x * 1000, y: -y * 1000 + 0 };
}

/** Plan coordinates in metres, exact to 1 mm. */
export function toPlan(point: EuiPoint): PlanPoint {
  return [Math.round(point.x) / 1000 + 0, -Math.round(point.y) / 1000 + 0];
}

// -- Grid and zoom ----------------------------------------------------------------

const GRID_STEPS = [100, 500, 1000, 5000, 10000, 50000, 100000];
/** Grid lines closer than this are not shown (px); the next larger step is used. */
const GRID_PIXELS = 6;

/** Distance of the grid lines at this scale (mm). Points snap to the lines that are shown. */
export function gridStep(scale: number): number {
  return GRID_STEPS.find((step) => step * scale >= GRID_PIXELS) ?? GRID_STEPS[GRID_STEPS.length - 1]!;
}

/** Every fifth or tenth line is stronger: the next "round" distance. */
export function majorStep(step: number): number {
  return String(step).startsWith("5") ? step * 2 : step * 10;
}

/** Scale shown as 100 %: 100 pixels for one metre. */
export const FULL_SCALE = 0.1;
export const ZOOM_LIMITS = { min: FULL_SCALE / 200, max: FULL_SCALE * 20 };
const ZOOM_FACTOR = 1.2;

/** The next zoom step. A site plan goes from hundreds of metres to centimetres, so the steps are equal ratios. */
export function steppedScale(scale: number, direction: 1 | -1): number {
  const step = Math.log(scale / FULL_SCALE) / Math.log(ZOOM_FACTOR);
  const next = direction > 0 ? Math.floor(step + 1e-6) + 1 : Math.ceil(step - 1e-6) - 1;
  return Math.min(ZOOM_LIMITS.max, Math.max(ZOOM_LIMITS.min, FULL_SCALE * ZOOM_FACTOR ** next));
}

/** An existing point near the pointer, otherwise the grid point. */
export function snapped(point: EuiPoint, view: EuiViewport, targets: readonly EuiPoint[]): EuiPoint {
  const reach = 7 / view.scale;
  let best: EuiPoint | null = null;
  let bestDistance = reach;
  for (const target of targets) {
    const distance = Math.hypot(target.x - point.x, target.y - point.y);
    if (distance < bestDistance) {
      best = target;
      bestDistance = distance;
    }
  }
  return best ?? snapPoint(point, gridStep(view.scale));
}

/** Shift while drawing: the line runs along x or y only. */
export function straight(from: EuiPoint, to: EuiPoint): EuiPoint {
  return Math.abs(to.x - from.x) >= Math.abs(to.y - from.y) ? { x: to.x, y: from.y } : { x: from.x, y: to.y };
}

// -- Shapes -----------------------------------------------------------------------

export interface PlanShape {
  /** Points of conductors along the plan (mm). */
  lines: [EuiPoint, EuiPoint][];
  /** Vertical rods: seen from above they are a point. */
  dots: EuiPoint[];
  polygons: EuiPoint[][];
}

/** The shape of an electrode seen from above. */
export function planShape(shape: ElectrodeShape): PlanShape {
  const result: PlanShape = { lines: [], dots: [], polygons: [] };
  for (const [x1, y1, , x2, y2] of shape.lines) {
    if (x1 === x2 && y1 === y2) result.dots.push(toWorld([x1, y1]));
    else result.lines.push([toWorld([x1, y1]), toWorld([x2, y2])]);
  }
  for (const corners of shape.plates) result.polygons.push(corners.map(([x, y]) => toWorld([x, y])));
  return result;
}

export function path(points: readonly EuiPoint[], closed = false): string {
  if (!points.length) return "";
  return `M ${points.map((p) => `${p.x} ${p.y}`).join(" L ")}${closed ? " Z" : ""}`;
}

export function shapePath(shape: PlanShape): string {
  return [...shape.lines.map((line) => path(line)), ...shape.polygons.map((polygon) => path(polygon, true))].join(" ");
}

export function bounds(points: readonly EuiPoint[]): EuiRect {
  const xs = points.map((p) => p.x);
  const ys = points.map((p) => p.y);
  const x = Math.min(...xs);
  const y = Math.min(...ys);
  return { x, y, width: Math.max(...xs) - x, height: Math.max(...ys) - y };
}

export function shapePoints(shape: PlanShape): EuiPoint[] {
  return [...shape.lines.flat(), ...shape.dots, ...shape.polygons.flat()];
}

/** Points that new points snap to: ends of conductors, rods, plate corners and corners of outlines. */
export function snapTargets(layout: LayoutDetail): EuiPoint[] {
  return [
    ...layout.electrodes.flatMap((item) => shapePoints(planShape(item.shape))),
    ...layout.outlines.flatMap((item) => item.points.map(toWorld)),
  ];
}

/** What a layout with this many earth networks can be told apart by; more share a neutral colour and have their name. */
export function networkColor(layout: LayoutDetail, network: string | null): string {
  const index = layout.networks.findIndex((item) => item.uid === network);
  return index >= 0 && index < 8 ? `var(--eui-chart-${index + 1})` : "var(--eui-icon)";
}

/** Electrodes that can be turned with the R key. */
export function turned(electrode: Pick<Electrode, "values">): FieldValues | null {
  const angle = electrode.values.angle;
  return typeof angle === "number" ? { angle: (angle + 90) % 360 } : null;
}

// -- Voltage maps ------------------------------------------------------------------

export function decodeValues(map: Pick<VoltageMap, "values">): Float32Array {
  const text = atob(map.values);
  const bytes = new Uint8Array(text.length);
  for (let i = 0; i < text.length; i++) bytes[i] = text.charCodeAt(i);
  const view = new DataView(bytes.buffer);
  const values = new Float32Array(bytes.length / 4);
  for (let i = 0; i < values.length; i++) values[i] = view.getFloat32(i * 4, true);
  return values;
}

/** Value at a point of the plan (the nearest calculated one), or null where there is none. */
export function valueAt(map: VoltageMap, values: Float32Array, [x, y]: PlanPoint): number | null {
  const column = Math.round((x - map.x0) / map.spacing);
  const row = Math.round((y - map.y0) / map.spacing);
  if (column < 0 || row < 0 || column >= map.nx || row >= map.ny) return null;
  const value = values[row * map.nx + column]!;
  return Number.isNaN(value) ? null : value;
}

export type Rgb = [number, number, number];

/** Colours of the bands: one hue from light to dark, and the danger colour above the limit. */
export function bandColors(bands: readonly MapBand[], hue: Rgb, danger: Rgb, background: Rgb): Rgb[] {
  const normal = bands.filter((band) => !band.over).length;
  return bands.map((band, index) => {
    if (band.over) return danger;
    const share = normal === 1 ? 0.4 : 0.14 + (0.76 * index) / (normal - 1);
    return hue.map((c, i) => Math.round(c * share + background[i]! * (1 - share))) as Rgb;
  });
}

export function rgbText(color: Rgb): string {
  return `rgb(${color.join(", ")})`;
}

/** Image of a map: RGBA rows from the top (largest y) down, `zoom` pixels for each step between the points. */
export function mapPixels(
  map: VoltageMap,
  values: Float32Array,
  bands: readonly MapBand[],
  colors: readonly Rgb[],
  zoom: number,
): { width: number; height: number; data: Uint8ClampedArray<ArrayBuffer> } {
  const width = map.nx * zoom;
  const height = map.ny * zoom;
  const data = new Uint8ClampedArray(width * height * 4);
  for (let py = 0; py < height; py++) {
    // Position in rows of the map; the pixel centre of point j is j
    const v = Math.min(map.ny - 1, Math.max(0, map.ny - 1 - ((py + 0.5) / zoom - 0.5)));
    const j = Math.min(map.ny - 2, Math.floor(v));
    const fv = v - j;
    for (let px = 0; px < width; px++) {
      const u = Math.min(map.nx - 1, Math.max(0, (px + 0.5) / zoom - 0.5));
      const i = Math.min(map.nx - 2, Math.floor(u));
      const fu = u - i;
      const at = j * map.nx + i;
      let value =
        (values[at]! * (1 - fu) + values[at + 1]! * fu) * (1 - fv) +
        (values[at + map.nx]! * (1 - fu) + values[at + map.nx + 1]! * fu) * fv;
      // Beside a gap: the nearest point decides
      if (Number.isNaN(value)) value = values[Math.round(v) * map.nx + Math.round(u)]!;
      if (Number.isNaN(value)) continue;
      let band = bands.findIndex((item) => item.to === null || value <= item.to);
      if (band < 0) band = bands.length - 1;
      const offset = (py * width + px) * 4;
      const color = colors[band]!;
      data[offset] = color[0];
      data[offset + 1] = color[1];
      data[offset + 2] = color[2];
      data[offset + 3] = 255;
    }
  }
  return { width, height, data };
}

/** "12.3", "4 560": three significant digits, no exponent. */
export function short(value: number | null | undefined, digits = 3): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "–";
  if (value === 0) return "0";
  const decimals = Math.max(0, digits - 1 - Math.floor(Math.log10(Math.abs(value))));
  return value.toFixed(Math.min(decimals, 6));
}

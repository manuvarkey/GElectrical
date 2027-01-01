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
  /** A strip or an outline, drawn point by point; or the two points of the line of a profile of the voltages. */
  | { mode: "draw"; what: "strip" | "outline" | "profile"; kind: string; points: PlanPoint[]; values: FieldValues }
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

/** The backfill of an electrode seen from above, as one path. */
export function backfillPath(shape: ElectrodeShape): string {
  return (shape.backfill?.plan ?? []).map((piece) => path(piece.map(toWorld), true)).join(" ");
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

// -- Outlines ----------------------------------------------------------------------

/** Metal of buildings, equipment and fences has one colour, areas to check another: neither is that of a network. */
export function outlineColor(kind: string): string {
  return kind === "area" ? "var(--eui-chart-10)" : "var(--eui-chart-9)";
}

/**
 * Colour of the line of an outline on the drawing. Metal connected to an earth network has the colour of that
 * network, so the plan shows what it is bonded to; other metal is neutral. `plain`: the muted line of the plain
 * display, and over a map, whose colours the colours of the networks would mix with.
 */
export function outlineLineColor(
  layout: LayoutDetail,
  item: { kind: string; network: string | null },
  plain: boolean,
): string {
  if (plain) return "var(--eui-schematic-normal)";
  if (item.kind === "area" || !item.network) return outlineColor(item.kind);
  return networkColor(layout, item.network);
}

/**
 * Short marks across a fence for its posts, about `gap` apart, as pairs of points; `size` is half their length.
 * Any unit of length.
 */
export function fenceTicks(points: readonly EuiPoint[], gap: number, size: number): [EuiPoint, EuiPoint][] {
  const ticks: [EuiPoint, EuiPoint][] = [];
  for (let k = 1; k < points.length; k++) {
    const a = points[k - 1]!;
    const b = points[k]!;
    const length = Math.hypot(b.x - a.x, b.y - a.y);
    if (!length) continue;
    // At right angles to the segment
    const nx = (-(b.y - a.y) / length) * size;
    const ny = ((b.x - a.x) / length) * size;
    const count = Math.min(500, Math.max(1, Math.round(length / gap)));
    for (let i = 0; i < count; i++) {
      const t = (i + 0.5) / count;
      const x = a.x + t * (b.x - a.x);
      const y = a.y + t * (b.y - a.y);
      ticks.push([
        { x: x - nx, y: y - ny },
        { x: x + nx, y: y + ny },
      ]);
    }
  }
  return ticks;
}

// -- Distance scales ---------------------------------------------------------------

/** Round distance (m) between the numbers of a scale, at least `room` pixels apart. */
export function scaleStep(pixelsPerMetre: number, room: number): number {
  const raw = room / pixelsPerMetre;
  const power = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 5, 10].map((factor) => factor * power).find((step) => step >= raw * (1 - 1e-9))!;
}

export interface ScaleMark {
  /** m */
  at: number;
  /** Number beside a long mark; empty for the short marks between. */
  text: string;
}

/** Marks of a scale from `from` to `to` (m). */
export function scaleMarks(from: number, to: number, pixelsPerMetre: number, room = 56): ScaleMark[] {
  const step = scaleStep(pixelsPerMetre, room);
  // 2 is divided into 4 parts, 1 and 5 into 5
  const parts = String(step / 10 ** Math.floor(Math.log10(step) + 1e-9)).startsWith("2") ? 4 : 5;
  const digits = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
  const marks: ScaleMark[] = [];
  for (let k = Math.ceil((from / step) * parts - 1e-9); (k * step) / parts <= to + 1e-9; k++)
    marks.push({ at: (k * step) / parts, text: k % parts ? "" : ((k * step) / parts + 0).toFixed(digits) });
  return marks;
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

/** A round value, such as the edge of a colour band, without zeros at its end. */
export function rounded(value: number): string {
  return String(Number(short(value)));
}

export type Rgb = [number, number, number];

/**
 * Share of the colour (against the background) of the bands, from the lowest to the highest one, below and above
 * the limit; and of a single band. The highest share stays well below the full colour, so that electrodes, contour
 * lines and text stay readable on every band. The report uses the same values.
 */
export const BAND_SHARES = { normal: [0.12, 0.65, 0.35], over: [0.3, 0.7, 0.7] } as const;

/** Colours of the bands: light to darker in one hue, and light to darker in the danger colour above the limit. */
export function bandColors(bands: readonly Pick<MapBand, "over">[], hue: Rgb, danger: Rgb, background: Rgb): Rgb[] {
  const count = { normal: bands.filter((band) => !band.over).length, over: bands.filter((band) => band.over).length };
  const index = { normal: 0, over: 0 };
  return bands.map((band) => {
    const kind = band.over ? "over" : "normal";
    const [first, last, single] = BAND_SHARES[kind];
    const share = count[kind] === 1 ? single : first + ((last - first) * index[kind]++) / (count[kind] - 1);
    return (band.over ? danger : hue).map((c, i) => Math.round(c * share + background[i]! * (1 - share))) as Rgb;
  });
}

/** Index of the band of a value. */
export function bandIndex(bands: readonly Pick<MapBand, "to">[], value: number): number {
  const index = bands.findIndex((band) => value <= band.to);
  return index < 0 ? bands.length - 1 : index;
}

export function rgbText(color: Rgb): string {
  return `rgb(${color.join(", ")})`;
}

/** "12.3", "4 560": three significant digits, no exponent. */
export function short(value: number | null | undefined, digits = 3): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "–";
  if (value === 0) return "0";
  const decimals = Math.max(0, digits - 1 - Math.floor(Math.log10(Math.abs(value))));
  return value.toFixed(Math.min(decimals, 6));
}

// SPDX-License-Identifier: GPL-3.0-or-later
// Editor tools of the schematic view (M10) and the display helpers they use.
// Display only: the point sent with a command is the snapped point the user
// saw (port under the pointer, else the grid point), and the backend snaps
// again with the same rules (DrawingModel.get_port_around_coordinate,
// get_grid_point), so the committed result equals the preview.
import type { EuiFieldValue } from "@kavilgroup/engineering-ui";
import type { BlockItem, BlockVariant } from "../services/types";
import type { Orientation, Point, SceneElement } from "./types";

/** A variant of a library block (ADR 0085). */
export interface PlacedBlock {
  item: BlockItem;
  variant: BlockVariant;
}

/** What a placement inserts: a palette element with insert-time fields, or clipboard text (`block`: from the library). */
export type PlaceSource =
  | { kind: "element"; code: string; fields: Record<string, EuiFieldValue> }
  | { kind: "paste"; text: string; block?: PlacedBlock };

export type EditorTool =
  | { mode: "select" }
  | { mode: "place"; source: PlaceSource; orientation: Orientation; port: number }
  | { mode: "wire"; points: Point[] }
  /** A placed element picked up at `start` (drawing units): it follows the pointer until a click drops it. */
  | { mode: "move"; id: string; start: Point };

export const SELECT_TOOL: EditorTool = { mode: "select" };

/** Port pick box of the legacy editor (constants.SELECT_PORT_RECT, drawing units). */
export const PORT_PICK = 16;

/** Legacy zoom: scale 0.4–2.6 in 0.2 steps (DrawingView.on_mouse_scroll, zoom buttons). */
export const ZOOM_STEP = 0.2;
export const ZOOM_MIN = 0.4;
export const ZOOM_MAX = 2.6;

/** Next legacy zoom step from any scale (a fitted scale snaps to the step grid first). */
export function steppedScale(scale: number, direction: 1 | -1): number {
  const steps = Math.round(scale / ZOOM_STEP);
  const onGrid = Math.abs(scale - steps * ZOOM_STEP) < 1e-6;
  const base = onGrid ? steps : direction > 0 ? Math.floor(scale / ZOOM_STEP) : Math.ceil(scale / ZOOM_STEP);
  const next = (base + direction) * ZOOM_STEP;
  return Math.round(Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, next)) * 10) / 10;
}

/** First port inside the pick box around `point`, in element order (rect_contains_point). */
export function portAt(point: Point, elements: readonly SceneElement[], pick = PORT_PICK): Point | null {
  const x0 = Math.trunc(point[0] - pick / 2);
  const y0 = Math.trunc(point[1] - pick / 2);
  for (const element of elements) {
    if (element.code === "element_display_node") continue;
    for (const [x, y] of element.ports) {
      if (x0 <= x && x < x0 + pick && y0 <= y && y < y0 + pick) return [x, y];
    }
  }
  return null;
}

/** Grid point (DrawingModel.get_grid_point). */
export function gridPoint(point: Point, grid: number): Point {
  return [Math.round(point[0] / grid) * grid, Math.round(point[1] / grid) * grid];
}

/** The point a click commits: the port under the pointer, else the grid point. */
export function snapPoint(point: Point, elements: readonly SceneElement[], grid: number): Point {
  return portAt(point, elements) ?? gridPoint(point, grid);
}

/** Wire points without consecutive duplicates. */
export function wirePoints(points: readonly Point[]): Point[] {
  return points.filter((p, i) => i === 0 || p[0] !== points[i - 1]![0] || p[1] !== points[i - 1]![1]);
}

export type ShortcutAction =
  | "cancel"
  | "delete"
  | "rotate"
  | "cycle-port"
  | "finish-wire"
  | "undo-point"
  | "fit"
  | "zoom-in"
  | "zoom-out"
  | "next-element"
  | "previous-element"
  | { pan: [number, number] }
  | { move: [number, number] };

/**
 * Keys handled by the focused drawing: legacy R (rotate), C (port cycle),
 * Escape, Delete; Enter/Backspace finish or shorten a wire; ] and [ step
 * through elements; arrows pan (the legacy view scrolled); Shift+arrows move
 * the selection by one grid step. Ctrl shortcuts are handled by the shell.
 */
export function shortcutAction(event: KeyboardEvent, grid: number, pan = 48): ShortcutAction | null {
  if (event.ctrlKey || event.metaKey || event.altKey) return null;
  const arrow: Record<string, [number, number]> = {
    ArrowLeft: [-1, 0],
    ArrowRight: [1, 0],
    ArrowUp: [0, -1],
    ArrowDown: [0, 1],
  };
  const direction = arrow[event.key];
  if (direction) {
    return event.shiftKey
      ? { move: [direction[0] * grid, direction[1] * grid] }
      : { pan: [direction[0] ? -direction[0] * pan : 0, direction[1] ? -direction[1] * pan : 0] };
  }
  switch (event.key) {
    case "Escape":
      return "cancel";
    case "Delete":
      return "delete";
    case "r":
    case "R":
      return "rotate";
    case "c":
    case "C":
      return "cycle-port";
    case "Enter":
      return "finish-wire";
    case "Backspace":
      return "undo-point";
    case "f":
    case "F":
    case "0":
      return "fit";
    case "+":
    case "=":
      return "zoom-in";
    case "-":
      return "zoom-out";
    case "]":
      return "next-element";
    case "[":
      return "previous-element";
    default:
      return null;
  }
}

/** Accessible name of an element for screen readers (code and visible label text). */
export function elementName(code: string, labels: string[]): string {
  const type = code.replace(/^element_/, "").replace(/_/g, " ");
  const text = labels
    .filter((l) => l.trim())
    .slice(0, 2)
    .join(", ");
  return text ? `${type}: ${text}` : type;
}

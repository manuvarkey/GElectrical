// SPDX-License-Identifier: GPL-3.0-or-later
// Editing state and key bindings shared by both PoC candidates, so that the
// same user actions produce the same commands whatever the renderer.
import type { Orientation, Point } from "./types";

export type EditorTool =
  | { mode: "select" }
  | { mode: "insert"; code: string; orientation: Orientation; port: number }
  | { mode: "wire"; points: Point[] };

export type EditorAction =
  | "cancel"
  | "delete"
  | "rotate"
  | "cycle-port"
  | "finish-wire"
  | "undo-point"
  | "fit"
  | "zoom-in"
  | "zoom-out"
  | "select-all"
  | "next-element"
  | "previous-element"
  | { move: [number, number] };

/** Legacy shortcuts (R rotate, C port cycle, Escape cancel) plus viewer and keyboard-selection keys. */
export function keyAction(event: KeyboardEvent, grid: number): EditorAction | null {
  const key = event.key;
  if (event.ctrlKey || event.metaKey) return key === "a" || key === "A" ? "select-all" : null;
  switch (key) {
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
      return "fit";
    case "+":
    case "=":
      return "zoom-in";
    case "-":
      return "zoom-out";
    case "Tab":
      return event.shiftKey ? "previous-element" : "next-element";
    case "ArrowLeft":
      return { move: [-grid, 0] };
    case "ArrowRight":
      return { move: [grid, 0] };
    case "ArrowUp":
      return { move: [0, -grid] };
    case "ArrowDown":
      return { move: [0, grid] };
    default:
      return null;
  }
}

export function nextPort(port: number, portCount: number): number {
  return portCount > 0 ? (port + 1) % portCount : 0;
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

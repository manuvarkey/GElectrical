// SPDX-License-Identifier: GPL-3.0-or-later
// Scene data produced by gelectrical/symbols/scene.py (scene version 1).
// The frontend only displays it; geometry, labels and junctions come from Python.

export type Tone = "normal" | "inactive" | "warning" | "overlay-bg" | "overlay-text" | "selected";
export type WidthCode = "thin" | "normal" | "thick" | "thicker";
export type Orientation = "vertical" | "horizontal";
export type Point = [number, number];

export interface PathItem {
  d: string;
  fill: boolean;
  dash: number[];
  width: WidthCode;
}

export interface LabelLine {
  text: string;
  x: number;
  y: number;
  size: number;
  bold: boolean;
  /** Measured line width; the line is drawn stretched to it (absent in older fixtures). */
  width?: number;
}

export type Layer = { kind: "schem"; tone: Tone; items: PathItem[] } | { kind: "text"; tone: Tone; lines: LabelLine[] };

export interface SceneElement {
  id: string;
  code: string;
  x: number;
  y: number;
  orientation: Orientation;
  transform: string;
  /** Global port positions (drawing units). */
  ports: Point[];
  /** Global bounds [x, y, width, height]. */
  bbox: [number, number, number, number];
  layers: Layer[];
  points?: Point[];
  children?: string[];
}

export interface FrameItem {
  code: string;
  x: number;
  y: number;
  transform: string;
  layers: Layer[];
}

export interface SheetScene {
  version: number;
  id: string;
  name: string;
  width: number;
  height: number;
  grid: number;
  frame: FrameItem[];
  elements: SceneElement[];
  junctions: Point[];
}

export interface SceneFixture {
  generator: string;
  source: string;
  sceneVersion: number;
  strokeWidths: Record<WidthCode, number>;
  sheets: SheetScene[];
}

export interface SymbolType {
  code: string;
  name: string;
  group: string;
  /** Local ports (vertical orientation, drawing units). */
  ports: Point[];
  bbox: [number, number, number, number];
  layers: Layer[];
}

export interface Catalog {
  generator: string;
  sceneVersion: number;
  grid: number;
  strokeWidths: Record<WidthCode, number>;
  types: SymbolType[];
}

/** A backend command as recorded by the PoC (method and params of the M4 protocol). */
export interface RecordedCommand {
  method: string;
  params: Record<string, unknown>;
}

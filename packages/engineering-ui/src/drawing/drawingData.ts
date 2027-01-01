// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Manu Varkey
//
// A small drawing as plain data, such as a section or a sketch beside the
// fields of an inspector. The host describes it; `EuiDrawing` draws it in the
// colours of the theme. The data has no markup and no colours.

/** Colour role of a layer; a tone that is not known is drawn as `normal`. */
export type EuiDrawingTone =
  /** Lines and text. */
  | "normal"
  /** Something of less importance. */
  | "inactive"
  | "warning"
  /** Filled areas behind other things. */
  | "area-1"
  | "area-2"
  | "area-3"
  /** Things told apart by colour: the chart palette. */
  | `series-${number}`;

export interface EuiDrawingPath {
  /** Path data as in SVG. */
  d: string;
  /** Filled without a line around it; otherwise a line without a fill. */
  fill: boolean;
  /** Lengths of the dashes and gaps; empty for a full line. */
  dash?: number[];
  width?: "thin" | "normal" | "thick" | "thicker";
}

export interface EuiDrawingText {
  text: string;
  /** Left end of the baseline. */
  x: number;
  y: number;
  size: number;
  bold?: boolean;
  /** Width the text was measured with: it is fitted to this. */
  width?: number;
}

export type EuiDrawingLayer =
  | { kind: "schem"; tone: EuiDrawingTone | string; items: EuiDrawingPath[] }
  | { kind: "text"; tone: EuiDrawingTone | string; lines: EuiDrawingText[] };

export interface EuiDrawingData {
  /** Upper left corner and size, in the units of the layers (about 1 px each). */
  x: number;
  y: number;
  width: number;
  height: number;
  /** From back to front. */
  layers: EuiDrawingLayer[];
  /** What the drawing shows, in words, for screen readers. */
  description: string;
}

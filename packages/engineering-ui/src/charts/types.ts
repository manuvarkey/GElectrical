// SPDX-License-Identifier: MIT
// Presentation types of the chart components. They hold labels, points and
// style roles only; the host computes every value.

/** `[x, y]` in the axis units. */
export type EuiPoint = [number, number];

/** Style role of a curve; roles map to theme tokens and line styles. */
export type EuiCurveRole = "curve" | "damage" | "starting";

/** Style role of a marker line. */
export type EuiMarkerRole = "limit" | "fault-max" | "fault-min";

export interface EuiCurveSeries {
  id: string;
  label: string;
  role?: EuiCurveRole;
  points: EuiPoint[];
  /** Draws a marker at each data point. */
  showPoints?: boolean;
}

/** Closed polygon (for example a protection device tolerance band). */
export interface EuiBand {
  id: string;
  label: string;
  points: EuiPoint[];
}

/** Vertical (`axis: "x"`) or horizontal (`axis: "y"`) line at `value`. */
export interface EuiMarker {
  id: string;
  label: string;
  role: EuiMarkerRole;
  axis: "x" | "y";
  value: number;
}

export type EuiRange = [number, number];

/** Legend position set by dragging: its top left corner in percent of the chart width and height. */
export interface EuiLegendPosition {
  left: number;
  top: number;
}

export interface EuiAxisSpec {
  label: string;
  unit: string;
  range: EuiRange;
}

/** Data of `EuiLogLogPlot`. */
export interface EuiLogLogData {
  title?: string;
  x: EuiAxisSpec;
  y: EuiAxisSpec;
  bands: EuiBand[];
  series: EuiCurveSeries[];
  markers: EuiMarker[];
}

/** Meaning of an interval; each has its own colour and pattern. */
export type EuiIntervalTone = "ok" | "bad" | "unknown" | "neutral";

/** Part of a stacked plot that belongs to one of its `groups` (colour, legend entry, highlight). */
export interface EuiGrouped {
  group?: string;
  /** Drawn faint: a second position of a curve, or for reference. */
  faint?: boolean;
  /** Drawn faint above this x value. */
  fadeFrom?: number;
}

/** Horizontal limit drawn only from `from` to `to`, with its label on the line. */
export interface EuiLevelLine extends EuiGrouped {
  id: string;
  label: string;
  value: number;
  from: number;
  to: number;
}

export interface EuiStackedPanel {
  id: string;
  y: EuiAxisSpec;
  /** Share of the height (default 1). */
  weight?: number;
  bands: (EuiBand & EuiGrouped)[];
  series: (EuiCurveSeries & EuiGrouped)[];
  markers: EuiMarker[];
  levels?: EuiLevelLine[];
}

export interface EuiRowInterval {
  from: number;
  to: number;
  tone: EuiIntervalTone;
  /** Drawn in the bar where there is room. */
  label?: string;
}

/** Row under the panels: a heading, or a name with a bar of intervals on the common x axis. */
export interface EuiPlotRow {
  id: string;
  label: string;
  /** Group whose colour the row takes in place of the tone (thin rows). */
  group?: string;
  heading?: boolean;
  /** Thin bar, for a plain range. */
  thin?: boolean;
  intervals?: EuiRowInterval[];
  /** Ticks across the bar. */
  marks?: number[];
  /** Part of the bar underlined; the label says what it is. */
  zone?: { from: number; to: number };
  /** Can be selected with a click or the keyboard. */
  selectable?: boolean;
}

/** Data of `EuiStackedLogPlot`: log-log panels above each other on one x axis. */
export interface EuiStackedLogData {
  title?: string;
  x: EuiAxisSpec;
  /** What the curves belong to, in colour and legend order. */
  groups: { id: string; label: string }[];
  panels: EuiStackedPanel[];
  rows: EuiPlotRow[];
  /** Range of x shaded in every panel. */
  shade?: { from: number; to: number } | null;
}

/** Line or step series of `EuiSeriesChart`. */
export interface EuiSeries {
  id: string;
  label: string;
  points: EuiPoint[];
}

/** Colours read from the theme tokens. */
export interface EuiChartTheme {
  text: string;
  textMuted: string;
  axis: string;
  grid: string;
  gridMinor: string;
  background: string;
  panel: string;
  border: string;
  accent: string;
  focus: string;
  palette: string[];
  roles: Record<EuiMarkerRole, string>;
  tones: Record<EuiIntervalTone, string>;
  fontFamily: string;
  fontSize: number;
}

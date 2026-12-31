// SPDX-License-Identifier: MIT
// Presentation types of the chart components. They hold labels, points and
// style roles only; the host computes every value.

/** `[x, y]` in the axis units. */
export type EuiPoint = [number, number];

/** Style role of a curve; roles map to theme tokens and line styles. A reference line is thin and neutral. */
export type EuiCurveRole = "curve" | "damage" | "starting" | "reference";

/** Style role of a marker line. */
export type EuiMarkerRole = "limit" | "fault-max" | "fault-min";

/** Meaning of an interval; each has its own colour, pattern and sign. `none`: nothing applies there. */
export type EuiIntervalTone = "ok" | "bad" | "unknown" | "neutral" | "none";

/** What the parts of a plot have in common. */
export interface EuiGrouped {
  /** One of the `groups` of a stacked plot (colour, legend entry, highlight). */
  group?: string;
  /** Drawn faint: a second position of a curve, or for reference. */
  faint?: boolean;
  /** Drawn faint above this x value. */
  fadeFrom?: number;
}

export interface EuiCurveSeries extends EuiGrouped {
  id: string;
  label: string;
  role?: EuiCurveRole;
  points: EuiPoint[];
  /** Draws a marker at each data point. */
  showPoints?: boolean;
  /** Separate points without a line, such as readings; hollow ones for those that do not count. */
  symbols?: "filled" | "hollow";
  /** Tints the area above (and right of) or below (and left of) a falling curve. */
  fill?: "above" | "below";
}

/** Closed polygon (for example a protection device tolerance band). */
export interface EuiBand extends EuiGrouped {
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
  /** Short text on the axis at the line (symbol and value); the label shows under the pointer. */
  badge?: string;
}

/** Horizontal limit drawn only from `from` to `to`. */
export interface EuiLevelLine extends EuiGrouped {
  id: string;
  label: string;
  value: number;
  from: number;
  to: number;
  /** Short name on the y axis; the read-out has the label and the value. */
  badge?: string;
  /** Marks the area above the line. */
  fill?: boolean;
}

/** Tinted range of x over the whole height of a plot area. */
export interface EuiRegion {
  from: number;
  to: number;
  tone: EuiIntervalTone;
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
  /** Log axis: labels also at 2 and 5 of each decade, for a range of few decades. */
  fineLabels?: boolean;
}

/** What a log-log plot area shows. */
export interface EuiLogLogPanel {
  y: EuiAxisSpec;
  bands: EuiBand[];
  series: EuiCurveSeries[];
  markers: EuiMarker[];
  levels?: EuiLevelLine[];
  regions?: EuiRegion[];
}

/** Data of `EuiLogLogPlot`. */
export interface EuiLogLogData extends EuiLogLogPanel {
  title?: string;
  x: EuiAxisSpec;
}

/** Plot area of `EuiStackedLogPlot`. */
export interface EuiStackedPanel extends EuiLogLogPanel {
  id: string;
  /** Share of the height (default 1). */
  weight?: number;
}

/** Line of the read-out at the pointer. */
export interface EuiReadoutLine {
  label: string;
  value: string;
}

export interface EuiRowInterval extends EuiRegion {
  /** Short text in the bar where there is room, in place of the sign of the tone. */
  label?: string;
  /** What holds here, for the read-out. */
  detail?: string;
}

/** Row under the panels: a short name, and a bar of intervals on the common x axis. */
export interface EuiPlotRow {
  id: string;
  /** Left of the bar. */
  label: string;
  /** Heading of the read-out and name for screen readers (default the label). */
  title?: string;
  /** Lines of the read-out. */
  detail?: EuiReadoutLine[];
  intervals: EuiRowInterval[];
  /** Ticks across the bar. */
  marks?: number[];
  /** Starts a new group of rows: a gap above it. */
  first?: boolean;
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
  /** Vertical lines through every panel, with their badges under the last one. */
  markers?: EuiMarker[];
  rows: EuiPlotRow[];
}

/** Line or step series of `EuiSeriesChart`. */
export interface EuiSeries {
  id: string;
  label: string;
  points: EuiPoint[];
  /** "reference": a thin dashed line in a muted colour, such as a limit (default "curve"). */
  role?: "curve" | "reference";
}

/** Vertical line at one place of x, such as the place of an object along a distance axis. */
export interface EuiXMark {
  id: string;
  /** Shown in the read-out of the point picker near the line. */
  label: string;
  value: number;
  /** Colour of the line; a muted colour if none. */
  color?: string;
}

/** Shaded range of x over the whole height of the plot, with its label at the top. */
export interface EuiXSpan {
  id: string;
  label: string;
  from: number;
  to: number;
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

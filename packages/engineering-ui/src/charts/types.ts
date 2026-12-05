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
  fontFamily: string;
  fontSize: number;
}

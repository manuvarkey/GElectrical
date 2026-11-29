// SPDX-License-Identifier: MIT
// Keyboard and button zoom for charts with dataZoom components (percent
// windows work on log axes too, where they are linear in log space).

import type { ECharts } from "./echarts";

interface ZoomState {
  start?: number;
  end?: number;
  xAxisIndex?: number | number[];
  yAxisIndex?: number | number[];
  type?: string;
}

export type EuiZoomAxis = "x" | "y";

function windows(chart: ECharts): { index: number; axis: EuiZoomAxis; start: number; end: number }[] {
  const zooms = ((chart.getOption() as { dataZoom?: ZoomState[] }).dataZoom ?? []) as ZoomState[];
  const out: { index: number; axis: EuiZoomAxis; start: number; end: number }[] = [];
  const seen = new Set<EuiZoomAxis>();
  zooms.forEach((zoom, index) => {
    const axis: EuiZoomAxis = zoom.yAxisIndex !== undefined && zoom.xAxisIndex === undefined ? "y" : "x";
    // Inside and slider components of one axis are linked; drive the first.
    if (seen.has(axis)) return;
    seen.add(axis);
    out.push({ index, axis, start: zoom.start ?? 0, end: zoom.end ?? 100 });
  });
  return out;
}

/** Scales the zoom window about its centre (factor < 1 zooms in). */
export function zoomBy(chart: ECharts, factor: number, axes: EuiZoomAxis[] = ["x", "y"]): void {
  for (const w of windows(chart)) {
    if (!axes.includes(w.axis)) continue;
    const centre = (w.start + w.end) / 2;
    const half = Math.min(50, Math.max(0.5, ((w.end - w.start) / 2) * factor));
    let start = centre - half;
    let end = centre + half;
    if (start < 0) [start, end] = [0, end - start];
    if (end > 100) [start, end] = [start - (end - 100), 100];
    chart.dispatchAction({
      type: "dataZoom",
      dataZoomIndex: w.index,
      start: Math.max(0, start),
      end: Math.min(100, end),
    });
  }
}

/** Moves the zoom window by `fraction` of its width (positive: right/up). */
export function panBy(chart: ECharts, axis: EuiZoomAxis, fraction: number): void {
  for (const w of windows(chart)) {
    if (w.axis !== axis) continue;
    const width = w.end - w.start;
    const shift = Math.max(-w.start, Math.min(100 - w.end, width * fraction));
    chart.dispatchAction({ type: "dataZoom", dataZoomIndex: w.index, start: w.start + shift, end: w.end + shift });
  }
}

export function resetZoom(chart: ECharts): void {
  for (const w of windows(chart)) {
    chart.dispatchAction({ type: "dataZoom", dataZoomIndex: w.index, start: 0, end: 100 });
  }
}

/**
 * Handles zoom keys: + and - zoom, arrows pan, 0 resets. Returns true when
 * the key was used.
 */
export function handleZoomKey(chart: ECharts, event: KeyboardEvent, axes: EuiZoomAxis[] = ["x", "y"]): boolean {
  const step = event.shiftKey ? 0.5 : 0.1;
  switch (event.key) {
    case "+":
    case "=":
      zoomBy(chart, 0.8, axes);
      return true;
    case "-":
    case "_":
      zoomBy(chart, 1.25, axes);
      return true;
    case "0":
      resetZoom(chart);
      return true;
    case "ArrowLeft":
      panBy(chart, "x", -step);
      return true;
    case "ArrowRight":
      panBy(chart, "x", step);
      return true;
    case "ArrowUp":
      if (!axes.includes("y")) return false;
      panBy(chart, "y", step);
      return true;
    case "ArrowDown":
      if (!axes.includes("y")) return false;
      panBy(chart, "y", -step);
      return true;
    default:
      return false;
  }
}

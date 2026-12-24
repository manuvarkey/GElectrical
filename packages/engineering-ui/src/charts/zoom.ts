// SPDX-License-Identifier: MIT
// Keyboard, wheel and button zoom for charts with dataZoom components.
// Percent windows are linear in the axis value, so log-log plots use log10
// value axes (logLogOption.ts) to zoom evenly across decades.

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

/**
 * Scales the zoom window (factor < 1 zooms in) about an anchor given per axis
 * as a fraction of the window (0 left or bottom, 1 right or top; default the
 * centre).
 */
export function zoomBy(
  chart: ECharts,
  factor: number,
  axes: EuiZoomAxis[] = ["x", "y"],
  anchor: Partial<Record<EuiZoomAxis, number>> = {},
): void {
  for (const w of windows(chart)) {
    if (!axes.includes(w.axis)) continue;
    const fraction = Math.min(1, Math.max(0, anchor[w.axis] ?? 0.5));
    const width = w.end - w.start;
    const next = Math.min(100, Math.max(1, width * factor));
    const at = w.start + fraction * width;
    let start = at - fraction * next;
    let end = start + next;
    if (start < 0) [start, end] = [0, next];
    if (end > 100) [start, end] = [100 - next, 100];
    chart.dispatchAction({
      type: "dataZoom",
      dataZoomIndex: w.index,
      start: Math.max(0, start),
      end: Math.min(100, end),
    });
  }
}

/**
 * Zooms to a rectangle given in chart pixels (box zoom): each zoomed axis
 * shows the part of its current window that the rectangle spans.
 */
export function zoomToBox(
  chart: ECharts,
  from: [number, number],
  to: [number, number],
  axes: EuiZoomAxis[] = ["x", "y"],
): void {
  const area = plotArea(chart);
  const clamp = (value: number) => Math.min(1, Math.max(0, value));
  const span: Record<EuiZoomAxis, [number, number]> = {
    x: [clamp((from[0] - area.left) / area.width), clamp((to[0] - area.left) / area.width)],
    y: [clamp(1 - (from[1] - area.top) / area.height), clamp(1 - (to[1] - area.top) / area.height)],
  };
  for (const w of windows(chart)) {
    if (!axes.includes(w.axis)) continue;
    const [a, b] = span[w.axis];
    const width = w.end - w.start;
    let start = w.start + Math.min(a, b) * width;
    let end = w.start + Math.max(a, b) * width;
    // Same smallest window as the zoom buttons (1 % of the range)
    if (end - start < 1) {
      const middle = (start + end) / 2;
      start = Math.min(99, Math.max(0, middle - 0.5));
      end = start + 1;
    }
    chart.dispatchAction({ type: "dataZoom", dataZoomIndex: w.index, start, end });
  }
}

/**
 * Plot area in pixels (numeric grid margins of the option). Stacked grids
 * share their left and right margins; the area spans all of them.
 */
export function plotArea(chart: ECharts): { left: number; top: number; width: number; height: number } {
  const grids = (chart.getOption() as { grid?: Record<string, unknown>[] }).grid ?? [];
  const px = (value: unknown) => (typeof value === "number" ? value : 0);
  const grid = grids[0] ?? {};
  const left = px(grid.left);
  const top = grids.length ? Math.min(...grids.map((g) => px(g.top))) : 0;
  const bottom = grids.length ? Math.min(...grids.map((g) => px(g.bottom))) : 0;
  return {
    left,
    top,
    width: Math.max(1, chart.getWidth() - left - px(grid.right)),
    height: Math.max(1, chart.getHeight() - top - bottom),
  };
}

/**
 * Mouse wheel navigation like a drawing view: Ctrl (or Cmd) with the wheel
 * zooms about the pointer, the wheel scrolls vertically and Shift with the
 * wheel (or a horizontal wheel) scrolls horizontally. Axes without zoom are
 * left alone, so the event can scroll the page instead. `x` and `y` are the
 * pointer position relative to the chart. Returns true when the event was used.
 */
export function wheelNavigate(
  chart: ECharts,
  event: Pick<WheelEvent, "deltaX" | "deltaY" | "ctrlKey" | "metaKey" | "shiftKey">,
  x: number,
  y: number,
  axes: EuiZoomAxis[] = ["x", "y"],
): boolean {
  const area = plotArea(chart);
  if (event.ctrlKey || event.metaKey) {
    if (!event.deltaY) return false;
    zoomBy(chart, Math.exp(event.deltaY * 0.002), axes, {
      x: (x - area.left) / area.width,
      y: 1 - (y - area.top) / area.height,
    });
    return true;
  }
  const horizontal = event.shiftKey ? event.deltaY || event.deltaX : event.deltaX;
  const vertical = event.shiftKey ? 0 : event.deltaY;
  let used = false;
  if (horizontal && axes.includes("x")) {
    panBy(chart, "x", horizontal / area.width);
    used = true;
  }
  if (vertical && axes.includes("y")) {
    panBy(chart, "y", -vertical / area.height);
    used = true;
  }
  return used;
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

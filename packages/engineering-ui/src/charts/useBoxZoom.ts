// SPDX-License-Identifier: MIT
// Box zoom for charts with dataZoom components: Shift and drag (or drag while
// the box zoom tool is on) draws a rectangle over the plot area and zooms to it
// on release. Escape cancels a box being drawn.

import { onBeforeUnmount, ref, type Ref, type ShallowRef } from "vue";
import type { ECharts } from "./echarts";
import { plotArea, zoomToBox, type EuiZoomAxis } from "./zoom";

/** Smallest box (pixels on each zoomed axis) that zooms; smaller drags are ignored. */
const MIN_BOX = 4;

export function useBoxZoom(chart: ShallowRef<ECharts | null>, axes: EuiZoomAxis[] = ["x", "y"]) {
  /** Box zoom tool on: a plain drag draws the box instead of panning. */
  const active = ref(false);
  /** Rectangle being drawn, in pixels of the host element (null when none). */
  const box = ref<{ left: number; top: number; width: number; height: number } | null>(null);
  let host: HTMLElement | null = null;
  let origin: [number, number] = [0, 0];
  let current: [number, number] = [0, 0];

  /** Point of the event in chart pixels. */
  function chartPoint(event: MouseEvent, instance: ECharts): [number, number] {
    const rect = instance.getDom().getBoundingClientRect();
    return [event.clientX - rect.left, event.clientY - rect.top];
  }

  function inside(instance: ECharts, [x, y]: [number, number]): boolean {
    const area = plotArea(instance);
    return x >= area.left && x <= area.left + area.width && y >= area.top && y <= area.top + area.height;
  }

  function draw(instance: ECharts) {
    if (!host) return;
    const area = plotArea(instance);
    const offset = instance.getDom().getBoundingClientRect();
    const own = host.getBoundingClientRect();
    const dx = offset.left - own.left;
    const dy = offset.top - own.top;
    const clampX = (x: number) => Math.min(area.left + area.width, Math.max(area.left, x));
    const clampY = (y: number) => Math.min(area.top + area.height, Math.max(area.top, y));
    // Axes that do not zoom keep their whole range: the box spans the plot height or width
    const [x0, x1] = axes.includes("x") ? [clampX(origin[0]), clampX(current[0])] : [area.left, area.left + area.width];
    const [y0, y1] = axes.includes("y") ? [clampY(origin[1]), clampY(current[1])] : [area.top, area.top + area.height];
    box.value = {
      left: dx + Math.min(x0, x1),
      top: dy + Math.min(y0, y1),
      width: Math.abs(x1 - x0),
      height: Math.abs(y1 - y0),
    };
  }

  function onMove(event: MouseEvent) {
    const instance = chart.value;
    if (!instance) return;
    current = chartPoint(event, instance);
    draw(instance);
  }

  function finish(apply: boolean) {
    window.removeEventListener("mousemove", onMove, true);
    window.removeEventListener("mouseup", onUp, true);
    window.removeEventListener("keydown", onKey, true);
    const instance = chart.value;
    const big =
      (!axes.includes("x") || Math.abs(current[0] - origin[0]) >= MIN_BOX) &&
      (!axes.includes("y") || Math.abs(current[1] - origin[1]) >= MIN_BOX);
    box.value = null;
    if (apply && instance && big) zoomToBox(instance, origin, current, axes);
  }

  function onUp(event: MouseEvent) {
    event.stopPropagation();
    const instance = chart.value;
    if (instance) current = chartPoint(event, instance);
    finish(true);
  }

  function onKey(event: KeyboardEvent) {
    if (event.key !== "Escape") return;
    event.preventDefault();
    event.stopPropagation();
    finish(false);
  }

  /** The chart where a press starts a box, else null. */
  function startsBox(event: MouseEvent): ECharts | null {
    const instance = chart.value;
    if (!instance || event.button !== 0 || !(active.value || event.shiftKey)) return null;
    return inside(instance, chartPoint(event, instance)) ? instance : null;
  }

  /**
   * Capture-phase pointerdown on the element around the chart. In Edge (also
   * WebView2) the chart listens to pointer events in place of mouse events, and
   * would pan while the box is drawn. The mousedown that follows starts the box.
   */
  function onPointerDown(event: PointerEvent) {
    if (startsBox(event)) event.stopPropagation();
  }

  /** Capture-phase mousedown on the element around the chart. */
  function onMouseDown(event: MouseEvent) {
    const instance = startsBox(event);
    if (!instance) return;
    const point = chartPoint(event, instance);
    // Keep the press from the chart: no panning, legend drag or click
    event.stopPropagation();
    event.preventDefault();
    host = event.currentTarget as HTMLElement;
    host.focus({ preventScroll: true });
    origin = point;
    current = point;
    draw(instance);
    window.addEventListener("mousemove", onMove, true);
    window.addEventListener("mouseup", onUp, true);
    window.addEventListener("keydown", onKey, true);
  }

  function toggle(on: boolean) {
    active.value = on;
  }

  onBeforeUnmount(() => finish(false));

  return { active: active as Readonly<Ref<boolean>>, box, toggle, onPointerDown, onMouseDown };
}

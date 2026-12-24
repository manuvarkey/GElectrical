// SPDX-License-Identifier: MIT
// Point picker of the chart components: follows the pointer over the plot
// area and asks the host component for the read-out at the pointer's x value
// (in axis units), between data points. The crosshair and its axis labels
// are the ECharts axis pointers of the option.

import { onBeforeUnmount, shallowRef } from "vue";
import type { ECharts } from "./echarts";

export interface EuiPickState {
  html: string;
  /** Pointer position in the plot, pixels. */
  x: number;
  y: number;
  /** Place the read-out left of (above) the pointer near the right (bottom) edge. */
  flipX: boolean;
  flipY: boolean;
}

export interface EuiPickerOptions {
  /** Number of plot areas of the chart (stacked plots share the x axis). */
  grids?: () => number;
  /**
   * Read-out for parts of the chart outside the plot areas, for a pointer at
   * `y` pixels and `x` in axis units; null where there is none.
   */
  outside?: (x: number, y: number) => string | null;
}

export function usePicker(readout: (x: number) => string, enabled: () => boolean, options: EuiPickerOptions = {}) {
  const pick = shallowRef<EuiPickState | null>(null);
  let chart: ECharts | null = null;

  function htmlAt(instance: ECharts, point: [number, number]): string {
    const count = options.grids?.() ?? 1;
    const inside = Array.from({ length: count }, (_, index) => index).find((index) =>
      instance.containPixel({ gridIndex: index }, point),
    );
    if (inside === undefined && !options.outside) return "";
    const [x] = instance.convertFromPixel({ gridIndex: inside ?? 0 }, point) as number[];
    if (x === undefined) return "";
    return inside === undefined ? (options.outside!(x, point[1]) ?? "") : readout(x);
  }

  function move(event: { offsetX: number; offsetY: number }) {
    if (!chart || !enabled()) return;
    const html = htmlAt(chart, [event.offsetX, event.offsetY]);
    pick.value = html
      ? {
          html,
          x: event.offsetX,
          y: event.offsetY,
          flipX: event.offsetX > chart.getWidth() / 2,
          flipY: event.offsetY > chart.getHeight() / 2,
        }
      : null;
  }

  function hide() {
    pick.value = null;
  }

  function attach(instance: ECharts) {
    chart = instance;
    const zr = instance.getZr();
    zr.on("mousemove", move);
    zr.on("globalout", hide);
  }

  onBeforeUnmount(() => {
    chart?.getZr()?.off("mousemove", move);
    chart?.getZr()?.off("globalout", hide);
    chart = null;
  });

  return { pick, attach, hide };
}

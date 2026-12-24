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

/** `grids`: number of plot areas of the chart (stacked plots share the x axis). */
export function usePicker(readout: (x: number) => string, enabled: () => boolean, grids: () => number = () => 1) {
  const pick = shallowRef<EuiPickState | null>(null);
  let chart: ECharts | null = null;

  function move(event: { offsetX: number; offsetY: number }) {
    if (!chart || !enabled()) return;
    const point = [event.offsetX, event.offsetY];
    const instance = chart;
    const gridIndex = Array.from({ length: grids() }, (_, index) => index).find((index) =>
      instance.containPixel({ gridIndex: index }, point),
    );
    if (gridIndex === undefined) {
      pick.value = null;
      return;
    }
    const [x] = chart.convertFromPixel({ gridIndex }, point) as number[];
    const html = x === undefined ? "" : readout(x);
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

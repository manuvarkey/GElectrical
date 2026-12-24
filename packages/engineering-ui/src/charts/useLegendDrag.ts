// SPDX-License-Identifier: MIT
// Dragging the inside legend of a chart to another place.

import { ref, type Ref } from "vue";
import type { ECharts } from "./echarts";
import type { EuiLegendPosition } from "./types";

/** The parts of the ECharts legend view that dragging uses (not public API; checked at run time). */
interface LegendGroup {
  x: number;
  y: number;
  draggable?: boolean;
  getBoundingRect(): { x: number; y: number; width: number; height: number };
  on(event: "dragstart" | "dragend", handler: () => void): void;
}
/** The legend's background panel (ECharts draws it silent, so only the item rows took the pointer). */
interface LegendBackground {
  silent?: boolean;
  cursor?: string;
}
interface LegendView {
  group?: LegendGroup;
  _backgroundEl?: LegendBackground;
}
interface ChartInternals {
  getModel?: () => { getComponent?: (type: string) => unknown } | undefined;
  getViewOfComponentModel?: (model: unknown) => LegendView | undefined;
}

function legendView(chart: ECharts): { group: LegendGroup; background?: LegendBackground } | null {
  try {
    const internals = chart as unknown as ChartInternals;
    const model = internals.getModel?.()?.getComponent?.("legend");
    const view = model ? internals.getViewOfComponentModel?.(model) : undefined;
    const group = view?.group;
    if (!group || typeof group.getBoundingRect !== "function" || typeof group.on !== "function") return null;
    return { group, background: view._backgroundEl };
  } catch {
    return null;
  }
}

/** Percent position of a legend box of `size` with its top left corner at `corner`, kept inside the chart. */
export function legendPositionAt(
  corner: { x: number; y: number },
  size: { width: number; height: number },
  chart: { width: number; height: number },
): EuiLegendPosition | null {
  if (!(chart.width > 0 && chart.height > 0)) return null;
  const x = Math.min(Math.max(0, corner.x), Math.max(0, chart.width - size.width));
  const y = Math.min(Math.max(0, corner.y), Math.max(0, chart.height - size.height));
  const round = (value: number) => Math.round(value * 100) / 100;
  return { left: round((x / chart.width) * 100), top: round((y / chart.height) * 100) };
}

/**
 * The legend follows the pointer while dragged from any part of its panel (ECharts moves the legend
 * group; the inside zoom does not pan over draggable elements, and a click
 * after a drag does not toggle a series). On release `position` takes the
 * place, which the option builders pass to the legend, so it stays there
 * through redraws, resizing and export. `reset` returns it to the top right.
 */
export function useLegendDrag(): {
  position: Ref<EuiLegendPosition | null>;
  attach: (chart: ECharts) => void;
  reset: () => void;
} {
  const position = ref<EuiLegendPosition | null>(null);
  const prepared = new WeakSet<object>();

  function prepare(chart: ECharts) {
    const view = legendView(chart);
    if (!view) return;
    const { group, background } = view;
    group.draggable = true;
    // The whole panel, gaps and margins included, starts a drag (redrawn with each render)
    if (background) {
      background.silent = false;
      background.cursor = "move";
    }
    if (prepared.has(group)) return;
    prepared.add(group);
    // A press without a move also ends a drag. Placing the legend then would
    // redraw it before the click arrives, and the click on an entry is lost.
    let from = { x: group.x, y: group.y };
    group.on("dragstart", () => {
      from = { x: group.x, y: group.y };
    });
    group.on("dragend", () => {
      if (group.x === from.x && group.y === from.y) return;
      const rect = group.getBoundingRect();
      const next = legendPositionAt({ x: group.x + rect.x, y: group.y + rect.y }, rect, {
        width: chart.getWidth(),
        height: chart.getHeight(),
      });
      if (next) position.value = next;
    });
  }

  function attach(chart: ECharts) {
    prepare(chart);
    chart.on("finished", () => prepare(chart));
  }

  function reset() {
    position.value = null;
  }

  return { position, attach, reset };
}

// SPDX-License-Identifier: MIT
// Clicks on legend entries. The host component keeps the hidden items, so the
// plot, the read-out and any list outside the chart always agree.

import type { ECharts } from "./echarts";

/** Calls `toggle` with the name of a clicked entry and whether it is shown now. */
export function onLegendToggle(chart: ECharts, toggle: (name: string, shown: boolean) => void): void {
  chart.on("legendselectchanged", (event) => {
    const { name, selected } = event as { name: string; selected: Record<string, boolean> };
    toggle(name, selected[name] !== false);
  });
}

/** `hidden` with `ids` added or taken out. */
export function withHidden(hidden: readonly string[], ids: string[], shown: boolean): string[] {
  const rest = hidden.filter((id) => !ids.includes(id));
  return shown ? rest : [...rest, ...ids];
}

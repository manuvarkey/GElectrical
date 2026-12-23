// SPDX-License-Identifier: GPL-3.0-or-later
// Colours of the results overlay (ADR 0067). The values, limits, states, their
// words and signs, and the places of the badges come from the backend
// (`analysis.overlay`), as the report uses them too (ADR 0071).
import type { ResultQuantity, ResultState, ResultValue } from "./services/types";

const STATE_COLORS: Record<ResultState, string> = {
  over: "var(--eui-danger)",
  near: "var(--eui-warning)",
  ok: "var(--eui-success)",
  unknown: "var(--eui-icon)",
};
export const STATE_ORDER: ResultState[] = ["over", "near", "unknown", "ok"];

/** One hue from light to dark, lowest band first (share of the hue in the drawing background). */
const BAND_SHARES = [30, 48, 65, 82, 100];
export function bandColor(band: number): string {
  return `color-mix(in srgb, var(--eui-chart-1) ${BAND_SHARES[band] ?? 100}%, var(--eui-schematic-background))`;
}

export function stateColor(state: ResultState): string {
  return STATE_COLORS[state];
}

export function valueColor(value: ResultValue): string {
  return value.state ? STATE_COLORS[value.state] : bandColor(value.band ?? 0);
}

export function valueSign(quantity: ResultQuantity, value: ResultValue): string | null {
  return value.state ? quantity.states[value.state].sign : null;
}

/** Quantities by group, in the order of the backend. */
export function quantityGroups(quantities: ResultQuantity[]): { name: string; items: ResultQuantity[] }[] {
  const groups: { name: string; items: ResultQuantity[] }[] = [];
  for (const item of quantities) {
    const group = groups.find((entry) => entry.name === item.group);
    if (group) group.items.push(item);
    else groups.push({ name: item.group, items: [item] });
  }
  return groups;
}

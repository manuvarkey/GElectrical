// SPDX-License-Identifier: GPL-3.0-or-later
// Display of the results overlay (ADR 0067): colour and sign of each state
// and the steps of values without a limit. The values, limits and states come
// from the backend (`analysis.overlay`); nothing is judged here.
import type { ResultQuantity, ResultState, ResultValue } from "./services/types";

export interface ResultStyle {
  color: string;
  label: string;
  /** Sign of the state in a 10 x 10 box, so the states differ without colour too. */
  sign: string;
}

const STATES: Record<ResultState, ResultStyle> = {
  over: { color: "var(--eui-danger)", label: "Over the limit", sign: "M2 2 L8 8 M8 2 L2 8" },
  near: { color: "var(--eui-warning)", label: "Above 80 % of the limit", sign: "M5 1 V6 M5 8.4 V9" },
  ok: { color: "var(--eui-success)", label: "Within the limit", sign: "M1.5 5.5 L4 8 L8.5 2" },
  unknown: { color: "var(--eui-icon)", label: "No value", sign: "M2 5 H8" },
};
/** States of results that are not a number against a limit. */
const LABELS: Record<string, Partial<Record<ResultState, string>>> = {
  selectivity: { over: "Not selective", near: "Partly selective", ok: "Selective", unknown: "Not determined" },
  rules: { over: "Failed", near: "Warning", ok: "Passed", unknown: "Information" },
};
export const STATE_ORDER: ResultState[] = ["over", "near", "unknown", "ok"];

/** One hue from light to dark, lowest band first (share of the hue in the drawing background). */
const BAND_SHARES = [30, 48, 65, 82, 100];
export function bandColor(band: number): string {
  return `color-mix(in srgb, var(--eui-chart-1) ${BAND_SHARES[band] ?? 100}%, var(--eui-schematic-background))`;
}

export function stateStyle(quantity: ResultQuantity, state: ResultState): ResultStyle {
  const kind = quantity.id.startsWith("rules") ? "rules" : quantity.id;
  return { ...STATES[state], label: LABELS[kind]?.[state] ?? STATES[state].label };
}

export function valueColor(value: ResultValue): string {
  return value.state ? STATES[value.state].color : bandColor(value.band ?? 0);
}

export function valueSign(value: ResultValue): string | null {
  return value.state ? STATES[value.state].sign : null;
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

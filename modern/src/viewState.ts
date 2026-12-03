// SPDX-License-Identifier: GPL-3.0-or-later
// Window view state kept with the program settings (settings.set_view):
// panel widths and dialog sizes. Read once with the settings; changes are
// saved after a short pause so dragging a splitter writes once.
import { shallowRef } from "vue";
import type { ViewValue } from "./services/types";

type Save = (values: Record<string, ViewValue | null>) => Promise<unknown>;

const state = shallowRef<Record<string, ViewValue>>({});
let save: Save | null = null;
let pending: Record<string, ViewValue | null> = {};
let timer: ReturnType<typeof setTimeout> | undefined;
const SAVE_DELAY = 600;

/** Sets the stored view state (from settings.get) and the saving call. */
export function initViewState(view: Record<string, ViewValue> | undefined, saver: Save) {
  state.value = { ...(view ?? {}) };
  save = saver;
}

/** A stored size, or `fallback`. */
export function viewSize(key: string, fallback: number): number {
  const value = state.value[key];
  return typeof value === "number" ? value : fallback;
}

/** A stored [width, height], or `fallback`. */
export function viewBox(key: string, fallback: [number, number]): [number, number] {
  const value = state.value[key];
  return Array.isArray(value) && value.length === 2 ? [value[0]!, value[1]!] : fallback;
}

/** Stores a value and saves it after a pause (unchanged values are skipped). */
export function setView(key: string, value: ViewValue) {
  const rounded = Array.isArray(value) ? value.map(Math.round) : Math.round(value);
  if (JSON.stringify(state.value[key]) === JSON.stringify(rounded)) return;
  state.value = { ...state.value, [key]: rounded };
  pending[key] = rounded;
  clearTimeout(timer);
  timer = setTimeout(flushView, SAVE_DELAY);
}

/** Saves pending changes now. */
export function flushView() {
  clearTimeout(timer);
  const values = pending;
  pending = {};
  if (save && Object.keys(values).length) void save(values).catch(() => undefined);
}

// SPDX-License-Identifier: MIT
// SVG replacements for the Material icon names that Quasar components use
// internally (select dropdown arrow, tab scroll arrows, clear buttons, ...).
// EngineeringUI loads no icon font, so without a map these names would show
// as text. Set it once: `$q.iconMapFn = euiQuasarIconMapFn` (see bindQuasarIcons).

const DOWN = "M7 10l5 5 5-5z";
const UP = "M7 14l5-5 5 5z";
const LEFT = "M14.6 6 16 7.4 11.4 12 16 16.6 14.6 18l-6-6z";
const RIGHT = "M9.4 6 8 7.4 12.6 12 8 16.6 9.4 18l6-6z";
const CHEVRON_DOWN = "M7.4 8 6 9.4l6 6 6-6L16.6 8 12 12.6z";
const CHEVRON_UP = "M7.4 16 6 14.6l6-6 6 6-1.4 1.4-4.6-4.6z";
const CROSS = "M6.4 5 5 6.4 10.6 12 5 17.6 6.4 19 12 13.4 17.6 19 19 17.6 13.4 12 19 6.4 17.6 5 12 10.6z";
const CHECK = "M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z";

const PATHS: Record<string, string> = {
  arrow_drop_down: DOWN,
  arrow_drop_up: UP,
  chevron_left: LEFT,
  chevron_right: RIGHT,
  keyboard_arrow_left: LEFT,
  keyboard_arrow_right: RIGHT,
  keyboard_arrow_down: CHEVRON_DOWN,
  keyboard_arrow_up: CHEVRON_UP,
  expand_more: CHEVRON_DOWN,
  expand_less: CHEVRON_UP,
  close: CROSS,
  cancel: CROSS,
  clear: CROSS,
  check: CHECK,
};

/** Quasar `iconMapFn`: SVG paths for the Material names used inside Quasar components. */
export function euiQuasarIconMapFn(name: string): { icon: string } | undefined {
  const path = PATHS[name];
  return path ? { icon: `${path}|0 0 24 24` } : undefined;
}

/** Installs the icon map on the Quasar instance (`app.config.globalProperties.$q`). */
export function bindQuasarIcons(q: { iconMapFn: unknown }): void {
  q.iconMapFn = euiQuasarIconMapFn;
}

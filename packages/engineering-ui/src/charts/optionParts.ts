// SPDX-License-Identifier: MIT
// Option pieces shared by the chart option builders.

import { withAlpha } from "./theme";
import type { EuiChartTheme, EuiLegendPosition } from "./types";

/** Inside zoom without wheel behaviour (see `wheelNavigate`). */
export const INSIDE = {
  type: "inside",
  zoomOnMouseWheel: false,
  moveOnMouseWheel: false,
  moveOnMouseMove: true,
} as const;

/**
 * Legend drawn inside the plot area (top right) on a translucent panel, or
 * at `position` once the user has dragged it. Both corners are always set:
 * the chart merges options, and a null value clears the one not used.
 */
export function insideLegend(
  theme: EuiChartTheme,
  grid: { top: number; right: number; bottom: number },
  position?: EuiLegendPosition | null,
) {
  const textStyle = { color: theme.text, fontFamily: theme.fontFamily, fontSize: theme.fontSize };
  // ECharts treats a null side as unset (layout from the other side)
  const unset = null as unknown as number;
  const place = position
    ? { left: `${position.left}%`, top: `${position.top}%`, right: unset }
    : { left: unset, top: grid.top + 8, right: grid.right + 8 };
  return {
    show: true,
    // Above every curve
    z: 10,
    type: "scroll" as const,
    orient: "vertical" as const,
    ...place,
    bottom: grid.bottom + 8,
    align: "left" as const,
    itemWidth: 18,
    itemHeight: 10,
    itemGap: 6,
    padding: [6, 8],
    backgroundColor: withAlpha(theme.panel, 0.88),
    borderColor: theme.border,
    borderWidth: 1,
    borderRadius: 3,
    // Long names are cut; the legend tooltip shows them in full
    textStyle: { ...textStyle, width: 200, overflow: "truncate" as const },
    tooltip: { show: true },
    inactiveColor: theme.border,
    pageIconColor: theme.text,
    pageIconInactiveColor: theme.border,
    pageTextStyle: textStyle,
  };
}

/** `selected` map of a legend: an entry is off when all of its items are hidden. */
export function legendState<T extends { label: string }>(
  items: T[],
  hidden: (item: T) => boolean,
): Record<string, boolean> {
  const state: Record<string, boolean> = {};
  for (const item of items) state[item.label] = (state[item.label] ?? false) || !hidden(item);
  return state;
}

/** Axis pointer label of the point picker. */
export function pickerLabel(theme: EuiChartTheme, formatter: (value: number) => string) {
  return {
    show: true,
    formatter: (params: { value: unknown }) => formatter(Number(params.value)),
    backgroundColor: theme.text,
    color: theme.panel,
    fontFamily: theme.fontFamily,
    fontSize: theme.fontSize,
    padding: [3, 5],
  };
}

/** Estimated text advance per character (em) for wrapping estimates. */
const CHAR_WIDTH = 0.55;

/**
 * Chart title: explicit line breaks (newlines, or a literal `\n` as typed in
 * single-line fields) are kept; with a chart `width` long lines wrap. Returns
 * the title option and the height it takes (for the grid top margin).
 */
export function chartTitle(title: string | undefined, theme: EuiChartTheme, width?: number) {
  const text = (title ?? "").replace(/\\n/g, "\n").trim();
  const fontSize = theme.fontSize + 1;
  const lineHeight = Math.round(fontSize * 1.3);
  const available = width && width > 80 ? width - 32 : undefined;
  const lines = text
    ? text.split("\n").reduce((count, line) => {
        const advance = line.length * fontSize * CHAR_WIDTH;
        return count + (available ? Math.max(1, Math.ceil(advance / available)) : 1);
      }, 0)
    : 0;
  return {
    option: {
      show: !!text,
      text,
      left: "center",
      top: 0,
      textStyle: {
        color: theme.text,
        fontFamily: theme.fontFamily,
        fontSize,
        lineHeight,
        ...(available ? { width: available, overflow: "break" as const } : {}),
      },
    },
    height: lines * lineHeight,
  };
}

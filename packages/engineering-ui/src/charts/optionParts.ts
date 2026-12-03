// SPDX-License-Identifier: MIT
// Option pieces shared by the chart option builders.

import { withAlpha } from "./theme";
import type { EuiChartTheme } from "./types";

/** Inside zoom without wheel behaviour (see `wheelNavigate`). */
export const INSIDE = {
  type: "inside",
  zoomOnMouseWheel: false,
  moveOnMouseWheel: false,
  moveOnMouseMove: true,
} as const;

/** Legend drawn inside the plot area (top right) on a translucent panel. */
export function insideLegend(theme: EuiChartTheme, grid: { top: number; right: number; bottom: number }) {
  const textStyle = { color: theme.text, fontFamily: theme.fontFamily, fontSize: theme.fontSize };
  return {
    show: true,
    type: "scroll" as const,
    orient: "vertical" as const,
    right: grid.right + 8,
    top: grid.top + 8,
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

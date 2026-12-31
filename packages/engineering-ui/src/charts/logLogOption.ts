// SPDX-License-Identifier: MIT
// ECharts option of a log-log plot (for example a time-current protection
// coordination plot): hatched polygon bands, curves and marker lines.
//
// The axes are value axes of log10(value), not ECharts log axes: dataZoom
// windows (percent, drag, sliders) are linear in the axis value, which on a
// log axis jumps to the top decade when zooming. In log10 space they zoom
// and pan evenly; labels, tooltips and slider labels show 10^v.

import type { EuiChartOption } from "./echarts";
import { axisCaption } from "./format";
import { badgeMargin, badges, panelSeries, type MarkContext } from "./logLogMarks";
import { decadeSpan, logAxis, logPoints, logValueText } from "./logScale";
import { chartTitle, INSIDE, insideLegend, legendState, pickerLabel } from "./optionParts";

export { INSIDE };
export { MINOR_GRID_ID } from "./logLogMarks";
export * from "./logScale";
import { rangeAt, readoutHeader, readoutLine, valueAt } from "./pick";
import type { EuiChartTheme, EuiLegendPosition, EuiLogLogData } from "./types";

export interface EuiLogLogOptions {
  /** Id of the highlighted band or curve. */
  selected?: string | null;
  /** Grid lines at 2…9 × each decade. */
  minorGrid?: boolean;
  /** Legend inside the plot area, at the top right. */
  legend?: boolean;
  /** Legend position after dragging (default top right). */
  legendPosition?: EuiLegendPosition | null;
  /** Inside zoom (drag panning, wheel zoom; there are no slider bars); off for export. */
  zoom?: boolean;
  /**
   * Point picker (default on): a crosshair with the pointer current and time
   * on the axes and a read-out of each curve (and band range) at the pointer
   * current, between data points.
   */
  picker?: boolean;
  /** Ids of items that are not drawn; their legend entries stay. */
  hidden?: readonly string[];
  /** Hatching of bands (decal pattern). */
  hatch?: boolean;
  /** Small inline plot: no title and narrow margins (combine with `zoom` and `legend` off). */
  compact?: boolean;
  /** Chart width in pixels: long titles wrap to it (exports). */
  width?: number;
}

/** Colour of each band and curve: the palette in order; reference lines are neutral. */
function itemColours(data: EuiLogLogData, theme: EuiChartTheme): Map<string, string> {
  return new Map(
    [...data.bands, ...data.series].map((item, index) => [
      item.id,
      "role" in item && item.role === "reference" ? theme.textMuted : theme.palette[index % theme.palette.length]!,
    ]),
  );
}

/**
 * Point picker read-out (HTML) at the log10 current `lx`: the pointer
 * current, each curve's time and each band's time range there, between data
 * points. Colours follow the option of `buildLogLogOption`.
 */
export function logLogReadout(
  data: EuiLogLogData,
  theme: EuiChartTheme,
  lx: number,
  hidden: readonly string[] = [],
): string {
  if (!Number.isFinite(lx)) return "";
  const colours = itemColours(data, theme);
  const shown = (item: { id: string }) => !hidden.includes(item.id);
  const xUnit = data.x.unit;
  const yUnit = data.y.unit;
  const lines = [
    // Between separate points there is no value
    ...data.series
      .filter((item) => shown(item) && !item.symbols)
      .map((curve) => {
        const ly = valueAt(logPoints(curve.points), lx);
        return ly === null ? "" : readoutLine(colours.get(curve.id)!, curve.label, logValueText(ly, yUnit));
      }),
    ...data.bands.filter(shown).map((band) => {
      const range = rangeAt(logPoints(band.points), lx);
      if (!range) return "";
      const [low, high] = range;
      const text =
        Math.abs(high - low) < 1e-9
          ? logValueText(low, yUnit)
          : `${logValueText(low, yUnit)} – ${logValueText(high, yUnit)}`;
      return readoutLine(colours.get(band.id)!, band.label, text);
    }),
  ];
  return readoutHeader(axisCaption(data.x.label, ""), logValueText(lx, xUnit)) + lines.join("");
}

/** Builds the ECharts option; pure, so it also serves SVG export and tests. */
export function buildLogLogOption(
  data: EuiLogLogData,
  theme: EuiChartTheme,
  options: EuiLogLogOptions = {},
): EuiChartOption {
  const {
    selected = null,
    minorGrid = true,
    legend = true,
    zoom = true,
    hatch = true,
    compact = false,
    picker = true,
    hidden = [],
    width,
  } = options;
  const title = compact ? undefined : data.title;
  const heading = chartTitle(title, theme, width);
  const colours = itemColours(data, theme);
  const textStyle = { color: theme.text, fontFamily: theme.fontFamily, fontSize: theme.fontSize };
  const xUnit = data.x.unit;
  const yUnit = data.y.unit;
  const isHidden = (item: { id: string }) => hidden.includes(item.id);
  const context: MarkContext = {
    theme,
    x: data.x.range,
    fineX: data.x.fineLabels,
    colour: (item) => colours.get(item.id) ?? theme.textMuted,
    name: (item) => item.label,
    hidden: isHidden,
    selected,
    hatch,
    minorGrid,
    emphasis: true,
  };

  const legendItems = [...data.bands, ...data.series, ...(data.levels ?? []), ...data.markers];
  const legendNames = legendItems.map((item) => item.label);
  const left = compact ? 58 : badgeMargin([data], theme, 64);
  const grid = {
    left,
    right: compact ? 10 : 16,
    top: heading.height ? 11 + heading.height : compact ? 8 : 12,
    bottom: compact ? 38 : 44,
    containLabel: false,
  };
  return {
    animation: false,
    backgroundColor: "transparent",
    textStyle,
    aria: {
      enabled: true,
      label: {
        description:
          `${data.title ?? "Log-log plot"}: ${data.bands.length} bands, ${data.series.length} curves, ` +
          `${data.markers.length} markers. ${axisCaption(data.x.label, xUnit)} against ${axisCaption(data.y.label, yUnit)}.`,
      },
    },
    title: heading.option,
    grid,
    xAxis: {
      ...logAxis(data.x, theme, "x"),
      axisPointer: { show: picker, snap: false, label: pickerLabel(theme, (v) => logValueText(v, xUnit)) },
    },
    yAxis: {
      ...logAxis(data.y, theme, "y"),
      // At the left edge, clear of the badges
      ...(compact ? {} : { nameGap: left - theme.fontSize - 6 }),
      axisPointer: { show: picker, snap: false, label: pickerLabel(theme, (v) => logValueText(v, yUnit)) },
    },
    axisPointer: { lineStyle: { color: theme.axis, type: "dashed" as const } },
    legend:
      legend && legendNames.length
        ? {
            ...insideLegend(theme, grid, options.legendPosition),
            data: legendNames,
            selected: legendState(legendItems, isHidden),
          }
        : { show: false },
    // The point picker read-out is drawn by the component (logLogReadout)
    tooltip: { show: false },
    dataZoom: zoom
      ? [
          // Drag pans; the wheel is handled by the component (wheelNavigate)
          { ...INSIDE, xAxisIndex: 0, filterMode: "none", minSpan: decadeSpan(data.x.range) },
          { ...INSIDE, yAxisIndex: 0, filterMode: "none", minSpan: decadeSpan(data.y.range) },
        ]
      : undefined,
    series: [...panelSeries(data, context), ...(compact ? [] : badges(data, context))],
  } as EuiChartOption;
}

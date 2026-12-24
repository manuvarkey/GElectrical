// SPDX-License-Identifier: MIT
// ECharts options of linear charts: the curve editor and result series.

import type { EuiChartOption } from "./echarts";
import { axisCaption, formatEngineering } from "./format";
import { chartTitle, INSIDE, insideLegend, legendState, pickerLabel } from "./optionParts";
import { readoutHeader, readoutLine, valueAt } from "./pick";
import { withAlpha } from "./theme";
import type { EuiAxisSpec, EuiChartTheme, EuiLegendPosition, EuiPoint, EuiSeries } from "./types";

function valueAxis(spec: EuiAxisSpec, theme: EuiChartTheme, position: "x" | "y", interval?: number) {
  return {
    type: "value" as const,
    min: spec.range[0],
    max: spec.range[1],
    interval,
    name: axisCaption(spec.label, spec.unit),
    nameLocation: "middle" as const,
    nameGap: position === "x" ? 24 : 40,
    nameTextStyle: { color: theme.text, fontFamily: theme.fontFamily, fontSize: theme.fontSize },
    axisLine: { show: true, onZero: false, lineStyle: { color: theme.axis } },
    axisTick: { show: true, lineStyle: { color: theme.axis } },
    axisLabel: {
      color: theme.textMuted,
      fontFamily: theme.fontFamily,
      fontSize: theme.fontSize,
      hideOverlap: true,
      formatter: (value: number) => formatEngineering(value),
    },
    splitLine: { show: true, lineStyle: { color: theme.grid } },
  };
}

export interface EuiCurveEditorOptions {
  label: string;
  x: EuiAxisSpec;
  y: EuiAxisSpec;
  xStep?: number;
  /** Index of the selected point, or -1. */
  selected?: number;
  /** Reference curves drawn behind the edited one. */
  references?: EuiSeries[];
  readonly?: boolean;
}

export const EDITED_SERIES_ID = "__eui_edited";

export function buildCurveEditorOption(
  points: EuiPoint[],
  theme: EuiChartTheme,
  options: EuiCurveEditorOptions,
): EuiChartOption {
  const textStyle = { color: theme.text, fontFamily: theme.fontFamily, fontSize: theme.fontSize };
  const colour = theme.palette[0]!;
  const selected = options.selected ?? -1;
  const xInterval =
    options.xStep && (options.x.range[1] - options.x.range[0]) / options.xStep <= 48 ? options.xStep : undefined;
  return {
    animation: false,
    backgroundColor: "transparent",
    textStyle,
    aria: {
      enabled: true,
      label: { description: `${options.label}: ${points.length} points.` },
    },
    grid: { left: 56, right: 16, top: 16, bottom: 44 },
    xAxis: valueAxis(options.x, theme, "x", xInterval),
    yAxis: valueAxis(options.y, theme, "y"),
    tooltip: {
      trigger: "item",
      backgroundColor: theme.panel,
      borderColor: theme.border,
      textStyle,
      confine: true,
      formatter: (params: unknown) => {
        const p = params as { seriesName?: string; value?: EuiPoint };
        return p.value
          ? `${p.seriesName ?? ""}<br/>${formatEngineering(p.value[0], options.x.unit)}, ${formatEngineering(p.value[1], options.y.unit)}`
          : (p.seriesName ?? "");
      },
    },
    series: [
      ...(options.references ?? []).map((reference, index) => ({
        type: "line" as const,
        id: `ref.${reference.id}`,
        name: reference.label,
        data: reference.points,
        showSymbol: false,
        silent: true,
        z: 1,
        lineStyle: { color: theme.palette[(index + 1) % theme.palette.length], width: 1.5, type: "dashed" as const },
      })),
      {
        type: "line" as const,
        id: EDITED_SERIES_ID,
        name: options.label,
        data: points.map((point, index) =>
          index === selected
            ? {
                value: point,
                symbolSize: 13,
                itemStyle: { color: theme.accent, borderColor: theme.focus, borderWidth: 2 },
              }
            : { value: point },
        ),
        symbol: "circle",
        symbolSize: options.readonly ? 6 : 9,
        showAllSymbol: true,
        z: 3,
        color: colour,
        lineStyle: { color: colour, width: 2 },
        itemStyle: { color: colour, borderColor: theme.panel, borderWidth: 1 },
        areaStyle: { color: withAlpha(colour, 0.08) },
        emphasis: { scale: 1.3 },
      },
    ],
  } as EuiChartOption;
}

export interface EuiSeriesChartOptions {
  title?: string;
  x: EuiAxisSpec;
  y: EuiAxisSpec;
  /** Step lines (values held until the next point). */
  step?: boolean;
  /** Drag panning and wheel zoom (inside zoom; there are no slider bars). */
  zoom?: boolean;
  /** Ids of series that are not drawn; their legend entries stay. */
  hidden?: readonly string[];
  /** Small inline chart: no title or legend and narrow margins. */
  compact?: boolean;
  /** Legend inside the plot area, at the top right (default on unless compact). */
  legend?: boolean;
  /** Legend position after dragging (default top right). */
  legendPosition?: EuiLegendPosition | null;
  /**
   * Point picker (default on): a crosshair with the pointer position on both
   * axes and a read-out of every series at the pointer, between data points.
   */
  picker?: boolean;
  /** Points per series above which sampling and progressive rendering start. */
  largeThreshold?: number;
  /** Chart width in pixels: long titles wrap to it (exports). */
  width?: number;
}

/**
 * Point picker read-out (HTML) at `x`: the pointer position and the value of
 * each series there, between data points.
 */
export function seriesReadout(
  series: EuiSeries[],
  theme: EuiChartTheme,
  options: Pick<EuiSeriesChartOptions, "x" | "y" | "step" | "hidden">,
  x: number,
): string {
  if (!Number.isFinite(x)) return "";
  const lines = series.map((item, index) => {
    if (options.hidden?.includes(item.id)) return "";
    const value = valueAt(item.points, x, options.step ?? false);
    return value === null
      ? ""
      : readoutLine(theme.palette[index % theme.palette.length]!, item.label, formatEngineering(value, options.y.unit));
  });
  return readoutHeader(axisCaption(options.x.label, ""), formatEngineering(x, options.x.unit)) + lines.join("");
}

/** Result time series; large series use LTTB sampling and progressive rendering. */
export function buildSeriesOption(
  series: EuiSeries[],
  theme: EuiChartTheme,
  options: EuiSeriesChartOptions,
): EuiChartOption {
  const textStyle = { color: theme.text, fontFamily: theme.fontFamily, fontSize: theme.fontSize };
  const threshold = options.largeThreshold ?? 2000;
  const zoom = options.zoom ?? true;
  const compact = options.compact ?? false;
  const legend = (options.legend ?? !compact) && series.length > 0;
  const picker = options.picker ?? true;
  const step = options.step ?? false;
  const title = compact ? undefined : options.title;
  const heading = chartTitle(title, theme, options.width);
  const total = series.reduce((sum, item) => sum + item.points.length, 0);
  const grid = compact
    ? { left: 52, right: 10, top: 10, bottom: 36 }
    : { left: 60, right: 16, top: heading.height ? 14 + heading.height : 14, bottom: 40 };
  return {
    animation: false,
    backgroundColor: "transparent",
    textStyle,
    aria: {
      enabled: true,
      label: {
        description: `${options.title ?? "Series chart"}: ${series.length} series, ${total} points. ${axisCaption(options.x.label, options.x.unit)} against ${axisCaption(options.y.label, options.y.unit)}.`,
      },
    },
    title: heading.option,
    grid,
    legend: legend
      ? {
          ...insideLegend(theme, grid, options.legendPosition),
          selected: legendState(series, (item) => options.hidden?.includes(item.id) ?? false),
        }
      : { show: false },
    color: theme.palette,
    xAxis: {
      ...valueAxis(options.x, theme, "x"),
      axisPointer: {
        show: picker,
        snap: false,
        label: pickerLabel(theme, (v) => formatEngineering(v, options.x.unit)),
      },
    },
    yAxis: {
      ...valueAxis(options.y, theme, "y"),
      scale: true,
      axisPointer: {
        show: picker,
        snap: false,
        label: pickerLabel(theme, (v) => formatEngineering(v, options.y.unit)),
      },
    },
    axisPointer: { lineStyle: { color: theme.axis, type: "dashed" as const } },
    // The point picker read-out is drawn by the component (seriesReadout)
    tooltip: { show: false },
    dataZoom: zoom
      ? [
          // Drag pans; the wheel is handled by the component (wheelNavigate)
          { ...INSIDE, xAxisIndex: 0, filterMode: "none" },
        ]
      : undefined,
    series: series.map((item) => {
      const large = item.points.length > threshold;
      return {
        type: "line" as const,
        id: item.id,
        name: item.label,
        data: item.points,
        step: step ? ("end" as const) : false,
        showSymbol: !large && item.points.length <= 96,
        symbolSize: 5,
        sampling: large ? ("lttb" as const) : undefined,
        progressive: large ? 4000 : undefined,
        progressiveThreshold: large ? threshold : undefined,
        lineStyle: { width: large ? 1 : 2 },
        emphasis: { disabled: large },
      };
    }),
  } as EuiChartOption;
}

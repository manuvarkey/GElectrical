// SPDX-License-Identifier: MIT
// ECharts options of linear charts: the curve editor and result series.

import type { EuiChartOption } from "./echarts";
import { axisCaption, formatEngineering } from "./format";
import { INSIDE } from "./logLogOption";
import { withAlpha } from "./theme";
import type { EuiAxisSpec, EuiChartTheme, EuiPoint, EuiSeries } from "./types";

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
  zoom?: boolean;
  /** Small inline chart: no title or legend and narrow margins (combine with `zoom` off). */
  compact?: boolean;
  /** Points per series above which sampling and progressive rendering start. */
  largeThreshold?: number;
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
  const title = compact ? undefined : options.title;
  const total = series.reduce((sum, item) => sum + item.points.length, 0);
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
    title: title
      ? { text: title, left: "center", top: 0, textStyle: { ...textStyle, fontSize: theme.fontSize + 1 } }
      : undefined,
    grid: compact
      ? { left: 52, right: 10, top: 10, bottom: zoom ? 60 : 36 }
      : { left: 60, right: 16, top: title ? 52 : 32, bottom: zoom ? 64 : 40 },
    legend: compact
      ? undefined
      : {
          type: "scroll",
          top: title ? 22 : 2,
          textStyle,
          inactiveColor: theme.border,
          pageIconColor: theme.text,
        },
    color: theme.palette,
    xAxis: valueAxis(options.x, theme, "x"),
    yAxis: { ...valueAxis(options.y, theme, "y"), scale: true },
    tooltip: {
      trigger: "axis",
      backgroundColor: theme.panel,
      borderColor: theme.border,
      textStyle,
      confine: true,
      valueFormatter: (value: unknown) => (typeof value === "number" ? formatEngineering(value, options.y.unit) : ""),
    },
    dataZoom: zoom
      ? [
          // Drag pans; the wheel is handled by the component (wheelNavigate)
          { ...INSIDE, xAxisIndex: 0, filterMode: "filter" },
          {
            type: "slider",
            xAxisIndex: 0,
            height: 14,
            bottom: 8,
            textStyle,
            borderColor: theme.border,
            fillerColor: withAlpha(theme.accent, 0.2),
            handleStyle: { color: theme.panel, borderColor: theme.axis },
          },
        ]
      : undefined,
    series: series.map((item) => {
      const large = item.points.length > threshold;
      return {
        type: "line" as const,
        id: item.id,
        name: item.label,
        data: item.points,
        step: options.step ? ("end" as const) : false,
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

// SPDX-License-Identifier: MIT
// ECharts options of linear charts: the curve editor and result series.

import type { EuiChartOption } from "./echarts";
import { axisCaption, formatEngineering } from "./format";
import { chartTitle, INSIDE, insideLegend, legendState, pickerLabel } from "./optionParts";
import { readoutHeader, readoutLine, valueAt } from "./pick";
import { withAlpha } from "./theme";
import type { EuiAxisSpec, EuiChartTheme, EuiLegendPosition, EuiPoint, EuiSeries, EuiXMark, EuiXSpan } from "./types";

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
  /** Markers at the data points of short series (default on). */
  symbols?: boolean;
  /** Vertical lines at places of x. */
  marks?: readonly EuiXMark[];
  /** Shaded ranges of x. */
  spans?: readonly EuiXSpan[];
}

/**
 * Point picker read-out (HTML) at `x`: the pointer position and the value of
 * each series there, between data points.
 */
export function seriesReadout(
  series: EuiSeries[],
  theme: EuiChartTheme,
  options: Pick<EuiSeriesChartOptions, "x" | "y" | "step" | "hidden" | "marks" | "spans">,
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
  // Marks within 1 % of the axis of x, and spans that hold x, by name
  const near = (options.x.range[1] - options.x.range[0]) / 100;
  const places = [
    ...(options.spans ?? []).filter((span) => span.from <= x && x <= span.to),
    ...(options.marks ?? []).filter((mark) => Math.abs(mark.value - x) <= near),
  ].map((item) => item.label);
  const at = places.length ? readoutLine(theme.textMuted, [...new Set(places)].join(", "), "") : "";
  return readoutHeader(axisCaption(options.x.label, ""), formatEngineering(x, options.x.unit)) + lines.join("") + at;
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
    series: [
      ...series.map((item) => {
        const large = item.points.length > threshold;
        const reference = item.role === "reference";
        return {
          type: "line" as const,
          id: item.id,
          name: item.label,
          data: item.points,
          step: step ? ("end" as const) : false,
          showSymbol: !reference && (options.symbols ?? true) && !large && item.points.length <= 96,
          symbolSize: 5,
          sampling: large ? ("lttb" as const) : undefined,
          progressive: large ? 4000 : undefined,
          progressiveThreshold: large ? threshold : undefined,
          lineStyle: reference ? { width: 1, type: "dashed" as const } : { width: large ? 1 : 2 },
          emphasis: { disabled: large || reference },
        };
      }),
      ...placesSeries(options, theme),
    ],
  } as EuiChartOption;
}

/**
 * Marks and spans along x, carried by one series without data, so that they
 * are neither in the legend nor in the read-out. Each mark has its label
 * written along the top of its line, in its colour; labels that would overlap
 * are hidden (the read-out still names them). A span has thin dashed lines at
 * its two ends, so that spans side by side stay apart, and its label at the top.
 */
function placesSeries(options: EuiSeriesChartOptions, theme: EuiChartTheme) {
  const marks = options.marks ?? [];
  const spans = options.spans ?? [];
  if (!marks.length && !spans.length) return [];
  const edge = { color: theme.textMuted, width: 1, type: "dashed" as const, opacity: 0.6 };
  const edges = [...new Set(spans.flatMap((span) => [span.from, span.to]))].map((value) => ({
    xAxis: value,
    lineStyle: edge,
    label: { show: false },
  }));
  return [
    {
      type: "line" as const,
      id: "__places",
      data: [],
      silent: true,
      labelLayout: { hideOverlap: true },
      markLine: {
        silent: true,
        symbol: "none",
        animation: false,
        data: [
          ...edges,
          ...marks.map((mark) => {
            const color = mark.color ?? theme.textMuted;
            // Left of the line, but right of it near the start of the axis, where the axis would cut it
            const [low, high] = options.x.range;
            const nearStart = mark.value - low < 0.08 * (high - low);
            return {
              xAxis: mark.value,
              lineStyle: { color, width: 1, type: "solid" as const, opacity: 0.8 },
              label: {
                show: true,
                position: nearStart ? ("insideEndBottom" as const) : ("insideEndTop" as const),
                formatter: mark.label,
                color,
                fontFamily: theme.fontFamily,
                fontSize: theme.fontSize - 1,
                distance: 3,
              },
            };
          }),
        ],
      },
      markArea: {
        silent: true,
        animation: false,
        itemStyle: { color: theme.textMuted, opacity: 0.1 },
        label: { color: theme.textMuted, fontSize: theme.fontSize - 1, position: "insideTop" as const },
        data: spans.map((span) => [{ xAxis: span.from, name: span.label }, { xAxis: span.to }]),
      },
    },
  ];
}

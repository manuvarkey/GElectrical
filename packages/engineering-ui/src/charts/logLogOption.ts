// SPDX-License-Identifier: MIT
// ECharts option of a log-log plot (for example a time-current protection
// coordination plot): hatched polygon bands, curves and marker lines.

import type { CustomSeriesRenderItem } from "echarts/types/dist/option";
import type { EuiChartOption } from "./echarts";
import { axisCaption, formatEngineering, isDecade } from "./format";
import { withAlpha } from "./theme";
import type { EuiChartTheme, EuiLogLogData, EuiPoint, EuiRange } from "./types";

export interface EuiLogLogOptions {
  /** Id of the highlighted band or curve. */
  selected?: string | null;
  /** Grid lines at 2…9 × each decade. */
  minorGrid?: boolean;
  legend?: boolean;
  /** Inside zoom (wheel, drag) and sliders; off for export. */
  zoom?: boolean;
  /** Hatching of bands (decal pattern). */
  hatch?: boolean;
}

export const MINOR_GRID_ID = "__eui_minor_grid";
const LEGEND_WIDTH = 168;

/**
 * Smallest zoom window (percent) that still shows one decade: ECharts places
 * log-axis ticks only at decades, so a narrower window would have no labels.
 */
export function decadeSpan([min, max]: EuiRange): number {
  const decades = min > 0 && max > min ? Math.log10(max / min) : 1;
  return Math.min(100, 100 / Math.max(1, decades));
}

/** 2…9 × 10^n values strictly inside `range` (log axis minor grid). */
export function minorGridValues([min, max]: EuiRange): number[] {
  const values: number[] = [];
  if (!(min > 0 && max > min)) return values;
  for (let exponent = Math.floor(Math.log10(min)); exponent <= Math.ceil(Math.log10(max)); exponent++) {
    for (let mantissa = 2; mantissa <= 9; mantissa++) {
      const value = Number((mantissa * 10 ** exponent).toPrecision(12));
      if (value > min && value < max) values.push(value);
    }
  }
  return values;
}

function logAxis(spec: EuiLogLogData["x"], theme: EuiChartTheme, position: "x" | "y") {
  return {
    type: "log" as const,
    logBase: 10,
    min: spec.range[0],
    max: spec.range[1],
    name: axisCaption(spec.label, spec.unit),
    nameLocation: "middle" as const,
    nameGap: position === "x" ? 26 : 44,
    nameTextStyle: { color: theme.text, fontFamily: theme.fontFamily, fontSize: theme.fontSize },
    axisLine: { show: true, onZero: false, lineStyle: { color: theme.axis } },
    axisTick: { show: true, lineStyle: { color: theme.axis } },
    axisLabel: {
      color: theme.textMuted,
      fontFamily: theme.fontFamily,
      fontSize: theme.fontSize,
      hideOverlap: true,
      formatter: (value: number) => (isDecade(value) ? formatEngineering(value) : ""),
    },
    splitLine: { show: true, lineStyle: { color: theme.grid } },
    minorTick: { show: false },
  };
}

function bandRenderer(points: EuiPoint[], colour: string, selected: boolean, hatch: boolean): CustomSeriesRenderItem {
  return (_params, api) => ({
    type: "polygon",
    shape: { points: points.map((point) => api.coord(point)) },
    style: {
      fill: withAlpha(colour, selected ? 0.32 : 0.18),
      stroke: colour,
      lineWidth: selected ? 3 : 1.5,
      ...(hatch
        ? {
            decal: {
              symbol: "rect",
              symbolSize: 1,
              color: withAlpha(colour, 0.55),
              dashArrayX: [1, 0],
              dashArrayY: [1, 5],
              rotation: Math.PI / 4,
            },
          }
        : {}),
    },
  });
}

/** Builds the ECharts option; pure, so it also serves SVG export and tests. */
export function buildLogLogOption(
  data: EuiLogLogData,
  theme: EuiChartTheme,
  options: EuiLogLogOptions = {},
): EuiChartOption {
  const { selected = null, minorGrid = true, legend = true, zoom = true, hatch = true } = options;
  const colour = (index: number) => theme.palette[index % theme.palette.length]!;
  const textStyle = { color: theme.text, fontFamily: theme.fontFamily, fontSize: theme.fontSize };
  const xUnit = data.x.unit;
  const yUnit = data.y.unit;
  const pointText = ([x, y]: EuiPoint) => `${formatEngineering(x, xUnit)}, ${formatEngineering(y, yUnit)}`;
  let colourIndex = 0;

  const bands = data.bands.map((band) => {
    const isSelected = band.id === selected;
    return {
      type: "custom" as const,
      id: band.id,
      name: band.label,
      coordinateSystem: "cartesian2d" as const,
      clip: true,
      z: isSelected ? 4 : 2,
      data: band.points.length ? [band.points[0]!] : [],
      renderItem: bandRenderer(band.points, colour(colourIndex++), isSelected, hatch),
      tooltip: { formatter: () => band.label },
      itemStyle: { color: colour(colourIndex - 1) },
    };
  });

  const curves = data.series.map((curve) => {
    const isSelected = curve.id === selected;
    const lineColour = colour(colourIndex++);
    return {
      type: "line" as const,
      id: curve.id,
      name: curve.label,
      data: curve.points,
      showSymbol: false,
      clip: true,
      z: isSelected ? 5 : 3,
      color: lineColour,
      lineStyle: {
        color: lineColour,
        width: isSelected ? 3.5 : 2,
        type: curve.role === "starting" ? ("dotted" as const) : ("solid" as const),
      },
      emphasis: { focus: "none" as const, lineStyle: { width: 3.5 } },
      tooltip: {
        formatter: (params: unknown) => {
          const value = (params as { value?: EuiPoint }).value;
          return value ? `${curve.label}<br/>${pointText(value)}` : curve.label;
        },
      },
    };
  });

  const markers = data.markers.map((marker) => {
    const lineColour = theme.roles[marker.role];
    return {
      type: "line" as const,
      id: marker.id,
      name: marker.label,
      data: [] as EuiPoint[],
      color: lineColour,
      z: 6,
      markLine: {
        silent: false,
        symbol: "none",
        animation: false,
        label: { show: false },
        emphasis: {
          label: {
            show: true,
            ...textStyle,
            formatter: marker.label,
            position: marker.axis === "x" ? ("insideEndTop" as const) : ("insideStartTop" as const),
          },
        },
        lineStyle: { color: lineColour, type: "dashed" as const, width: 1.5 },
        tooltip: { formatter: marker.label },
        data: [marker.axis === "x" ? { xAxis: marker.value } : { yAxis: marker.value }],
      },
    };
  });

  const minor = minorGrid
    ? [
        {
          type: "line" as const,
          id: MINOR_GRID_ID,
          data: [] as EuiPoint[],
          silent: true,
          z: 0,
          tooltip: { show: false },
          markLine: {
            z: 0, // mark lines default above series; the grid stays below the curves
            silent: true,
            symbol: "none",
            animation: false,
            label: { show: false },
            lineStyle: { color: theme.gridMinor, type: "solid" as const, width: 1 },
            data: [
              ...minorGridValues(data.x.range).map((value) => ({ xAxis: value })),
              ...minorGridValues(data.y.range).map((value) => ({ yAxis: value })),
            ],
          },
        },
      ]
    : [];

  const legendNames = [...data.bands, ...data.series, ...data.markers].map((item) => item.label);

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
    title: data.title
      ? { text: data.title, left: "center", top: 0, textStyle: { ...textStyle, fontSize: theme.fontSize + 1 } }
      : undefined,
    grid: {
      left: 64,
      right: (legend ? LEGEND_WIDTH + 12 : 0) + (zoom ? 40 : 16),
      top: data.title ? 28 : 12,
      bottom: zoom ? 72 : 44,
      containLabel: false,
    },
    xAxis: logAxis(data.x, theme, "x"),
    yAxis: logAxis(data.y, theme, "y"),
    legend: legend
      ? {
          type: "scroll",
          orient: "vertical",
          right: zoom ? 36 : 8,
          top: data.title ? 28 : 12,
          bottom: zoom ? 72 : 44,
          width: LEGEND_WIDTH,
          itemWidth: 18,
          itemHeight: 10,
          data: legendNames,
          textStyle: { ...textStyle, width: LEGEND_WIDTH - 28, overflow: "truncate" },
          tooltip: { show: true },
          pageTextStyle: textStyle,
          pageIconColor: theme.text,
          pageIconInactiveColor: theme.border,
          padding: 4,
          inactiveColor: theme.border,
        }
      : undefined,
    tooltip: {
      trigger: "item",
      backgroundColor: theme.panel,
      borderColor: theme.border,
      textStyle,
      confine: true,
    },
    dataZoom: zoom
      ? [
          { type: "inside", xAxisIndex: 0, filterMode: "none", minSpan: decadeSpan(data.x.range) },
          { type: "inside", yAxisIndex: 0, filterMode: "none", minSpan: decadeSpan(data.y.range) },
          {
            type: "slider",
            xAxisIndex: 0,
            filterMode: "none",
            minSpan: decadeSpan(data.x.range),
            height: 14,
            bottom: 8,
            showDataShadow: false,
            labelFormatter: (value: number) => formatEngineering(value),
            textStyle,
            borderColor: theme.border,
            fillerColor: withAlpha(theme.accent, 0.2),
            handleStyle: { color: theme.panel, borderColor: theme.axis },
          },
          {
            type: "slider",
            yAxisIndex: 0,
            filterMode: "none",
            minSpan: decadeSpan(data.y.range),
            width: 14,
            right: 8,
            showDataShadow: false,
            labelFormatter: (value: number) => formatEngineering(value),
            textStyle,
            borderColor: theme.border,
            fillerColor: withAlpha(theme.accent, 0.2),
            handleStyle: { color: theme.panel, borderColor: theme.axis },
          },
        ]
      : undefined,
    series: [...minor, ...bands, ...curves, ...markers],
  } as EuiChartOption;
}

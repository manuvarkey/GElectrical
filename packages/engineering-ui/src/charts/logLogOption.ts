// SPDX-License-Identifier: MIT
// ECharts option of a log-log plot (for example a time-current protection
// coordination plot): hatched polygon bands, curves and marker lines.
//
// The axes are value axes of log10(value), not ECharts log axes: dataZoom
// windows (percent, drag, sliders) are linear in the axis value, which on a
// log axis jumps to the top decade when zooming. In log10 space they zoom
// and pan evenly; labels, tooltips and slider labels show 10^v.

import type { CustomSeriesRenderItem } from "echarts/types/dist/option";
import type { EuiChartOption } from "./echarts";
import { axisCaption, formatEngineering } from "./format";
import { chartTitle, INSIDE, insideLegend, pickerLabel } from "./optionParts";

export { INSIDE };
import { rangeAt, readoutHeader, readoutLine, valueAt } from "./pick";
import { withAlpha } from "./theme";
import type { EuiChartTheme, EuiLegendPosition, EuiLogLogData, EuiPoint, EuiRange } from "./types";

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
  /** Hatching of bands (decal pattern). */
  hatch?: boolean;
  /** Small inline plot: no title and narrow margins (combine with `zoom` and `legend` off). */
  compact?: boolean;
  /** Chart width in pixels: long titles wrap to it (exports). */
  width?: number;
}

export const MINOR_GRID_ID = "__eui_minor_grid";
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

/** log10 of a positive value, else NaN. */
export function lg(value: number): number {
  return value > 0 ? Math.log10(value) : NaN;
}

/** Points in log10 space (points with a non-positive coordinate are dropped). */
export function logPoints(points: EuiPoint[]): EuiPoint[] {
  return points.map(([x, y]) => [lg(x), lg(y)] as EuiPoint).filter(([x, y]) => Number.isFinite(x + y));
}

function isWhole(value: number): boolean {
  return Math.abs(value - Math.round(value)) < 1e-9;
}

/** Text of a value given in log10 space (pointer labels, read-out). */
export function logValueText(value: number, unit: string): string {
  return formatEngineering(Number((10 ** value).toPrecision(4)), unit);
}

/** Text of an axis value in log10 space: decades only. */
export function logAxisLabel(value: number): string {
  return isWhole(value) ? formatEngineering(Number((10 ** Math.round(value)).toPrecision(12))) : "";
}

export function logAxis(spec: EuiLogLogData["x"], theme: EuiChartTheme, position: "x" | "y") {
  return {
    type: "value" as const,
    min: lg(spec.range[0]),
    max: lg(spec.range[1]),
    // Decade ticks and grid lines, aligned to whole decades also in a zoomed
    // window (a fixed interval would start at the window edge); the minor
    // grid draws 2…9 × each decade
    minInterval: 1,
    maxInterval: 1,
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
      formatter: logAxisLabel,
    },
    splitLine: { show: true, lineStyle: { color: theme.grid } },
    minorTick: { show: false },
  };
}

function bandRenderer(points: EuiPoint[], colour: string, selected: boolean, hatch: boolean): CustomSeriesRenderItem {
  return (_params, api) => ({
    type: "polygon",
    shape: { points: logPoints(points).map((point) => api.coord(point)) },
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

/**
 * Point picker read-out (HTML) at the log10 current `lx`: the pointer
 * current, each curve's time and each band's time range there, between data
 * points. Colours follow the option of `buildLogLogOption`.
 */
export function logLogReadout(data: EuiLogLogData, theme: EuiChartTheme, lx: number): string {
  if (!Number.isFinite(lx)) return "";
  const colour = (index: number) => theme.palette[index % theme.palette.length]!;
  const xUnit = data.x.unit;
  const yUnit = data.y.unit;
  const lines = [
    ...data.series.map((curve, index) => {
      const ly = valueAt(logPoints(curve.points), lx);
      return ly === null ? "" : readoutLine(colour(data.bands.length + index), curve.label, logValueText(ly, yUnit));
    }),
    ...data.bands.map((band, index) => {
      const range = rangeAt(logPoints(band.points), lx);
      if (!range) return "";
      const [low, high] = range;
      const text =
        Math.abs(high - low) < 1e-9
          ? logValueText(low, yUnit)
          : `${logValueText(low, yUnit)} – ${logValueText(high, yUnit)}`;
      return readoutLine(colour(index), band.label, text);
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
    width,
  } = options;
  const title = compact ? undefined : data.title;
  const heading = chartTitle(title, theme, width);
  const colour = (index: number) => theme.palette[index % theme.palette.length]!;
  const textStyle = { color: theme.text, fontFamily: theme.fontFamily, fontSize: theme.fontSize };
  const xUnit = data.x.unit;
  const yUnit = data.y.unit;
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
      data: logPoints(band.points).slice(0, 1),
      renderItem: bandRenderer(band.points, colour(colourIndex++), isSelected, hatch),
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
      data: logPoints(curve.points),
      showSymbol: !!curve.showPoints,
      symbol: "circle",
      // Filled points as large as the series chart points (5 px empty
      // circles with a 2 px stroke)
      symbolSize: 7,
      clip: true,
      z: isSelected ? 5 : 3,
      color: lineColour,
      lineStyle: {
        color: lineColour,
        width: isSelected ? 3.5 : 2,
        type: curve.role === "starting" ? ("dotted" as const) : ("solid" as const),
      },
      emphasis: { focus: "none" as const, lineStyle: { width: 3.5 } },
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
        data: [marker.axis === "x" ? { xAxis: lg(marker.value) } : { yAxis: lg(marker.value) }],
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
              ...minorGridValues(data.x.range).map((value) => ({ xAxis: lg(value) })),
              ...minorGridValues(data.y.range).map((value) => ({ yAxis: lg(value) })),
            ],
          },
        },
      ]
    : [];

  const legendNames = [...data.bands, ...data.series, ...data.markers].map((item) => item.label);
  const grid = {
    left: compact ? 58 : 64,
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
      axisPointer: { show: picker, snap: false, label: pickerLabel(theme, (v) => logValueText(v, yUnit)) },
    },
    axisPointer: { lineStyle: { color: theme.axis, type: "dashed" as const } },
    legend:
      legend && legendNames.length
        ? { ...insideLegend(theme, grid, options.legendPosition), data: legendNames }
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
    series: [...minor, ...bands, ...curves, ...markers],
  } as EuiChartOption;
}

// SPDX-License-Identifier: MIT
// Axes and values of log-log plots. The axes are value axes of log10(value),
// not ECharts log axes: dataZoom windows are linear in the axis value, which on
// a log axis jumps to the top decade when zooming. Labels show 10^v.

import { axisCaption, formatEngineering } from "./format";
import type { EuiAxisSpec, EuiChartTheme, EuiPoint, EuiRange } from "./types";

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

/** 1, 2 and 5 of each decade inside `range`. */
export function fineValues([min, max]: EuiRange): number[] {
  const values: number[] = [];
  if (!(min > 0 && max > min)) return values;
  for (let exponent = Math.floor(Math.log10(min)); exponent <= Math.ceil(Math.log10(max)); exponent++) {
    for (const mantissa of [1, 2, 5]) {
      const value = Number((mantissa * 10 ** exponent).toPrecision(12));
      if (value >= min && value <= max) values.push(value);
    }
  }
  return values;
}

/** Text of an axis value in log10 space: decades only. */
export function logAxisLabel(value: number): string {
  return isWhole(value) ? formatEngineering(Number((10 ** Math.round(value)).toPrecision(12))) : "";
}

export function logAxis(spec: EuiAxisSpec, theme: EuiChartTheme, position: "x" | "y") {
  const fine = spec.fineLabels ? { customValues: fineValues(spec.range).map(lg) } : {};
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
    axisTick: { ...fine, show: true, lineStyle: { color: theme.axis } },
    axisLabel: {
      ...fine,
      color: theme.textMuted,
      fontFamily: theme.fontFamily,
      fontSize: theme.fontSize,
      hideOverlap: true,
      formatter: spec.fineLabels
        ? (value: number) => formatEngineering(Number((10 ** value).toPrecision(4)))
        : logAxisLabel,
    },
    splitLine: { show: true, lineStyle: { color: theme.grid } },
    minorTick: { show: false },
  };
}

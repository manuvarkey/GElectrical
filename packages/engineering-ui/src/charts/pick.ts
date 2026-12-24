// SPDX-License-Identifier: MIT
// Point picker: values of curves and bands at a pointer position between
// their data points (presentation only: the host supplies every point).

import type { EuiPoint } from "./types";

/**
 * Value of the polyline `points` at `x`: linear between the two points
 * around `x` (the first segment that spans it, in either direction), or with
 * `step` the value of the last point at or before `x` (steps at the end of
 * each interval). Null outside the curve.
 */
export function valueAt(points: EuiPoint[], x: number, step = false): number | null {
  if (!Number.isFinite(x) || !points.length) return null;
  if (step) {
    let value: number | null = null;
    for (const [px, py] of points) {
      if (px <= x) value = py;
      else break;
    }
    const last = points[points.length - 1]!;
    return x > last[0] ? null : value;
  }
  for (let index = 1; index < points.length; index++) {
    const [x0, y0] = points[index - 1]!;
    const [x1, y1] = points[index]!;
    if ((x >= x0 && x <= x1) || (x >= x1 && x <= x0)) {
      return x1 === x0 ? y0 : y0 + ((y1 - y0) * (x - x0)) / (x1 - x0);
    }
  }
  return points.length === 1 && points[0]![0] === x ? points[0]![1] : null;
}

/**
 * Lowest and highest value where the vertical line at `x` crosses the closed
 * polygon `points` (for example the time range of a tolerance band at a
 * current). Null when the line misses the polygon.
 */
export function rangeAt(points: EuiPoint[], x: number): [number, number] | null {
  if (!Number.isFinite(x) || points.length < 2) return null;
  let low = Infinity;
  let high = -Infinity;
  for (let index = 0; index < points.length; index++) {
    const [x0, y0] = points[index]!;
    const [x1, y1] = points[(index + 1) % points.length]!;
    if ((x >= x0 && x <= x1) || (x >= x1 && x <= x0)) {
      const ys = x1 === x0 ? [y0, y1] : [y0 + ((y1 - y0) * (x - x0)) / (x1 - x0)];
      for (const y of ys) {
        low = Math.min(low, y);
        high = Math.max(high, y);
      }
    }
  }
  return low <= high ? [low, high] : null;
}

/** HTML-escaped text for tooltip markup. */
export function escapeHtml(text: string): string {
  return text.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}

/** Read-out heading: the axis caption and the pointer value, or a name alone. */
export function readoutHeader(caption: string, value: string): string {
  if (!value) return `<div class="eui-chart-readout__head"><strong>${escapeHtml(caption)}</strong></div>`;
  return `<div class="eui-chart-readout__head">${escapeHtml(caption)}: <strong>${escapeHtml(value)}</strong></div>`;
}

/** One read-out line: colour mark, name and value (`colour` is a theme colour). */
export function readoutLine(colour: string, label: string, value: string): string {
  const safe = /^[#\w(),.\s%-]+$/.test(colour) ? colour : "currentColor";
  return (
    `<div class="eui-chart-readout__line"><span class="eui-chart-readout__mark" style="background:${safe}"></span>` +
    `<span class="eui-chart-readout__name">${escapeHtml(label)}</span>` +
    `<strong class="eui-chart-readout__value">${escapeHtml(value)}</strong></div>`
  );
}

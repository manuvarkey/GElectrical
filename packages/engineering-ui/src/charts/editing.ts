// SPDX-License-Identifier: MIT
// Point editing for EuiCurveEditor: snapping, clamping and keeping the x
// order of profile curves. Interaction constraints only; the host validates
// the result (for example through its backend) before accepting it.

import type { EuiPoint, EuiRange } from "./types";

export type EuiCurveMode = "profile" | "free";

export interface EuiEditConstraints {
  x: EuiRange;
  y: EuiRange;
  /** Snap steps (0 or undefined: no snapping). */
  xStep?: number;
  yStep?: number;
  /** profile: x strictly increasing, one point per x; free: any order. */
  mode?: EuiCurveMode;
  minPoints?: number;
  maxPoints?: number;
}

function clamp(value: number, [min, max]: EuiRange): number {
  return Math.min(max, Math.max(min, value));
}

/** Rounds to `step` (relative to the range start) and clamps to `range`. */
export function snapValue(value: number, range: EuiRange, step?: number): number {
  let out = value;
  if (step && step > 0) {
    out = range[0] + Math.round((value - range[0]) / step) * step;
    out = Number(out.toPrecision(12));
  }
  return clamp(out, range);
}

export function snapPoint([x, y]: EuiPoint, c: EuiEditConstraints): EuiPoint {
  return [snapValue(x, c.x, c.xStep), snapValue(y, c.y, c.yStep)];
}

function xGap(c: EuiEditConstraints): number {
  return c.xStep && c.xStep > 0 ? c.xStep : 0;
}

/**
 * Moves point `index` to `target` (snapped). In profile mode x stays between
 * the neighbours (one step apart), so dragging never reorders points.
 */
export function movePoint(points: EuiPoint[], index: number, target: EuiPoint, c: EuiEditConstraints): EuiPoint[] {
  if (index < 0 || index >= points.length) return points;
  let [x, y] = snapPoint(target, c);
  if ((c.mode ?? "profile") === "profile") {
    const gap = xGap(c);
    const low = index > 0 ? points[index - 1]![0] + gap : c.x[0];
    const high = index < points.length - 1 ? points[index + 1]![0] - gap : c.x[1];
    if (low > high) x = points[index]![0];
    else x = clamp(x, [low, high]);
    if (
      !gap &&
      ((index > 0 && x <= points[index - 1]![0]) || (index < points.length - 1 && x >= points[index + 1]![0]))
    ) {
      x = points[index]![0];
    }
  }
  const next = points.slice();
  next[index] = [x, y];
  return next;
}

/**
 * Inserts `point` (snapped). In profile mode a point at an existing x
 * replaces its y. Returns the new points and the index of the point.
 */
export function insertPoint(
  points: EuiPoint[],
  point: EuiPoint,
  c: EuiEditConstraints,
): { points: EuiPoint[]; index: number } {
  const snapped = snapPoint(point, c);
  if ((c.mode ?? "profile") === "free") {
    if (c.maxPoints !== undefined && points.length >= c.maxPoints) return { points, index: -1 };
    return { points: [...points, snapped], index: points.length };
  }
  const existing = points.findIndex(([x]) => x === snapped[0]);
  if (existing >= 0) {
    const next = points.slice();
    next[existing] = snapped;
    return { points: next, index: existing };
  }
  if (c.maxPoints !== undefined && points.length >= c.maxPoints) return { points, index: -1 };
  const index = points.findIndex(([x]) => x > snapped[0]);
  const at = index < 0 ? points.length : index;
  return { points: [...points.slice(0, at), snapped, ...points.slice(at)], index: at };
}

/** Removes point `index` unless that would leave fewer than `minPoints`. */
export function removePoint(points: EuiPoint[], index: number, c: EuiEditConstraints): EuiPoint[] {
  if (index < 0 || index >= points.length || points.length <= (c.minPoints ?? 1)) return points;
  return points.filter((_, i) => i !== index);
}

/**
 * Next free x after point `index` in profile mode (for keyboard insertion),
 * searching from the start of the range when nothing is free after it; null
 * when every step is taken.
 */
export function nextFreeX(points: EuiPoint[], index: number, c: EuiEditConstraints): number | null {
  const step = xGap(c) || (c.x[1] - c.x[0]) / 24;
  const taken = (x: number) => points.some(([px]) => Math.abs(px - x) < step * 1e-6);
  const scan = (from: number, to: number) => {
    for (let x = from; x <= to + step * 1e-6; x = Number((x + step).toPrecision(12))) {
      if (!taken(x)) return Math.min(x, c.x[1]);
    }
    return null;
  };
  const current = index >= 0 && index < points.length ? points[index]![0] : null;
  if (current === null) return scan(c.x[0], c.x[1]);
  return scan(snapValue(current + step, c.x, c.xStep), c.x[1]) ?? scan(c.x[0], current);
}

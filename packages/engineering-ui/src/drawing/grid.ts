// SPDX-License-Identifier: MIT
// Grid snapping and exact (integer) drawing coordinates.
import type { EuiPoint } from "./viewport";

/** Rounds to the nearest multiple of `step` (`step` <= 0 returns the value unchanged). */
export function snapValue(value: number, step: number): number {
  if (!(step > 0)) return value;
  // Avoid -0 so that coordinates compare and serialise exactly
  return Math.round(value / step) * step + 0;
}

export function snapPoint(point: EuiPoint, step: number): EuiPoint {
  return { x: snapValue(point.x, step), y: snapValue(point.y, step) };
}

/** Snaps a displacement so that whole-grid moves keep grid-aligned points on the grid. */
export function snapDelta(dx: number, dy: number, step: number): EuiPoint {
  return snapPoint({ x: dx, y: dy }, step);
}

/** Integer drawing units: committed coordinates never carry floating-point noise. */
export function exactPoint(point: EuiPoint): EuiPoint {
  return { x: Math.round(point.x) + 0, y: Math.round(point.y) + 0 };
}

/**
 * Nearest candidate within `radius` (inclusive, Chebyshev distance like a
 * square pick box), or `null`. Ties keep the first candidate.
 */
export function nearestPoint(point: EuiPoint, candidates: Iterable<EuiPoint>, radius: number): EuiPoint | null {
  let best: EuiPoint | null = null;
  let bestDistance = Infinity;
  for (const candidate of candidates) {
    const distance = Math.max(Math.abs(candidate.x - point.x), Math.abs(candidate.y - point.y));
    if (distance <= radius && distance < bestDistance) {
      best = candidate;
      bestDistance = distance;
    }
  }
  return best;
}

/** Grid line positions between `from` and `to` (inclusive) for a given step. */
export function gridLines(from: number, to: number, step: number): number[] {
  if (!(step > 0) || to < from) return [];
  const lines: number[] = [];
  for (let value = Math.ceil(from / step) * step; value <= to; value += step) lines.push(value + 0);
  return lines;
}

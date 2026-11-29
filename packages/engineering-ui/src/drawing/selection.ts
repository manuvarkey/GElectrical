// SPDX-License-Identifier: MIT
// Selection helpers: box selection and click/toggle selection of ids.
import type { EuiPoint, EuiRect } from "./viewport";

/** Rectangle spanned by two corner points (any order). */
export function rectFromPoints(a: EuiPoint, b: EuiPoint): EuiRect {
  return {
    x: Math.min(a.x, b.x),
    y: Math.min(a.y, b.y),
    width: Math.abs(a.x - b.x),
    height: Math.abs(a.y - b.y),
  };
}

export function rectContainsPoint(rect: EuiRect, point: EuiPoint): boolean {
  return point.x >= rect.x && point.x <= rect.x + rect.width && point.y >= rect.y && point.y <= rect.y + rect.height;
}

export function rectsIntersect(a: EuiRect, b: EuiRect): boolean {
  return a.x <= b.x + b.width && b.x <= a.x + a.width && a.y <= b.y + b.height && b.y <= a.y + a.height;
}

export function rectContainsRect(outer: EuiRect, inner: EuiRect): boolean {
  return (
    inner.x >= outer.x &&
    inner.y >= outer.y &&
    inner.x + inner.width <= outer.x + outer.width &&
    inner.y + inner.height <= outer.y + outer.height
  );
}

/** Box selection mode: `contain` needs the whole item inside, `touch` any overlap. */
export type EuiBoxMode = "contain" | "touch";

/** Ids of items whose bounds are selected by `box`. */
export function itemsInBox<T extends { id: string; bounds: EuiRect }>(
  items: Iterable<T>,
  box: EuiRect,
  mode: EuiBoxMode = "touch",
): string[] {
  const ids: string[] = [];
  for (const item of items) {
    if (mode === "contain" ? rectContainsRect(box, item.bounds) : rectsIntersect(box, item.bounds)) ids.push(item.id);
  }
  return ids;
}

/**
 * New selection after picking `ids`: replaces the selection, or with
 * `toggle` adds unselected ids and removes selected ones. Order is kept
 * (selection order matters to hosts that act on the first item).
 */
export function updateSelection(current: readonly string[], ids: readonly string[], toggle: boolean): string[] {
  if (!toggle) return [...new Set(ids)];
  const next = [...current];
  for (const id of ids) {
    const index = next.indexOf(id);
    if (index >= 0) next.splice(index, 1);
    else next.push(id);
  }
  return next;
}

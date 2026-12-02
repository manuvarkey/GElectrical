// SPDX-License-Identifier: MIT
// Viewport math for zoomable, pannable 2D drawings (world <-> screen).

/** A point in world (drawing) or screen (CSS pixel) coordinates. */
export interface EuiPoint {
  x: number;
  y: number;
}

/** Axis-aligned rectangle; `width` and `height` are never negative. */
export interface EuiRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

/**
 * Viewport state: `screen = world * scale + (tx, ty)`.
 * Immutable; every operation returns a new value.
 */
export interface EuiViewport {
  scale: number;
  tx: number;
  ty: number;
}

/** Zoom limits for {@link zoomAt} and {@link fitRect}. */
export interface EuiZoomLimits {
  min: number;
  max: number;
}

export const DEFAULT_ZOOM_LIMITS: EuiZoomLimits = { min: 0.05, max: 32 };

export const IDENTITY_VIEWPORT: EuiViewport = { scale: 1, tx: 0, ty: 0 };

function clamp(value: number, limits: EuiZoomLimits): number {
  return Math.min(limits.max, Math.max(limits.min, value));
}

export function worldToScreen(view: EuiViewport, point: EuiPoint): EuiPoint {
  return { x: point.x * view.scale + view.tx, y: point.y * view.scale + view.ty };
}

export function screenToWorld(view: EuiViewport, point: EuiPoint): EuiPoint {
  return { x: (point.x - view.tx) / view.scale, y: (point.y - view.ty) / view.scale };
}

/** Moves the drawing by a screen-pixel offset. */
export function panBy(view: EuiViewport, dx: number, dy: number): EuiViewport {
  return { scale: view.scale, tx: view.tx + dx, ty: view.ty + dy };
}

/** Multiplies the scale by `factor`, keeping the world point under `anchor` (screen) fixed. */
export function zoomAt(
  view: EuiViewport,
  anchor: EuiPoint,
  factor: number,
  limits: EuiZoomLimits = DEFAULT_ZOOM_LIMITS,
): EuiViewport {
  const scale = clamp(view.scale * factor, limits);
  const world = screenToWorld(view, anchor);
  return { scale, tx: anchor.x - world.x * scale, ty: anchor.y - world.y * scale };
}

/** Zoom factor of one wheel event (`deltaY` in pixels; negative zooms in). */
export function wheelZoomFactor(deltaY: number, step = 0.0015): number {
  return Math.exp(-deltaY * step);
}

/** Viewport showing `rect` (world) centred in a `width` x `height` screen area with `margin` pixels around it. */
export function fitRect(
  rect: EuiRect,
  width: number,
  height: number,
  margin = 16,
  limits: EuiZoomLimits = DEFAULT_ZOOM_LIMITS,
): EuiViewport {
  const availableW = Math.max(1, width - 2 * margin);
  const availableH = Math.max(1, height - 2 * margin);
  const scale = clamp(
    Math.min(availableW / Math.max(rect.width, 1e-9), availableH / Math.max(rect.height, 1e-9)),
    limits,
  );
  return {
    scale,
    tx: (width - rect.width * scale) / 2 - rect.x * scale,
    ty: (height - rect.height * scale) / 2 - rect.y * scale,
  };
}

/**
 * Keeps `rect` (world) within a `width` x `height` screen area like a
 * scrolled page: it never scrolls past its edges, and an axis on which it is
 * smaller than the screen stays anchored at its top-left corner.
 */
export function clampToRect(view: EuiViewport, rect: EuiRect, width: number, height: number): EuiViewport {
  const axis = (offset: number, start: number, extent: number, screen: number) => {
    const max = -start * view.scale + 0;
    const min = Math.min(max, screen - (start + extent) * view.scale);
    return Math.min(max, Math.max(min, offset)) + 0; // no -0
  };
  return {
    scale: view.scale,
    tx: axis(view.tx, rect.x, rect.width, width),
    ty: axis(view.ty, rect.y, rect.height, height),
  };
}

/** World rectangle visible in a `width` x `height` screen area. */
export function visibleWorldRect(view: EuiViewport, width: number, height: number): EuiRect {
  const topLeft = screenToWorld(view, { x: 0, y: 0 });
  return { x: topLeft.x, y: topLeft.y, width: width / view.scale, height: height / view.scale };
}

/** SVG `transform` attribute text of a viewport. */
export function viewportTransform(view: EuiViewport): string {
  return `matrix(${view.scale} 0 0 ${view.scale} ${view.tx} ${view.ty})`;
}

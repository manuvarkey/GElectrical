// SPDX-License-Identifier: MIT
export {
  DEFAULT_ZOOM_LIMITS,
  IDENTITY_VIEWPORT,
  clampToRect,
  fitRect,
  panBy,
  screenToWorld,
  viewportTransform,
  visibleWorldRect,
  wheelZoomFactor,
  worldToScreen,
  zoomAt,
  type EuiPoint,
  type EuiRect,
  type EuiViewport,
  type EuiZoomLimits,
} from "./viewport";
export { exactPoint, gridLines, nearestPoint, snapDelta, snapPoint, snapValue } from "./grid";
export {
  itemsInBox,
  rectContainsPoint,
  rectContainsRect,
  rectFromPoints,
  rectsIntersect,
  updateSelection,
  type EuiBoxMode,
} from "./selection";
export { default as EuiDrawing } from "./EuiDrawing.vue";
export type { EuiDrawingProps } from "./EuiDrawing.vue";
export type { EuiDrawingData, EuiDrawingLayer, EuiDrawingPath, EuiDrawingText, EuiDrawingTone } from "./drawingData";
export * from "./space";

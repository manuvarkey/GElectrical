// SPDX-License-Identifier: MIT
import { describe, expect, it } from "vitest";
import {
  clampToRect,
  exactPoint,
  fitRect,
  gridLines,
  itemsInBox,
  nearestPoint,
  panBy,
  rectFromPoints,
  screenToWorld,
  snapDelta,
  snapPoint,
  snapValue,
  updateSelection,
  viewportTransform,
  visibleWorldRect,
  wheelZoomFactor,
  worldToScreen,
  zoomAt,
} from "../src/drawing";

describe("viewport", () => {
  it("converts between world and screen coordinates", () => {
    const view = { scale: 2, tx: 10, ty: -4 };
    expect(worldToScreen(view, { x: 3, y: 5 })).toEqual({ x: 16, y: 6 });
    expect(screenToWorld(view, { x: 16, y: 6 })).toEqual({ x: 3, y: 5 });
  });

  it("zooms about the anchor and clamps the scale", () => {
    const view = { scale: 1, tx: 0, ty: 0 };
    const anchor = { x: 100, y: 50 };
    const zoomed = zoomAt(view, anchor, 4);
    expect(zoomed.scale).toBe(4);
    expect(worldToScreen(zoomed, screenToWorld(view, anchor))).toEqual(anchor);
    expect(zoomAt(view, anchor, 1000, { min: 0.5, max: 8 }).scale).toBe(8);
    expect(zoomAt(view, anchor, 0.0001, { min: 0.5, max: 8 }).scale).toBe(0.5);
  });

  it("pans in screen pixels and reports the visible world area", () => {
    const view = panBy({ scale: 2, tx: 0, ty: 0 }, 20, 40);
    expect(view).toEqual({ scale: 2, tx: 20, ty: 40 });
    expect(visibleWorldRect(view, 200, 100)).toEqual({ x: -10, y: -20, width: 100, height: 50 });
  });

  it("fits a rectangle centred with a margin", () => {
    const view = fitRect({ x: 100, y: 100, width: 400, height: 200 }, 440, 440, 20);
    expect(view.scale).toBe(1);
    expect(worldToScreen(view, { x: 300, y: 200 })).toEqual({ x: 220, y: 220 });
  });

  it("keeps a page within the screen, anchored at its top-left corner", () => {
    const page = { x: 0, y: 0, width: 400, height: 100 };
    // Wider than the screen: no scrolling past either edge; lower than it: anchored at the top
    expect(clampToRect({ scale: 2, tx: 50, ty: 30 }, page, 300, 300)).toEqual({ scale: 2, tx: 0, ty: 0 });
    expect(clampToRect({ scale: 2, tx: -900, ty: -50 }, page, 300, 300)).toEqual({ scale: 2, tx: -500, ty: 0 });
    expect(clampToRect({ scale: 2, tx: -200, ty: -50 }, page, 300, 300)).toEqual({ scale: 2, tx: -200, ty: 0 });
    // Smaller than the screen: anchored at the top-left
    expect(clampToRect({ scale: 0.5, tx: 80, ty: -20 }, page, 300, 300)).toEqual({ scale: 0.5, tx: 0, ty: 0 });
  });

  it("formats an SVG transform and wheel factors", () => {
    expect(viewportTransform({ scale: 1.5, tx: 2, ty: 3 })).toBe("matrix(1.5 0 0 1.5 2 3)");
    expect(wheelZoomFactor(-100)).toBeGreaterThan(1);
    expect(wheelZoomFactor(100)).toBeLessThan(1);
    expect(wheelZoomFactor(0)).toBe(1);
  });
});

describe("grid", () => {
  it("snaps values, points and deltas without negative zero", () => {
    expect(snapValue(23, 16)).toBe(16);
    expect(snapValue(25, 16)).toBe(32);
    expect(Object.is(snapValue(-3, 16), 0)).toBe(true);
    expect(snapValue(7.3, 0)).toBe(7.3);
    expect(snapPoint({ x: 9, y: -9 }, 8)).toEqual({ x: 8, y: -8 });
    expect(snapDelta(31, 1, 16)).toEqual({ x: 32, y: 0 });
  });

  it("rounds committed coordinates to integers", () => {
    expect(exactPoint({ x: 15.9999999, y: -0.2 })).toEqual({ x: 16, y: 0 });
    expect(Object.is(exactPoint({ x: -0.2, y: 0 }).x, 0)).toBe(true);
  });

  it("finds the nearest point inside a square pick box", () => {
    const candidates = [
      { x: 0, y: 0 },
      { x: 10, y: 10 },
      { x: 4, y: 0 },
    ];
    expect(nearestPoint({ x: 3, y: 1 }, candidates, 8)).toEqual({ x: 4, y: 0 });
    expect(nearestPoint({ x: 50, y: 50 }, candidates, 8)).toBeNull();
    expect(nearestPoint({ x: 18, y: 18 }, candidates, 8)).toEqual({ x: 10, y: 10 });
  });

  it("lists grid lines in a range", () => {
    expect(gridLines(-5, 40, 16)).toEqual([0, 16, 32]);
    expect(gridLines(10, 5, 16)).toEqual([]);
    expect(gridLines(0, 10, 0)).toEqual([]);
  });
});

describe("selection", () => {
  const items = [
    { id: "a", bounds: { x: 0, y: 0, width: 10, height: 10 } },
    { id: "b", bounds: { x: 20, y: 0, width: 10, height: 10 } },
  ];

  it("selects items touching or contained in a box", () => {
    const box = rectFromPoints({ x: 25, y: 12 }, { x: 5, y: -2 });
    expect(box).toEqual({ x: 5, y: -2, width: 20, height: 14 });
    expect(itemsInBox(items, box, "touch")).toEqual(["a", "b"]);
    expect(itemsInBox(items, { x: -1, y: -1, width: 12, height: 12 }, "contain")).toEqual(["a"]);
  });

  it("replaces or toggles the selection and keeps its order", () => {
    expect(updateSelection(["a"], ["b", "b"], false)).toEqual(["b"]);
    expect(updateSelection(["a", "b"], ["a", "c"], true)).toEqual(["b", "c"]);
  });
});

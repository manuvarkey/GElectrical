// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import {
  FULL_SCALE,
  gridStep,
  mapPixels,
  planShape,
  short,
  snapped,
  steppedScale,
  straight,
  toPlan,
  toWorld,
  turned,
  valueAt,
  ZOOM_LIMITS,
  type Rgb,
} from "./plan";
import type { VoltageMap } from "./types";

const view = (scale: number) => ({ scale, tx: 0, ty: 0 });

function map(values: number[], nx: number, ny: number): [VoltageMap, Float32Array] {
  const base = { x0: 1, y0: 2, spacing: 0.5, nx, ny } as VoltageMap;
  return [base, new Float32Array(values)];
}

describe("grid and snapping", () => {
  it("uses a 0.1 m grid when zoomed in and a coarser one when zoomed out", () => {
    expect(gridStep(FULL_SCALE)).toBe(100);
    expect(gridStep(FULL_SCALE / 4)).toBe(500);
    expect(gridStep(FULL_SCALE / 100)).toBe(10000);
  });

  it("snaps to exact multiples of the grid", () => {
    expect(toPlan(snapped({ x: 1234.4, y: -5678.9 }, view(FULL_SCALE), []))).toEqual([1.2, 5.7]);
    expect(toPlan(snapped({ x: 299.7, y: 0.2 }, view(FULL_SCALE), []))).toEqual([0.3, 0]);
  });

  it("prefers an existing point near the pointer", () => {
    const target = toWorld([1.234, 5.678]);
    expect(snapped({ x: 1240, y: -5670 }, view(FULL_SCALE), [target])).toEqual(target);
    // Not one that is far away on the screen
    expect(snapped({ x: 1400, y: -5670 }, view(FULL_SCALE), [target])).toEqual({ x: 1400, y: -5700 });
  });

  it("keeps a line straight along the longer direction", () => {
    expect(straight({ x: 0, y: 0 }, { x: 500, y: 200 })).toEqual({ x: 500, y: 0 });
    expect(straight({ x: 0, y: 0 }, { x: 100, y: -200 })).toEqual({ x: 0, y: -200 });
  });

  it("zooms in equal ratios within the limits", () => {
    expect(steppedScale(FULL_SCALE, 1)).toBeCloseTo(FULL_SCALE * 1.2);
    expect(steppedScale(steppedScale(FULL_SCALE, 1), -1)).toBeCloseTo(FULL_SCALE);
    expect(steppedScale(ZOOM_LIMITS.max, 1)).toBe(ZOOM_LIMITS.max);
  });
});

describe("shapes", () => {
  it("draws a vertical rod as a point and y upwards", () => {
    const shape = planShape({ lines: [[1, 2, -0.5, 1, 2, -3.5]], plates: [] });
    expect(shape).toEqual({ lines: [], dots: [{ x: 1000, y: -2000 }], polygons: [] });
  });

  it("turns only electrodes that have an angle", () => {
    expect(turned({ values: { angle: 270 } })).toEqual({ angle: 0 });
    expect(turned({ values: { x: 1 } })).toBeNull();
  });
});

describe("voltage map", () => {
  it("reads the nearest value, and none in a gap or outside", () => {
    const [m, values] = map([1, 2, 3, NaN], 2, 2);
    expect(valueAt(m, values, [1.1, 2.1])).toBe(1);
    expect(valueAt(m, values, [1, 2.5])).toBe(3);
    expect(valueAt(m, values, [1.5, 2.5])).toBeNull();
    expect(valueAt(m, values, [9, 2])).toBeNull();
  });

  it("draws the largest y at the top and leaves gaps transparent", () => {
    const [m, values] = map([1, 1, 5, NaN], 2, 2);
    const colors: Rgb[] = [
      [1, 1, 1],
      [2, 2, 2],
    ];
    const bands = [
      { from: 0, to: 3, over: false },
      { from: 3, to: null, over: true },
    ];
    const { data } = mapPixels(m, values, bands, colors, 1);
    expect([...data.slice(0, 4)]).toEqual([2, 2, 2, 255]);
    expect(data[7]).toBe(0);
    expect([...data.slice(8, 12)]).toEqual([1, 1, 1, 255]);
  });

  it("writes three significant digits", () => {
    expect([short(12.345), short(0.012345), short(4567), short(0), short(null)]).toEqual([
      "12.3",
      "0.0123",
      "4567",
      "0",
      "–",
    ]);
  });
});

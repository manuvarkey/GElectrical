// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import {
  backfillPath,
  bandColors,
  bandIndex,
  fenceTicks,
  FULL_SCALE,
  gridStep,
  planShape,
  scaleMarks,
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
  it("draws the backfill as closed pieces, and nothing without it", () => {
    const shape = { lines: [], plates: [], backfill: null };
    expect(backfillPath(shape)).toBe("");
    const plan: [number, number][] = [
      [0, 0],
      [1, 0],
      [1, 2],
    ];
    expect(backfillPath({ ...shape, backfill: { plan: [plan], top: 0.5, bottom: 1 } })).toBe(
      "M 0 0 L 1000 0 L 1000 -2000 Z",
    );
  });

  it("draws a vertical rod as a point and y upwards", () => {
    const shape = planShape({ lines: [[1, 2, -0.5, 1, 2, -3.5]], plates: [], backfill: null });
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

  it("darkens the colours to the highest band, in the danger colour above the limit, but not to the full colour", () => {
    const bands = [false, false, true, true].map((over) => ({ over }));
    const colors = bandColors(bands, [0, 0, 100], [100, 0, 0], [200, 200, 200]);
    const [low, high, above, highest] = colors as [Rgb, Rgb, Rgb, Rgb];
    expect(high[2]).toBeLessThan(low[2]);
    expect(high[0]).toBe(high[1]);
    expect(above[1]).toBe(above[2]);
    // 70 % of the danger colour: text and conductors stay readable on it
    expect(highest).toEqual([130, 60, 60]);
    expect(low).toEqual([176, 176, 188]);
  });

  it("finds the band of a value", () => {
    const bands = [{ to: 50 }, { to: 100 }];
    expect([bandIndex(bands, 0), bandIndex(bands, 50.1), bandIndex(bands, 100.0001)]).toEqual([0, 1, 1]);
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

describe("scales and fences", () => {
  it("numbers round distances with room between them", () => {
    const marks = scaleMarks(-1.2, 6, 20);
    expect(marks.filter((mark) => mark.text).map((mark) => mark.text)).toEqual(["0", "5"]);
    expect(marks[0]!.at).toBeCloseTo(-1);
    expect(marks).toHaveLength(8);
    expect(scaleMarks(0, 0.5, 400).filter((mark) => mark.text)).toHaveLength(3);
  });

  it("puts post marks across each side of a fence", () => {
    const ticks = fenceTicks(
      [
        { x: 0, y: 0 },
        { x: 30, y: 0 },
        { x: 30, y: 10 },
      ],
      10,
      1,
    );
    // One mark for each post, at right angles to its side
    expect(ticks).toHaveLength(4);
    expect(ticks[0]).toEqual([
      { x: 5, y: -1 },
      { x: 5, y: 1 },
    ]);
    expect(ticks[3]).toEqual([
      { x: 31, y: 5 },
      { x: 29, y: 5 },
    ]);
  });
});

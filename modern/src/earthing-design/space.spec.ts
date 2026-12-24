// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { fitPoints, project, surface, turn, type Camera } from "./space";
import type { VoltageMap } from "./types";

const top: Camera = { yaw: 0, pitch: Math.PI / 2, scale: 10, tx: 0, ty: 0 };

describe("3D camera", () => {
  it("shows the plan when it looks straight down", () => {
    const p = project(top, [2, 3, -5]);
    expect([p.x, p.y]).toEqual([20, expect.closeTo(-30)]);
  });

  it("shows depth downwards from the side", () => {
    const side = { ...top, pitch: 0 };
    expect(project(side, [0, 7, -2]).y).toBeCloseTo(20);
  });

  it("stays above the ground", () => {
    expect(turn(top, 0, 1).pitch).toBeCloseTo(Math.PI / 2);
    expect(turn(top, 0, -9).pitch).toBeGreaterThan(0);
  });

  it("fits all points into the screen", () => {
    const camera = fitPoints(
      { ...top, yaw: 0.5, pitch: 0.6 },
      [
        [0, 0, 0],
        [30, 10, -3],
      ],
      400,
      300,
    );
    for (const point of [
      [0, 0, 0],
      [30, 10, -3],
    ] as [number, number, number][]) {
      const { x, y } = project(camera, point);
      expect(x).toBeGreaterThanOrEqual(39);
      expect(x).toBeLessThanOrEqual(361);
      expect(y).toBeGreaterThanOrEqual(39);
      expect(y).toBeLessThanOrEqual(261);
    }
  });
});

describe("surface of a map", () => {
  const map = { x0: 0, y0: 0, spacing: 1, nx: 3, ny: 2, max: 10 } as VoltageMap;

  it("leaves out gaps and scales the highest value to the height", () => {
    const pieces = surface(map, new Float32Array([0, 5, NaN, 10, 5, 5]), 4, top);
    expect(pieces).toHaveLength(1);
    expect(pieces[0]!.corners[3]).toEqual([0, 1, 4]);
    expect(pieces[0]!.value).toBe(5);
  });

  it("draws the pieces at the back first", () => {
    const values = new Float32Array(6).fill(1);
    const first = (yaw: number) => surface(map, values, 1, { ...top, yaw })[0]!.corners[0]![0];
    expect(first(0.5)).toBe(1);
    expect(first(-0.5)).toBe(0);
  });
});

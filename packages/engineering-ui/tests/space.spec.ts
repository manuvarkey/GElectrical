// SPDX-License-Identifier: MIT
import { describe, expect, it } from "vitest";
import {
  fitCamera,
  fromBelow,
  groundPoint,
  niceStep,
  projectPoint,
  steps,
  turnCamera,
  zoomCamera,
  type EuiCamera,
} from "../src/drawing";

const top: EuiCamera = { yaw: 0, pitch: Math.PI / 2, scale: 10, tx: 0, ty: 0 };

describe("3D camera", () => {
  it("shows the plan when it looks straight down", () => {
    const p = projectPoint(top, [2, 3, -5]);
    expect([p.x, p.y]).toEqual([20, expect.closeTo(-30)]);
  });

  it("shows depth downwards from the side", () => {
    expect(projectPoint({ ...top, pitch: 0 }, [0, 7, -2]).y).toBeCloseTo(20);
  });

  it("turns from straight above to straight below", () => {
    expect(turnCamera(top, 0, 1).pitch).toBeCloseTo(Math.PI / 2);
    expect(turnCamera(top, 0, -9).pitch).toBeCloseTo(-Math.PI / 2);
    expect(fromBelow(top)).toBe(false);
    expect(fromBelow(turnCamera(top, 0, -9))).toBe(true);
  });

  it("zooms about a point of the screen, which stays in its place", () => {
    const camera = { ...top, yaw: 0.3, pitch: 0.8, tx: 50, ty: 80 };
    const at = projectPoint(camera, [4, 2, 0]);
    const zoomed = zoomCamera(camera, 1.2, at);
    expect(zoomed.scale).toBeCloseTo(12);
    const again = projectPoint(zoomed, [4, 2, 0]);
    expect([again.x, again.y]).toEqual([expect.closeTo(at.x), expect.closeTo(at.y)]);
  });

  it("fits all points into the screen", () => {
    const points: [number, number, number][] = [
      [0, 0, 0],
      [30, 10, -3],
    ];
    const camera = fitCamera({ ...top, yaw: 0.5, pitch: 0.6 }, points, 400, 300);
    for (const point of points) {
      const { x, y } = projectPoint(camera, point);
      expect(x).toBeGreaterThanOrEqual(39);
      expect(x).toBeLessThanOrEqual(361);
      expect(y).toBeGreaterThanOrEqual(39);
      expect(y).toBeLessThanOrEqual(261);
    }
  });

  it("finds the place on the ground under a point of the screen", () => {
    const camera: EuiCamera = { yaw: 0.4, pitch: 0.7, scale: 20, tx: 100, ty: 200 };
    const [x, y] = groundPoint(camera, projectPoint(camera, [3, -4, 0]))!;
    expect(x).toBeCloseTo(3);
    expect(y).toBeCloseTo(-4);
    // Also from below, but not along the ground
    const below = { ...camera, pitch: -0.7 };
    expect(groundPoint(below, projectPoint(below, [3, -4, 0]))![0]).toBeCloseTo(3);
    expect(groundPoint({ ...camera, pitch: 0 }, { x: 0, y: 0 })).toBeNull();
  });
});

describe("ground of a 3D view", () => {
  it("steps the grid and the axes in round values that follow the zoom", () => {
    expect(niceStep(10, 14)).toBe(2);
    expect(niceStep(100, 14)).toBe(0.2);
    expect(niceStep(1, 56)).toBe(100);
    expect(steps(-1.2, 6, 2)).toEqual([0, 2, 4, 6]);
  });
});

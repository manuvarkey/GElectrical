// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { projectPoint, type EuiCamera, type EuiPoint3 } from "@kavilgroup/engineering-ui/drawing";
import { bodyOutline, elementAt, elementShape, itemAt, partAtHeight, slices, surface, surfaceAt } from "./space";
import type { ElementMesh, LayoutDetail, VoltageMap } from "./types";

const top: EuiCamera = { yaw: 0, pitch: Math.PI / 2, scale: 10, tx: 0, ty: 0 };

describe("partAtHeight", () => {
  it("divides a rod where the lower soil layer starts", () => {
    const rod: EuiPoint3[] = [
      [1, 2, -0.5],
      [1, 2, -6.5],
    ];
    const heights = (side: "above" | "below") => partAtHeight(rod, -3, side).map((point) => point[2]);
    expect([Math.max(...heights("above")), Math.min(...heights("above"))]).toEqual([-0.5, -3]);
    expect([Math.max(...heights("below")), Math.min(...heights("below"))]).toEqual([-3, -6.5]);
    expect(partAtHeight(rod, -8, "below")).toEqual([]);
    expect(partAtHeight(rod, -8, "above")).toEqual(rod);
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

  it("divides a piece exactly at the edges of the colours", () => {
    const flat = { x0: 0, y0: 0, spacing: 1, nx: 2, ny: 2, max: 10 } as VoltageMap;
    // From 0 V at x = 0 to 10 V at x = 1
    const [piece] = surface(flat, new Float32Array([0, 10, 0, 10]), 1, top);
    const parts = slices(piece!, [
      { from: 0, to: 4 },
      { from: 4, to: 7 },
      { from: 7, to: 10 },
    ]);
    const width = parts.map((part) => {
      const xs = part.points.map((point) => point[0]);
      return [Math.min(...xs), Math.max(...xs)];
    });
    expect(width).toEqual([
      [0, expect.closeTo(0.4)],
      [expect.closeTo(0.4), expect.closeTo(0.7)],
      [expect.closeTo(0.7), 1],
    ]);
    expect(parts[0]!.line).toBeNull();
    expect(parts[1]!.line!.map((point) => point[0])).toEqual([expect.closeTo(0.4), expect.closeTo(0.4)]);
  });

  it("draws the pieces at the back first", () => {
    const values = new Float32Array(6).fill(1);
    const first = (yaw: number) => surface(map, values, 1, { ...top, yaw })[0]!.corners[0]![0];
    expect(first(0.5)).toBe(1);
    expect(first(-0.5)).toBe(0);
  });
});

describe("bodyOutline", () => {
  const square: [number, number][] = [
    [0, 0],
    [2, 0],
    [2, 2],
    [0, 2],
  ];
  const size = (camera: EuiCamera) => {
    const points = bodyOutline(square, -3, -1, camera);
    const area = points.reduce((sum, a, k) => {
      const b = points[(k + 1) % points.length]!;
      return sum + (a.x * b.y - b.x * a.y) / 2;
    }, 0);
    return { corners: points.length, area };
  };

  it("is the plan from above and the side from the front", () => {
    expect(size(top)).toEqual({ corners: 4, area: expect.closeTo(400) });
    expect(size({ ...top, pitch: 0 })).toEqual({ corners: 4, area: expect.closeTo(400) });
  });

  it("has six corners seen from an edge, always in the same direction", () => {
    for (const yaw of [-2.5, -0.5, 0.4, 2])
      expect(size({ ...top, yaw, pitch: 0.6 })).toEqual({
        corners: 6,
        // The top, and the two sides that are seen
        area: expect.closeTo(
          400 * Math.sin(0.6) + 400 * Math.cos(0.6) * (Math.abs(Math.sin(yaw)) + Math.abs(Math.cos(yaw))),
        ),
      });
  });
});

describe("elements of the calculation", () => {
  const mesh = {
    loc: [
      [1, 0, -1],
      [4, 0, -1],
      [8, 0, -1],
      [12, 0, -1],
    ],
    kind: ["round", "strip", "plate", "plate"],
    along: [
      [2, 0, 0],
      [2, 0, 0],
      [2, 0, 0],
      [0, 0, 2],
    ],
    across: [
      [0, 0, 0],
      [0, 0.6, 0],
      [0, 3, 0],
      [0, 3, 0],
    ],
    radius: [0.3, 0, 0, 0],
  } as unknown as ElementMesh;
  const size = (index: number, camera = top) => {
    const points = elementShape(mesh, index, camera);
    return (["x", "y"] as const).map((axis) => {
      const values = points.map((point) => point[axis]);
      return Math.max(...values) - Math.min(...values);
    });
  };

  it("draws a round piece from end to end with its width", () => {
    expect(size(0)).toEqual([expect.closeTo(20), expect.closeTo(6)]);
    // Too thin to see at the scale of a site
    expect(size(0, { ...top, scale: 5 })[1]).toBeCloseTo(4);
    // Along the conductor: its round end
    expect(size(0, { ...top, yaw: Math.PI / 2, pitch: 0 })).toEqual([expect.closeTo(6), expect.closeTo(6)]);
  });

  it("draws the pieces of a strip and a plate as rectangles", () => {
    expect(size(1)).toEqual([expect.closeTo(20), expect.closeTo(6)]);
    expect(size(1, { ...top, scale: 1 })[1]).toBeCloseTo(4);
    expect(size(2)).toEqual([expect.closeTo(20), expect.closeTo(30)]);
    // An upright plate from above: only its edge
    expect(size(3)).toEqual([expect.closeTo(0), expect.closeTo(30)]);
  });
});

describe("what is under the pointer", () => {
  const camera: EuiCamera = { yaw: 0.4, pitch: 0.7, scale: 20, tx: 100, ty: 200 };

  it("finds the place on the surface, the front piece first", () => {
    const map = { x0: 0, y0: 0, spacing: 1, nx: 3, ny: 3, max: 10 } as VoltageMap;
    const pieces = surface(map, new Float32Array(9).fill(10), 4, camera);
    const place = surfaceAt(pieces, camera, projectPoint(camera, [1.5, 0.25, 4]))!;
    expect(place[0]).toBeCloseTo(1.5);
    expect(place[1]).toBeCloseTo(0.25);
    expect(surfaceAt(pieces, camera, projectPoint(camera, [9, 9, 4]))).toBeNull();
  });

  it("finds electrodes, outlines and elements", () => {
    const layout = {
      electrodes: [
        { uid: "rod", shape: { lines: [[0, 0, -0.5, 0, 0, -3.5]], plates: [], backfill: null } },
        {
          uid: "plate",
          shape: {
            lines: [],
            plates: [
              [
                [5, 5, -1],
                [8, 5, -1],
                [8, 8, -1],
                [5, 8, -1],
              ],
            ],
            backfill: null,
          },
        },
      ],
      outlines: [
        {
          uid: "fence",
          kind: "fence",
          points: [
            [-9, 0],
            [-9, 6],
            [-4, 6],
          ],
        },
      ],
    } as unknown as LayoutDetail;
    const at = (...point: [number, number, number]) => itemAt(layout, camera, projectPoint(camera, point));
    expect(at(0, 0, -2)).toBe("rod");
    expect(at(6.5, 6, -1)).toBe("plate");
    expect(at(-9, 3, 0)).toBe("fence");
    // A fence is open: there is nothing between its ends
    expect(at(-6.5, 3, 0)).toBeNull();
    const mesh = {
      loc: [
        [0, 0, -1],
        [0, 0, -3],
        [7, 0, -1],
      ],
      kind: ["round", "round", "plate"],
      along: [
        [0, 0, 2],
        [0, 0, 2],
        [0, 0, 1],
      ],
      across: [
        [0, 0, 0],
        [0, 0, 0],
        [1, 0, 0],
      ],
      radius: [0.01, 0.01, 0],
    } as unknown as ElementMesh;
    const element = (...point: [number, number, number]) => elementAt(mesh, camera, projectPoint(camera, point));
    // Anywhere along a piece, not only at its middle
    expect(element(0, 0, -2.1)).toBe(1);
    expect(element(0, 0, -1.9)).toBe(0);
    expect(element(4, 0, -2.9)).toBeNull();
    // Anywhere on a piece of a plate
    expect(element(7.4, 0, -1.1)).toBe(2);
    expect(element(8.2, 0, -1)).toBeNull();
  });
});

// SPDX-License-Identifier: GPL-3.0-or-later
// Earthing parts of the 3D view: the voltage surface over the plan, the
// elements of the calculation, and what lies under the pointer. The camera
// and its projection are EngineeringUI's (EuiSpaceView, plan metres as world
// units: x to the right, y upwards on the plan, z upwards).
import { projectPoint, type EuiCamera, type EuiPoint, type EuiPoint3 } from "@kavilgroup/engineering-ui/drawing";
import type { ElementMesh, LayoutDetail, PlanPoint, VoltageMap } from "./types";

export interface SurfacePiece {
  corners: EuiPoint3[];
  /** Voltage at the corners (V). */
  values: number[];
  /** Voltage in the middle (V). */
  value: number;
}

/** Largest number of pieces of the surface along one side. */
const SURFACE_PIECES = 90;

/**
 * The map as a surface above the ground: `height` metres for the highest
 * value. The pieces come from the back to the front of the view, so that
 * later ones cover earlier ones.
 */
export function surface(map: VoltageMap, values: Float32Array, height: number, camera: EuiCamera): SurfacePiece[] {
  if (!map.max) return [];
  const step = Math.max(1, Math.ceil(Math.max(map.nx, map.ny) / SURFACE_PIECES));
  const at = (i: number, j: number) => values[j * map.nx + i]!;
  const point = (i: number, j: number): EuiPoint3 => [
    map.x0 + i * map.spacing,
    map.y0 + j * map.spacing,
    (at(i, j) / map.max!) * height,
  ];
  const pieces: SurfacePiece[] = [];
  const columns: number[] = [];
  const rows: number[] = [];
  for (let i = 0; i + step < map.nx; i += step) columns.push(i);
  for (let j = 0; j + step < map.ny; j += step) rows.push(j);
  // Points further away have a larger x sin(yaw) + y cos(yaw)
  if (Math.sin(camera.yaw) > 0) columns.reverse();
  if (Math.cos(camera.yaw) > 0) rows.reverse();
  for (const j of rows)
    for (const i of columns) {
      const corners = [point(i, j), point(i + step, j), point(i + step, j + step), point(i, j + step)];
      const value = (at(i, j) + at(i + step, j) + at(i + step, j + step) + at(i, j + step)) / 4;
      if (!Number.isNaN(value))
        pieces.push({
          corners,
          values: [at(i, j), at(i + step, j), at(i + step, j + step), at(i, j + step)],
          value,
        });
    }
  return pieces;
}

/** The part of a line or polygon that is not below (or not above) the height z (m); empty if there is none. */
export function partAtHeight(points: EuiPoint3[], z: number, side: "above" | "below"): EuiPoint3[] {
  const corners = points.map((point) => ({ point, value: point[2] }));
  return cut(corners, z, side === "above" ? 1 : -1).map((corner) => corner.point);
}

type Corner = { point: EuiPoint3; value: number };

/** The part of a polygon on one side of a level: `sign` 1 keeps the values above it, -1 those below. */
function cut(polygon: Corner[], level: number, sign: 1 | -1): Corner[] {
  const result: Corner[] = [];
  polygon.forEach((b, index) => {
    const a = polygon[(index || polygon.length) - 1]!;
    const inA = sign * (a.value - level) >= 0;
    const inB = sign * (b.value - level) >= 0;
    if (inA !== inB) {
      const t = (level - a.value) / (b.value - a.value);
      const point = a.point.map((c, axis) => c + t * (b.point[axis]! - c)) as EuiPoint3;
      result.push({ point, value: level });
    }
    if (inB) result.push(b);
  });
  return result;
}

/**
 * Outline on the screen of an upright body between two heights (m): `plan` is its shape seen from above, without corners
 * that point inwards. The corners always go in the same direction, so that several bodies can be filled as one path.
 */
export function bodyOutline(plan: readonly PlanPoint[], low: number, high: number, camera: EuiCamera): EuiPoint[] {
  const points = plan
    .flatMap(([x, y]) => [projectPoint(camera, [x, y, low]), projectPoint(camera, [x, y, high])])
    .sort((a, b) => a.x - b.x || a.y - b.y);
  // The points that no other one is outside of: first along one side from left to right, then back along the other
  const side = (items: EuiPoint[]) => {
    const kept: EuiPoint[] = [];
    for (const p of items) {
      while (kept.length > 1) {
        const [a, b] = [kept[kept.length - 2]!, kept[kept.length - 1]!];
        if ((b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x) > 1e-9) break;
        kept.pop();
      }
      kept.push(p);
    }
    return kept.slice(0, -1);
  };
  return [...side(points), ...side([...points].reverse())];
}

export interface SurfaceSlice {
  points: EuiPoint3[];
  /** Index of the colour band. */
  band: number;
  /** Edge on the contour line at the lower end of the band. */
  line: [EuiPoint3, EuiPoint3] | null;
}

/** A piece of the surface divided at the edges of the colour bands, so that these are sharp. */
export function slices(piece: SurfacePiece, bands: readonly { from: number; to: number }[]): SurfaceSlice[] {
  const lowest = Math.min(...piece.values);
  const highest = Math.max(...piece.values);
  const whole = piece.corners.map((point, index) => ({ point, value: piece.values[index]! }));
  const result: SurfaceSlice[] = [];
  bands.forEach((band, index) => {
    const last = index === bands.length - 1;
    if ((lowest >= band.to && !last) || (index > 0 && highest < band.from)) return;
    let polygon = whole;
    if (index > 0 && lowest < band.from) polygon = cut(polygon, band.from, 1);
    const edge = index > 0 && lowest < band.from ? polygon.filter((corner) => corner.value === band.from) : [];
    if (!last && highest > band.to) polygon = cut(polygon, band.to, -1);
    if (polygon.length > 2)
      result.push({
        points: polygon.map((corner) => corner.point),
        band: index,
        line: edge.length === 2 ? [edge[0]!.point, edge[1]!.point] : null,
      });
  });
  return result;
}

/** Pixels between the pointer and an item that still count as on it. */
const PICK_DISTANCE = 6;

function segmentDistance(p: EuiPoint, a: EuiPoint, b: EuiPoint): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const length = dx * dx + dy * dy;
  const t = length ? Math.min(1, Math.max(0, ((p.x - a.x) * dx + (p.y - a.y) * dy) / length)) : 0;
  return Math.hypot(p.x - a.x - t * dx, p.y - a.y - t * dy);
}

/** Shares of the corners of a triangle at `p`; null outside of it. */
function shares(p: EuiPoint, a: EuiPoint, b: EuiPoint, c: EuiPoint): EuiPoint3 | null {
  const area = (b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y);
  if (Math.abs(area) < 1e-9) return null;
  const v = ((p.x - a.x) * (c.y - a.y) - (c.x - a.x) * (p.y - a.y)) / area;
  const w = ((b.x - a.x) * (p.y - a.y) - (p.x - a.x) * (b.y - a.y)) / area;
  const u = 1 - v - w;
  return Math.min(u, v, w) < -1e-9 ? null : [u, v, w];
}

/** Place on the plan of the front surface piece at a point of the screen; null beside the surface. */
export function surfaceAt(pieces: readonly SurfacePiece[], camera: EuiCamera, at: EuiPoint): PlanPoint | null {
  // The last piece is the front one
  for (let k = pieces.length - 1; k >= 0; k--) {
    const corners = pieces[k]!.corners;
    const flat = corners.map((corner) => projectPoint(camera, corner));
    for (const [a, b, c] of [
      [0, 1, 2],
      [0, 2, 3],
    ] as const) {
      const part = shares(at, flat[a]!, flat[b]!, flat[c]!);
      if (part) {
        const along = (axis: 0 | 1) =>
          part[0] * corners[a]![axis] + part[1] * corners[b]![axis] + part[2] * corners[c]![axis];
        return [along(0), along(1)];
      }
    }
  }
  return null;
}

/** Smallest width of a strip or rod on the screen (pixels): at the scale of a whole site it would be too thin to see. */
const CONDUCTOR_WIDTH = 4;
/** Corners of the polygon for the end of a round piece. */
const ROUND_CORNERS = 16;

/** Edge of an element on the screen, as the piece of the electrode that it stands for. */
export function elementShape(mesh: ElementMesh, index: number, camera: EuiCamera): EuiPoint[] {
  const middle = mesh.loc[index]!;
  const along = mesh.along[index]!;
  const across = mesh.across[index]!;
  const kind = mesh.kind[index]!;
  const point = (a: number, b: number) =>
    projectPoint(camera, middle.map((value, axis) => value + a * along[axis]! + b * across[axis]!) as EuiPoint3);
  if (kind !== "round") {
    // A strip is drawn wider where it would be too thin; the pieces of a plate lie side by side
    const b = kind === "plate" ? 0.5 : Math.max(0.5, CONDUCTOR_WIDTH / 2 / (Math.hypot(...across) * camera.scale));
    return [point(-0.5, -b), point(0.5, -b), point(0.5, b), point(-0.5, b)];
  }
  const [start, end] = [point(-0.5, 0), point(0.5, 0)];
  const [dx, dy] = [end.x - start.x, end.y - start.y];
  const length = Math.hypot(dx, dy);
  const half = Math.max(CONDUCTOR_WIDTH / 2, mesh.radius[index]! * camera.scale);
  if (length < 2 * half) {
    // Seen along the conductor: its round end
    const { x, y } = point(0, 0);
    return Array.from({ length: ROUND_CORNERS }, (_item, k) => {
      const angle = (2 * Math.PI * k) / ROUND_CORNERS;
      return { x: x + half * Math.cos(angle), y: y + half * Math.sin(angle) };
    });
  }
  // A round piece has the same width from every side
  const [sx, sy] = [(-dy / length) * half, (dx / length) * half];
  return [
    { x: start.x - sx, y: start.y - sy },
    { x: end.x - sx, y: end.y - sy },
    { x: end.x + sx, y: end.y + sy },
    { x: start.x + sx, y: start.y + sy },
  ];
}

/** Pixels between a point of the screen and an element; 0 on it. */
function elementDistance(points: EuiPoint[], at: EuiPoint): number {
  if (points.some((point, k) => k > 1 && shares(at, points[0]!, points[k - 1]!, point))) return 0;
  return Math.min(...points.map((point, k) => segmentDistance(at, points[(k || points.length) - 1]!, point)));
}

/** Index of the element at a point of the screen, of several the one with the closest middle; null if none is close. */
export function elementAt(mesh: ElementMesh, camera: EuiCamera, at: EuiPoint): number | null {
  let best: number | null = null;
  let nearest = PICK_DISTANCE;
  let middle = Infinity;
  mesh.loc.forEach((place, index) => {
    const centre = projectPoint(camera, place);
    const away = Math.hypot(centre.x - at.x, centre.y - at.y);
    // Too far to be reached: the shape does not have to be worked out
    const size = mesh.radius[index]! + (Math.hypot(...mesh.along[index]!) + Math.hypot(...mesh.across[index]!)) / 2;
    if (away > camera.scale * size + CONDUCTOR_WIDTH + PICK_DISTANCE) return;
    const distance = elementDistance(elementShape(mesh, index, camera), at);
    if (distance < nearest || (distance === nearest && away < middle))
      [best, nearest, middle] = [index, distance, away];
  });
  return best;
}

/** Uid of the electrode or outline at a point of the screen; of two at the same place, the one drawn last. */
export function itemAt(layout: LayoutDetail, camera: EuiCamera, at: EuiPoint): string | null {
  let best: string | null = null;
  let nearest = PICK_DISTANCE;
  const check = (uid: string, points: EuiPoint3[], close: boolean) => {
    const flat = points.map((point) => projectPoint(camera, point));
    flat.forEach((point, index) => {
      if (!index && !close) return;
      const distance = segmentDistance(at, flat[(index || flat.length) - 1]!, point);
      if (distance <= nearest) [best, nearest] = [uid, distance];
    });
    return flat;
  };
  for (const item of layout.outlines)
    check(
      item.uid,
      item.points.map(([x, y]): EuiPoint3 => [x, y, 0]),
      item.kind !== "fence",
    );
  for (const item of layout.electrodes) {
    for (const [x1, y1, z1, x2, y2, z2] of item.shape.lines)
      check(
        item.uid,
        [
          [x1, y1, z1],
          [x2, y2, z2],
        ],
        false,
      );
    for (const corners of item.shape.plates) {
      const flat = check(item.uid, corners, true);
      // Anywhere on a plate counts, not only its edge
      if (shares(at, flat[0]!, flat[1]!, flat[2]!) || shares(at, flat[0]!, flat[2]!, flat[3]!))
        [best, nearest] = [item.uid, 0];
    }
  }
  return best;
}

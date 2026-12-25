// SPDX-License-Identifier: GPL-3.0-or-later
// Camera of the 3D view: a parallel projection of plan coordinates in metres
// (x to the right, y upwards on the plan, z upwards) onto the screen.
import type { EuiPoint } from "@kavilgroup/engineering-ui/drawing";
import type { ElementMesh, LayoutDetail, PlanPoint, VoltageMap } from "./types";

export interface Camera {
  /** Turn about the vertical axis (radians). */
  yaw: number;
  /** Angle of the view above the ground (radians): pi/2 looks straight down, -pi/2 straight up from below. */
  pitch: number;
  /** Pixels for one metre. */
  scale: number;
  tx: number;
  ty: number;
}

export type Point3 = [x: number, y: number, z: number];

export const PITCH_MIN = -Math.PI / 2;
export const PITCH_MAX = Math.PI / 2;

export function project(camera: Camera, [x, y, z]: Point3): EuiPoint {
  const cos = Math.cos(camera.yaw);
  const sin = Math.sin(camera.yaw);
  const away = x * sin + y * cos;
  return {
    x: camera.tx + camera.scale * (x * cos - y * sin),
    y: camera.ty - camera.scale * (away * Math.sin(camera.pitch) + z * Math.cos(camera.pitch)),
  };
}

export function turn(camera: Camera, yaw: number, pitch: number): Camera {
  return {
    ...camera,
    yaw: camera.yaw + yaw,
    pitch: Math.min(PITCH_MAX, Math.max(PITCH_MIN, camera.pitch + pitch)),
  };
}

/** The camera moved and scaled so that all points are inside the screen. */
export function fitPoints(camera: Camera, points: readonly Point3[], width: number, height: number): Camera {
  const flat = points.map((point) => project({ ...camera, scale: 1, tx: 0, ty: 0 }, point));
  const xs = flat.map((p) => p.x);
  const ys = flat.map((p) => p.y);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const margin = 40;
  const scale = Math.min((width - 2 * margin) / Math.max(x1 - x0, 1), (height - 2 * margin) / Math.max(y1 - y0, 1));
  return {
    ...camera,
    scale: Math.max(scale, 0.1),
    tx: width / 2 - (scale * (x0 + x1)) / 2,
    ty: height / 2 - (scale * (y0 + y1)) / 2,
  };
}

/** The eye is below the ground: what is above it is then behind it. */
export function fromBelow(camera: Camera): boolean {
  return camera.pitch < 0;
}

export interface SurfacePiece {
  corners: Point3[];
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
export function surface(map: VoltageMap, values: Float32Array, height: number, camera: Camera): SurfacePiece[] {
  if (!map.max) return [];
  const step = Math.max(1, Math.ceil(Math.max(map.nx, map.ny) / SURFACE_PIECES));
  const at = (i: number, j: number) => values[j * map.nx + i]!;
  const point = (i: number, j: number): Point3 => [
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

type Corner = { point: Point3; value: number };

/** The part of a polygon on one side of a level: `sign` 1 keeps the values above it, -1 those below. */
function cut(polygon: Corner[], level: number, sign: 1 | -1): Corner[] {
  const result: Corner[] = [];
  polygon.forEach((b, index) => {
    const a = polygon[(index || polygon.length) - 1]!;
    const inA = sign * (a.value - level) >= 0;
    const inB = sign * (b.value - level) >= 0;
    if (inA !== inB) {
      const t = (level - a.value) / (b.value - a.value);
      const point = a.point.map((c, axis) => c + t * (b.point[axis]! - c)) as Point3;
      result.push({ point, value: level });
    }
    if (inB) result.push(b);
  });
  return result;
}

export interface SurfaceSlice {
  points: Point3[];
  /** Index of the colour band. */
  band: number;
  /** Edge on the contour line at the lower end of the band. */
  line: [Point3, Point3] | null;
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
function shares(p: EuiPoint, a: EuiPoint, b: EuiPoint, c: EuiPoint): Point3 | null {
  const area = (b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y);
  if (Math.abs(area) < 1e-9) return null;
  const v = ((p.x - a.x) * (c.y - a.y) - (c.x - a.x) * (p.y - a.y)) / area;
  const w = ((b.x - a.x) * (p.y - a.y) - (p.x - a.x) * (b.y - a.y)) / area;
  const u = 1 - v - w;
  return Math.min(u, v, w) < -1e-9 ? null : [u, v, w];
}

/** Place on the plan of the point `at` of the screen, if it is on the ground; null for a view along the ground. */
export function groundAt(camera: Camera, at: EuiPoint): PlanPoint | null {
  if (Math.abs(Math.sin(camera.pitch)) < 0.03) return null;
  const across = (at.x - camera.tx) / camera.scale;
  const away = (camera.ty - at.y) / camera.scale / Math.sin(camera.pitch);
  const cos = Math.cos(camera.yaw);
  const sin = Math.sin(camera.yaw);
  return [across * cos + away * sin, away * cos - across * sin];
}

/** Place on the plan of the front surface piece at a point of the screen; null beside the surface. */
export function surfaceAt(pieces: readonly SurfacePiece[], camera: Camera, at: EuiPoint): PlanPoint | null {
  // The last piece is the front one
  for (let k = pieces.length - 1; k >= 0; k--) {
    const corners = pieces[k]!.corners;
    const flat = corners.map((corner) => project(camera, corner));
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

/** Corners of the polygon that a disc is drawn with. */
const DISC_CORNERS = 20;
/** Smallest width of a conductor on the screen (pixels): at the scale of a whole site it would be too thin to see. */
const CONDUCTOR_WIDTH = 4;

export interface ElementShape {
  /** The two ends of a piece of a strip or rod, or the edge of a disc. */
  points: EuiPoint[];
  /** Width of the conductor (pixels), true to scale from CONDUCTOR_WIDTH upwards; null for a disc. */
  width: number | null;
}

/** An element of the calculation on the screen. */
export function elementShape(mesh: ElementMesh, index: number, camera: Camera): ElementShape {
  const [x, y, z] = mesh.loc[index]!;
  const span = mesh.span[index];
  const radius = mesh.radius[index]!;
  if (span) {
    const end = (side: number) =>
      project(camera, [x + (side * span[0]) / 2, y + (side * span[1]) / 2, z + (side * span[2]) / 2]);
    return { points: [end(-1), end(1)], width: Math.max(CONDUCTOR_WIDTH, 2 * radius * camera.scale) };
  }
  // Two directions in the plane of the disc: one is horizontal, the other at a right angle to it
  const [nx, ny, nz] = mesh.normal[index]!;
  const flat = Math.hypot(nx, ny);
  const u: Point3 = flat > 1e-6 ? [-ny / flat, nx / flat, 0] : [1, 0, 0];
  const v: Point3 = [ny * u[2] - nz * u[1], nz * u[0] - nx * u[2], nx * u[1] - ny * u[0]];
  const points = Array.from({ length: DISC_CORNERS }, (_item, k) => {
    const angle = (2 * Math.PI * k) / DISC_CORNERS;
    const [a, b] = [radius * Math.cos(angle), radius * Math.sin(angle)];
    return project(camera, [x + a * u[0] + b * v[0], y + a * u[1] + b * v[1], z + a * u[2] + b * v[2]]);
  });
  return { points, width: null };
}

/** Pixels between a point of the screen and an element; 0 on it. */
function elementDistance({ points, width }: ElementShape, at: EuiPoint): number {
  if (width !== null) return Math.max(0, segmentDistance(at, points[0]!, points[1]!) - width / 2);
  if (points.some((point, k) => k > 1 && shares(at, points[0]!, points[k - 1]!, point))) return 0;
  return Math.min(...points.map((point, k) => segmentDistance(at, points[(k || points.length) - 1]!, point)));
}

/** Index of the element at a point of the screen, of several the one with the closest middle; null if none is close. */
export function elementAt(mesh: ElementMesh, camera: Camera, at: EuiPoint): number | null {
  let best: number | null = null;
  let nearest = PICK_DISTANCE;
  let middle = Infinity;
  mesh.loc.forEach((place, index) => {
    const centre = project(camera, place);
    const away = Math.hypot(centre.x - at.x, centre.y - at.y);
    // Too far to be reached: the shape does not have to be worked out
    const span = mesh.span[index];
    const reach = Math.max(
      CONDUCTOR_WIDTH,
      camera.scale * (mesh.radius[index]! + (span ? Math.hypot(...span) / 2 : 0)),
    );
    if (away > reach + PICK_DISTANCE) return;
    const distance = elementDistance(elementShape(mesh, index, camera), at);
    if (distance < nearest || (distance === nearest && away < middle))
      [best, nearest, middle] = [index, distance, away];
  });
  return best;
}

/** Uid of the electrode or outline at a point of the screen; of two at the same place, the one drawn last. */
export function itemAt(layout: LayoutDetail, camera: Camera, at: EuiPoint): string | null {
  let best: string | null = null;
  let nearest = PICK_DISTANCE;
  const check = (uid: string, points: Point3[], close: boolean) => {
    const flat = points.map((point) => project(camera, point));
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
      item.points.map(([x, y]): Point3 => [x, y, 0]),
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

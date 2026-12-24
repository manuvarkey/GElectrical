// SPDX-License-Identifier: GPL-3.0-or-later
// Camera of the 3D view: a parallel projection of plan coordinates in metres
// (x to the right, y upwards on the plan, z upwards) onto the screen.
import type { EuiPoint } from "@kavilgroup/engineering-ui/drawing";
import type { VoltageMap } from "./types";

export interface Camera {
  /** Turn about the vertical axis (radians). */
  yaw: number;
  /** Angle of the view above the ground (radians): pi/2 looks straight down. */
  pitch: number;
  /** Pixels for one metre. */
  scale: number;
  tx: number;
  ty: number;
}

export type Point3 = [x: number, y: number, z: number];

export const PITCH_MIN = 0.1;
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

export interface SurfacePiece {
  corners: Point3[];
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
      if (!Number.isNaN(value)) pieces.push({ corners, value });
    }
  return pieces;
}

// SPDX-License-Identifier: MIT
// Camera of a 3D view: a parallel projection of world coordinates (x to the
// right, y away from the viewer on the ground, z upwards) onto the screen.
// A parallel projection keeps straight lines straight and maps the ground
// plane with one linear transform, which keeps the drawing simple.
import type { EuiPoint } from "../viewport";

export interface EuiCamera {
  /** Turn about the vertical axis (radians). */
  yaw: number;
  /** Angle of the view above the ground (radians): pi/2 looks straight down, -pi/2 straight up from below. */
  pitch: number;
  /** Pixels for one unit of length. */
  scale: number;
  /** Screen position of the origin (px). */
  tx: number;
  ty: number;
}

export type EuiPoint3 = [x: number, y: number, z: number];

export const PITCH_MIN = -Math.PI / 2;
export const PITCH_MAX = Math.PI / 2;

/** Screen position of a point. */
export function projectPoint(camera: EuiCamera, [x, y, z]: EuiPoint3): EuiPoint {
  const cos = Math.cos(camera.yaw);
  const sin = Math.sin(camera.yaw);
  const away = x * sin + y * cos;
  return {
    x: camera.tx + camera.scale * (x * cos - y * sin),
    y: camera.ty - camera.scale * (away * Math.sin(camera.pitch) + z * Math.cos(camera.pitch)),
  };
}

/** The camera turned by `yaw` and tilted by `pitch` (radians), within the limits of the tilt. */
export function turnCamera(camera: EuiCamera, yaw: number, pitch: number): EuiCamera {
  return {
    ...camera,
    yaw: camera.yaw + yaw,
    pitch: Math.min(PITCH_MAX, Math.max(PITCH_MIN, camera.pitch + pitch)),
  };
}

/** The camera turned about a point of the world, which stays in its place on the screen. */
export function turnAbout(camera: EuiCamera, centre: EuiPoint3, yaw: number, pitch: number): EuiCamera {
  const before = projectPoint(camera, centre);
  const next = turnCamera(camera, yaw, pitch);
  const after = projectPoint(next, centre);
  return { ...next, tx: next.tx + before.x - after.x, ty: next.ty + before.y - after.y };
}

/** The camera scaled by `factor` about a point of the screen. */
export function zoomCamera(camera: EuiCamera, factor: number, at: EuiPoint): EuiCamera {
  return {
    ...camera,
    scale: camera.scale * factor,
    tx: at.x + (camera.tx - at.x) * factor,
    ty: at.y + (camera.ty - at.y) * factor,
  };
}

/** The camera moved and scaled so that all points are inside a screen of `width` x `height` px. */
export function fitCamera(
  camera: EuiCamera,
  points: readonly EuiPoint3[],
  width: number,
  height: number,
  margin = 40,
): EuiCamera {
  const flat = points.map((point) => projectPoint({ ...camera, scale: 1, tx: 0, ty: 0 }, point));
  const xs = flat.map((p) => p.x);
  const ys = flat.map((p) => p.y);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const scale = Math.max(
    0.1,
    Math.min((width - 2 * margin) / Math.max(x1 - x0, 1e-9), (height - 2 * margin) / Math.max(y1 - y0, 1e-9)),
  );
  return { ...camera, scale, tx: width / 2 - (scale * (x0 + x1)) / 2, ty: height / 2 - (scale * (y0 + y1)) / 2 };
}

/** The eye is below the ground: what is above it is then behind it. */
export function fromBelow(camera: EuiCamera): boolean {
  return camera.pitch < 0;
}

/** World place on the ground (z = 0) of a point of the screen; null for a view along the ground. */
export function groundPoint(camera: EuiCamera, at: EuiPoint): [x: number, y: number] | null {
  if (Math.abs(Math.sin(camera.pitch)) < 0.03) return null;
  const across = (at.x - camera.tx) / camera.scale;
  const away = (camera.ty - at.y) / camera.scale / Math.sin(camera.pitch);
  const cos = Math.cos(camera.yaw);
  const sin = Math.sin(camera.yaw);
  return [across * cos + away * sin, away * cos - across * sin];
}

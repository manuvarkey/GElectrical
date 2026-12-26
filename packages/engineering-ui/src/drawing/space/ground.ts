// SPDX-License-Identifier: MIT
// The ground of a 3D view: an area with a faint filling, a grid whose step
// follows the zoom, and two axes along its edges with distances. Tick marks
// lie on the ground at right angles to the edge; the numbers stand upright on
// the screen beside them, so they stay readable from any side.
import type { EuiPoint } from "../viewport";
import { projectPoint, type EuiCamera, type EuiPoint3 } from "./camera";

export type EuiGroundArea = readonly [x0: number, y0: number, x1: number, y1: number];

/** Colour and font of the axes, from the theme of the host. */
export interface EuiGroundStyle {
  text: string;
  font: string;
}

export interface EuiGroundOptions {
  area: EuiGroundArea;
  /** Faint filling of the area: it veils what is below the ground. */
  fill: boolean;
  grid: boolean;
  axes: boolean;
  /** Lowest point below the ground (z, not above 0): a vertical axis down to it at the corner of the axes. */
  depth: number;
  /** Unit of the axes, shown after their names. */
  unit: string;
}

/** Grid lines are at least this far apart on the screen (px). */
const GRID_ROOM = 14;
/** Numbers of an axis are at least this far apart on the screen (px). */
const AXIS_ROOM = 56;

/** Smallest round step (1, 2 or 5 times a power of 10) at least `room` px apart at `scale` px per unit. */
export function niceStep(scale: number, room: number): number {
  const raw = room / Math.max(scale, 1e-12);
  const power = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 5, 10].map((factor) => factor * power).find((step) => step >= raw * (1 - 1e-9))!;
}

/** Multiples of `step` from `from` to `to`. */
export function steps(from: number, to: number, step: number): number[] {
  const values: number[] = [];
  for (let k = Math.ceil(from / step - 1e-9); k * step <= to + 1e-9; k++) values.push(Number((k * step).toFixed(9)));
  return values;
}

/** How long a world vector looks on the screen per unit along it: the shortening of an axis by the view. */
function shortening(camera: EuiCamera, along: EuiPoint3): number {
  const a = projectPoint(camera, [0, 0, 0]);
  const b = projectPoint(camera, along);
  return Math.hypot(b.x - a.x, b.y - a.y) / camera.scale;
}

/** Unit vector on the screen of a direction on the ground; `fallback` if it is seen end on. */
function screenDirection(camera: EuiCamera, from: EuiPoint3, to: EuiPoint3, fallback: EuiPoint): EuiPoint {
  const a = projectPoint(camera, from);
  const b = projectPoint(camera, to);
  const length = Math.hypot(b.x - a.x, b.y - a.y);
  return length < 1e-6 ? fallback : { x: (b.x - a.x) / length, y: (b.y - a.y) / length };
}

/** The filling of the area and its grid: drawn before what lies on or below the ground. */
export function drawGroundGrid(context: CanvasRenderingContext2D, camera: EuiCamera, options: EuiGroundOptions) {
  if (!options.grid) return;
  const [x0, y0, x1, y1] = options.area;
  // The step follows the zoom, along the more shortened of the two directions
  const scale = camera.scale * Math.min(shortening(camera, [1, 0, 0]), shortening(camera, [0, 1, 0]));
  let step = niceStep(scale, GRID_ROOM);
  // At most 400 lines each way
  while ((x1 - x0) / step > 400 || (y1 - y0) / step > 400) step *= 10;
  context.beginPath();
  for (const x of steps(x0, x1, step)) line(context, camera, [x, y0, 0], [x, y1, 0]);
  for (const y of steps(y0, y1, step)) line(context, camera, [x0, y, 0], [x1, y, 0]);
  context.stroke();
}

/** The faint filling and the edge of the area. */
export function drawGroundFill(context: CanvasRenderingContext2D, camera: EuiCamera, options: EuiGroundOptions) {
  const [x0, y0, x1, y1] = options.area;
  const corners: EuiPoint3[] = [
    [x0, y0, 0],
    [x1, y0, 0],
    [x1, y1, 0],
    [x0, y1, 0],
  ];
  context.beginPath();
  corners.forEach((corner, k) => {
    const p = projectPoint(camera, corner);
    if (k) context.lineTo(p.x, p.y);
    else context.moveTo(p.x, p.y);
  });
  context.closePath();
  if (options.fill) {
    context.save();
    context.globalAlpha = 0.35;
    context.fill();
    context.restore();
  }
  context.stroke();
}

/**
 * The axes along the edges y = y0 (x axis) and x = x0 (y axis), and the depth at their corner. Each number is
 * beside its tick, outwards from the area; the name of the axis is past its last number, so they do not overlap.
 */
export function drawGroundAxes(
  context: CanvasRenderingContext2D,
  camera: EuiCamera,
  options: EuiGroundOptions,
  style: EuiGroundStyle,
) {
  if (!options.axes) return;
  const [x0, y0, x1, y1] = options.area;
  context.save();
  context.strokeStyle = context.fillStyle = style.text;
  context.lineWidth = 1;
  context.font = `11px ${style.font}`;
  context.textAlign = "center";
  context.textBaseline = "middle";

  // `corner`: the number at the start, which the two axes share; the y axis leaves it to the x axis
  const axis = (
    name: string,
    from: number,
    to: number,
    place: (at: number) => EuiPoint3,
    out: EuiPoint3,
    corner = true,
  ) => {
    const start = place(from);
    const end = place(to);
    // Screen directions: outwards from the area (for ticks and numbers) and along the axis (for its name)
    const outwards = screenDirection(camera, start, [start[0] + out[0], start[1] + out[1], 0], { x: 0, y: 1 });
    const along = screenDirection(camera, start, end, { x: 1, y: 0 });
    const a = projectPoint(camera, start);
    const b = projectPoint(camera, end);
    // Pixels for one unit along the axis as it is seen
    const scale = Math.hypot(b.x - a.x, b.y - a.y) / Math.max(to - from, 1e-9);
    for (const at of steps(from, to, niceStep(scale, AXIS_ROOM))) {
      if (!corner && Math.abs(at - from) < 1e-9) continue;
      const p = projectPoint(camera, place(at));
      context.beginPath();
      context.moveTo(p.x, p.y);
      context.lineTo(p.x + 5 * outwards.x, p.y + 5 * outwards.y);
      context.stroke();
      context.fillText(String(at), p.x + 16 * outwards.x, p.y + 14 * outwards.y);
    }
    const last = b;
    context.save();
    context.font = `bold ${context.font}`;
    context.fillText(
      `${name} (${options.unit})`,
      last.x + 34 * along.x + 16 * outwards.x,
      last.y + 34 * along.y + 14 * outwards.y,
    );
    context.restore();
  };
  axis("X", x0, x1, (at) => [at, y0, 0], [0, -1, 0]);
  axis("Y", y0, y1, (at) => [x0, at, 0], [-1, 0, 0], false);

  // Depth: a vertical line down to the lowest point, when the view is not from straight above
  if (options.depth < 0 && Math.cos(camera.pitch) > 0.2) {
    const top = projectPoint(camera, [x0, y0, 0]);
    const bottom = projectPoint(camera, [x0, y0, options.depth]);
    context.beginPath();
    context.moveTo(top.x, top.y);
    context.lineTo(bottom.x, bottom.y);
    context.moveTo(bottom.x - 4, bottom.y);
    context.lineTo(bottom.x + 4, bottom.y);
    context.stroke();
    context.textAlign = "right";
    context.fillText(String(Number(options.depth.toFixed(2))), bottom.x - 7, bottom.y);
  }
  context.restore();
}

function line(context: CanvasRenderingContext2D, camera: EuiCamera, a: EuiPoint3, b: EuiPoint3) {
  const p = projectPoint(camera, a);
  const q = projectPoint(camera, b);
  context.moveTo(p.x, p.y);
  context.lineTo(q.x, q.y);
}

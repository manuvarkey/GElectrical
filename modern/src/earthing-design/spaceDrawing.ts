// SPDX-License-Identifier: GPL-3.0-or-later
// Drawing of the 3D view on a plain canvas: the layers from the far one to the
// near one, the selected items, and the distances along the edges. What is
// shown and where the camera is come from View3D.vue.
import type { ColoredBand, MapPicture } from "./mapPicture";
import { bandIndex, fenceCrosses, networkColor, outlineColor } from "./plan";
import { elementShape, fromBelow, project, slices, type Camera, type Point3, type SurfacePiece } from "./space";
import type { ElementMesh, LayoutDetail, Outline, OutlineStyle } from "./types";

export interface EdgeMark {
  text: string;
  point: Point3;
}

export interface SpaceScene {
  layout: LayoutDetail;
  camera: Camera;
  /** Size of the canvas (pixels). */
  width: number;
  height: number;
  /** Style of the view, for the colours of the theme and the font. */
  style: CSSStyleDeclaration;
  /** Area shown on the ground (m). */
  area: readonly [x0: number, y0: number, x1: number, y1: number];
  /** Lowest point of the electrodes (m, not above 0). */
  lowest: number;
  /** Distances along two edges of the ground, and the depth. */
  marks: { x: EdgeMark[]; y: EdgeMark[]; z: EdgeMark[] };
  styles: OutlineStyle[];
  /** Voltage map, and its surface from the back to the front. */
  picture: MapPicture | null;
  pieces: SurfacePiece[];
  /** Contour lines on the surface. */
  lines: boolean;
  grid: boolean;
  /** Elements of the calculation; null if they are not shown. */
  mesh: ElementMesh | null;
  densityBands: ColoredBand[] | null;
  /** Uids of the selected items. */
  selection: string[];
}

/** The value of a design token; "var(--name)" and "--name" are accepted. */
function color(style: CSSStyleDeclaration, token: string): string {
  return style.getPropertyValue(token.replace(/^var\(|\)$/g, "")).trim();
}

export function drawSpace(context: CanvasRenderingContext2D, scene: SpaceScene) {
  const { width, height } = scene;
  const style = scene.style;
  const { layout, camera: view, area, lowest } = scene;
  const at = (point: Point3) => project(view, point);
  const line = (points: Point3[], close = false) => {
    context.beginPath();
    points.forEach((point, index) => {
      const { x, y } = at(point);
      if (index) context.lineTo(x, y);
      else context.moveTo(x, y);
    });
    if (close) context.closePath();
  };
  context.fillStyle = color(style, "--eui-schematic-background");
  context.fillRect(0, 0, width, height);
  context.lineJoin = context.lineCap = "round";

  // Step 1: the layers, from the far one to the near one
  const layers = [electrodes, elements, ground, outlines, voltage];
  for (const layer of fromBelow(view) ? [...layers].reverse() : layers) {
    context.save();
    layer();
    context.restore();
  }

  function electrodes() {
    context.lineWidth = scene.mesh ? 1.2 : 2.5;
    for (const item of layout.electrodes) {
      context.strokeStyle = context.fillStyle = color(style, networkColor(layout, item.network));
      for (const [x1, y1, z1, x2, y2, z2] of item.shape.lines) {
        line([
          [x1, y1, z1],
          [x2, y2, z2],
        ]);
        context.stroke();
      }
      for (const corners of item.shape.plates) {
        line(corners, true);
        context.globalAlpha = 0.35;
        context.fill();
        context.globalAlpha = 1;
        context.stroke();
      }
    }
  }

  /** Elements of the calculation in the colours of their current density, or of their earth network without currents. */
  function elements() {
    if (!scene.mesh) return;
    const { density, network } = scene.mesh;
    const bands = density && scene.densityBands;
    const hues = new Map(layout.networks.map(({ uid }) => [uid, color(style, networkColor(layout, uid))]));
    // The thin edge shows the division, and keeps light colours apart from the background
    const edge = color(style, "--eui-text-muted");
    context.lineWidth = 0.5;
    network.forEach((uid, index) => {
      const points = elementShape(scene.mesh!, index, view);
      context.fillStyle = bands ? bands[bandIndex(bands, density[index]!)]!.color : hues.get(uid)!;
      context.beginPath();
      points.forEach(({ x, y }, k) => (k ? context.lineTo(x, y) : context.moveTo(x, y)));
      context.closePath();
      context.fill();
      context.strokeStyle = edge;
      context.stroke();
    });
  }

  function ground() {
    const [x0, y0, x1, y1] = area;
    line(
      [
        [x0, y0, 0],
        [x1, y0, 0],
        [x1, y1, 0],
        [x0, y1, 0],
      ],
      true,
    );
    context.fillStyle = color(style, "--eui-schematic-grid");
    context.globalAlpha = 0.35;
    context.fill();
    context.globalAlpha = 1;
    context.lineWidth = 0.7;
    context.strokeStyle = color(style, "--eui-schematic-inactive");
    context.stroke();
    if (!scene.grid) return;
    context.strokeStyle = color(style, "--eui-border");
    const step = [1, 5, 10, 50, 100].find((value) => (x1 - x0 + y1 - y0) / value <= 60) ?? 500;
    for (let x = Math.ceil(x0 / step) * step; x <= x1; x += step) {
      line([
        [x, y0, 0],
        [x, y1, 0],
      ]);
      context.stroke();
    }
    for (let y = Math.ceil(y0 / step) * step; y <= y1; y += step) {
      line([
        [x0, y, 0],
        [x1, y, 0],
      ]);
      context.stroke();
    }
  }

  function outlines() {
    for (const item of layout.outlines) {
      context.strokeStyle = context.fillStyle = color(style, outlineColor(item.kind));
      const points = item.points.map(([x, y]): Point3 => [x, y, 0]);
      hatch(item);
      context.lineWidth = 1.6;
      context.setLineDash(item.kind === "area" ? [5, 4] : []);
      line(points, item.kind !== "fence");
      context.stroke();
      context.setLineDash([]);
      if (item.kind !== "fence") continue;
      const crosses = fenceCrosses(
        item.points.map(([x, y]) => ({ x, y })),
        28 / view.scale,
        3.5 / view.scale,
      );
      for (const [a, b] of crosses) {
        line([
          [a.x, a.y, 0],
          [b.x, b.y, 0],
        ]);
        context.stroke();
      }
    }
  }

  /** The hatching of the plan, on the ground. */
  function hatch(item: Outline) {
    const angles = scene.styles.find((s) => s.kind === item.kind)?.hatch ?? [];
    if (!angles.length) return;
    const xs = item.points.map((p) => p[0]);
    const ys = item.points.map((p) => p[1]);
    const middle = [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2] as const;
    const radius = Math.hypot(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) / 2;
    const gap = Math.max(9 / view.scale, radius / 150);
    context.save();
    line(
      item.points.map(([x, y]): Point3 => [x, y, 0]),
      true,
    );
    context.globalAlpha = 0.07;
    context.fill();
    context.clip();
    context.globalAlpha = 0.55;
    context.lineWidth = 0.9;
    for (const angle of angles) {
      const cos = Math.cos((angle * Math.PI) / 180);
      const sin = Math.sin((angle * Math.PI) / 180);
      const spot = (along: number, across: number): Point3 => [
        middle[0] + along * cos - across * sin,
        middle[1] + along * sin + across * cos,
        0,
      ];
      for (let across = Math.ceil(-radius / gap) * gap; across <= radius; across += gap) {
        line([spot(-radius, across), spot(radius, across)]);
        context.stroke();
      }
    }
    context.restore();
  }

  /** The voltage above the ground, divided at the edges of the colours. */
  function voltage() {
    const picture = scene.picture;
    if (!picture) return;
    const ink = color(style, "--eui-text");
    context.globalAlpha = 0.82;
    for (const piece of scene.pieces)
      for (const part of slices(piece, picture.bands)) {
        context.lineWidth = 0.5;
        context.fillStyle = context.strokeStyle = picture.bands[part.band]!.color;
        line(part.points, true);
        context.fill();
        context.stroke();
        if (!scene.lines || !part.line) continue;
        context.strokeStyle = ink;
        context.lineWidth = 1;
        line(part.line);
        context.stroke();
      }
  }

  // Step 2: selected items, over everything else so that they can be found:
  // a wide band in the colour of the selection, and the item in its own colour
  const selected = color(style, "--eui-schematic-selected");
  const mark = (points: Point3[], close: boolean, own: string) => {
    line(points, close);
    context.strokeStyle = selected;
    context.lineWidth = 10;
    context.globalAlpha = 0.5;
    context.stroke();
    context.strokeStyle = color(style, own);
    context.lineWidth = 2.5;
    context.globalAlpha = 1;
    context.stroke();
  };
  for (const item of layout.electrodes.filter((e) => scene.selection.includes(e.uid))) {
    for (const [x1, y1, z1, x2, y2, z2] of item.shape.lines)
      mark(
        [
          [x1, y1, z1],
          [x2, y2, z2],
        ],
        false,
        networkColor(layout, item.network),
      );
    for (const corners of item.shape.plates) mark(corners, true, networkColor(layout, item.network));
  }
  for (const item of layout.outlines.filter((o) => scene.selection.includes(o.uid)))
    mark(
      item.points.map(([x, y]): Point3 => [x, y, 0]),
      item.kind !== "fence",
      outlineColor(item.kind),
    );

  // Step 3: distances along the edges of the ground, and the depth
  const [x0, y0, x1, y1] = area;
  const centre = at([(x0 + x1) / 2, (y0 + y1) / 2, 0]);
  context.fillStyle = context.strokeStyle = color(style, "--eui-text");
  context.lineWidth = 1;
  context.font = `11px ${style.getPropertyValue("--gel-drawing-font") || "osifont"}, osifont, ${style.fontFamily}`;
  context.textAlign = "center";
  context.textBaseline = "middle";
  const label = (point: Point3, text: string) => {
    // Outwards from the middle of the ground
    const { x, y } = at(point);
    const length = Math.hypot(x - centre.x, y - centre.y) || 1;
    const [dx, dy] = [(x - centre.x) / length, (y - centre.y) / length];
    context.beginPath();
    context.moveTo(x, y);
    context.lineTo(x + 5 * dx, y + 5 * dy);
    context.stroke();
    context.fillText(text, x + 16 * dx, y + 13 * dy);
  };
  for (const mark of scene.marks.x) label(mark.point, mark.text);
  for (const mark of scene.marks.y) label(mark.point, mark.text);
  if (lowest < 0 && Math.cos(view.pitch) > 0.2) {
    line([
      [x0, y0, 0],
      [x0, y0, lowest],
    ]);
    context.stroke();
    for (const mark of scene.marks.z) label(mark.point, mark.text);
  }
  context.font = `bold ${context.font}`;
  label([x1, y0, 0], "X (m)");
  label([x0, y1, 0], "Y (m)");
}

// SPDX-License-Identifier: GPL-3.0-or-later
// What the 3D view of an earthing layout draws, as layers of EuiSpaceView:
// electrodes and the elements of the calculation below the ground, outlines
// and the voltage surface above it, and the selection on top. The ground, its
// grid and axes, the camera and the order of the layers are EuiSpaceView's.
import type { EuiCamera, EuiPoint3, EuiSpaceLayer } from "@kavilgroup/engineering-ui/drawing";
import { projectPoint } from "@kavilgroup/engineering-ui/drawing";
import type { ColoredBand, MapPicture } from "./mapPicture";
import { bandIndex, fenceTicks, networkColor, outlineLineColor } from "./plan";
import { elementShape, slices, type SurfacePiece } from "./space";
import type { ElementMesh, LayoutDetail, Outline, OutlineStyle } from "./types";

export interface SpaceScene {
  layout: LayoutDetail;
  /** Style of the view, for the colours of the theme. */
  style: CSSStyleDeclaration;
  styles: OutlineStyle[];
  /** Outlines as thin lines only, without filling and fence posts. */
  plain: boolean;
  /** Voltage map, and its surface from the back to the front. */
  picture: MapPicture | null;
  pieces: SurfacePiece[];
  /** Contour lines on the surface. */
  lines: boolean;
  /** Elements of the calculation; null if they are not shown. */
  mesh: ElementMesh | null;
  densityBands: ColoredBand[] | null;
  /** Uids of the selected items. */
  selection: string[];
}

/** Posts of a fence are marked when they are at least this far apart on the screen (px), every `POST_GAP` m. */
const POSTS = 14;
const POST_GAP = 2.5;
/** Largest size of the symbol of an outline on the ground (m). */
const SYMBOL_SIZE = 1.5;

/** The value of a design token; "var(--name)" and "--name" are accepted. */
function color(style: CSSStyleDeclaration, token: string): string {
  return style.getPropertyValue(token.replace(/^var\(|\)$/g, "")).trim();
}

/** The layers of a scene, in the order of EuiSpaceView. */
export function spaceLayers(scene: SpaceScene): EuiSpaceLayer[] {
  const layer = (id: string, level: EuiSpaceLayer["level"], name: keyof ReturnType<typeof painter>): EuiSpaceLayer => ({
    id,
    level,
    draw: (context, camera) => painter(context, camera, scene)[name](),
  });
  return [
    layer("electrodes", "below", "electrodes"),
    layer("elements", "below", "elements"),
    layer("outlines", "above", "outlines"),
    layer("voltage", "above", "voltage"),
    layer("selection", "top", "selection"),
  ];
}

/** The drawing functions of the layers for one camera. */
function painter(context: CanvasRenderingContext2D, view: EuiCamera, scene: SpaceScene) {
  const { layout, style } = scene;
  const at = (point: EuiPoint3) => projectPoint(view, point);
  const line = (points: EuiPoint3[], close = false) => {
    context.beginPath();
    points.forEach((point, index) => {
      const { x, y } = at(point);
      if (index) context.lineTo(x, y);
      else context.moveTo(x, y);
    });
    if (close) context.closePath();
  };
  return { electrodes, elements, outlines, voltage, selection };

  function electrodes() {
    // The elements stand for the electrodes: a line of the electrode would hide their colours
    if (scene.mesh) return;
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

  /** Outlines on the ground, as on the plan: a thin line with a faint filling and hatching, the symbol of the kind
   *  flat on the ground, and a fence with marks of its posts. */
  function outlines() {
    // Over colours of a map or of the current density the outlines are neutral, as on the plan
    const neutral = scene.plain || !!scene.picture || !!scene.densityBands;
    for (const item of layout.outlines) {
      context.strokeStyle = context.fillStyle = color(style, outlineLineColor(layout, item, neutral));
      const points = item.points.map(([x, y]): EuiPoint3 => [x, y, 0]);
      const fence = item.kind === "fence";
      if (!fence && !scene.plain) hatch(item);
      context.setLineDash(item.kind === "area" ? [5, 4] : []);
      context.lineWidth = fence ? 1.5 : 1;
      line(points, !fence);
      context.stroke();
      context.setLineDash([]);
      if (fence && !scene.plain && POST_GAP * view.scale >= POSTS) {
        context.lineWidth = 1;
        for (const [a, b] of fenceTicks(
          item.points.map(([x, y]) => ({ x, y })),
          POST_GAP,
          3.5 / view.scale,
        )) {
          line([
            [a.x, a.y, 0],
            [b.x, b.y, 0],
          ]);
          context.stroke();
        }
      }
      if (!fence && !scene.plain) symbol(item);
    }
  }

  /** The faint filling and hatching of the plan, on the ground. */
  function hatch(item: Outline) {
    const xs = item.points.map((p) => p[0]);
    const ys = item.points.map((p) => p[1]);
    const middle = [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2] as const;
    const radius = Math.hypot(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) / 2;
    const gap = Math.max(9 / view.scale, radius / 150);
    context.save();
    line(
      item.points.map(([x, y]): EuiPoint3 => [x, y, 0]),
      true,
    );
    context.globalAlpha = 0.07;
    context.fill();
    context.clip();
    context.globalAlpha = 0.25;
    context.lineWidth = 0.9;
    for (const angle of scene.styles.find((s) => s.kind === item.kind)?.hatch ?? []) {
      const cos = Math.cos((angle * Math.PI) / 180);
      const sin = Math.sin((angle * Math.PI) / 180);
      const spot = (along: number, across: number): EuiPoint3 => [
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

  /**
   * The symbol of the kind of an outline, lying flat on the ground inside its upper left corner, in muted colour.
   * Its size is in metres, so it turns and shrinks with the view and does not stand out. The projection is
   * parallel, so the ground is drawn with one linear transform of the canvas.
   */
  function symbol(item: Outline) {
    const shape = scene.styles.find((s) => s.kind === item.kind)?.symbol;
    if (!shape || typeof Path2D === "undefined") return;
    const xs = item.points.map((p) => p[0]);
    const ys = item.points.map((p) => p[1]);
    const side = Math.min(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
    const size = Math.min(SYMBOL_SIZE, side / 3);
    // Too small on the screen to be read
    if (size * view.scale < 8) return;
    const inset = size / 4;
    const x = Math.min(...xs) + inset;
    const y = Math.max(...ys) - inset;
    // Symbol units: 24 across, y downwards; on the ground y is upwards
    const origin = at([x, y, 0]);
    const across = at([x + size / 24, y, 0]);
    const down = at([x, y - size / 24, 0]);
    context.save();
    context.transform(
      across.x - origin.x,
      across.y - origin.y,
      down.x - origin.x,
      down.y - origin.y,
      origin.x,
      origin.y,
    );
    context.strokeStyle = color(style, "--eui-text-muted");
    context.globalAlpha = 0.8;
    context.lineWidth = 1.6;
    context.stroke(new Path2D(shape));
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

  /** Selected items, over everything else so that they can be found: a wide band in the colour of the selection,
   *  and the item in its own colour. */
  function selection() {
    const selected = color(style, "--eui-schematic-selected");
    const mark = (points: EuiPoint3[], close: boolean, own: string) => {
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
        item.points.map(([x, y]): EuiPoint3 => [x, y, 0]),
        item.kind !== "fence",
        outlineLineColor(layout, item, false),
      );
  }
}

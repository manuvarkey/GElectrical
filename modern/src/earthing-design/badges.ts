// SPDX-License-Identifier: GPL-3.0-or-later
// Badges of the plan and the 3D view.
import type { EuiPoint } from "@kavilgroup/engineering-ui/drawing";
import type { MapPicture } from "./mapPicture";
import { networkColor, rounded, short } from "./plan";
import type { LayoutDetail, OutlineStyle, PlanPoint } from "./types";

export interface ViewBadge {
  key: string;
  /** Place on the screen (px). */
  x: number;
  y: number;
  text: string;
  /** Colour of the frame. */
  color?: string;
  /** SVG path of the symbol of the kind of outline (24 x 24 units), shown in muted colour before the text. */
  symbol?: string;
  /** "outline": muted symbol and name of an outline, without a frame; "electrode": a typed name of an electrode. */
  look?: "outline" | "electrode" | "highest" | "value";
  /** The place is the middle of the badge. */
  centre?: boolean;
}

/** Contour lines shorter than this have no value (px). */
const SHORTEST = 90;

/**
 * Badges of a layout. `place` gives the screen position of a point of the plan
 * (m) with its voltage (V, 0 on the ground); `scale`: pixels for one metre;
 * `plain`: the plain display, without the symbols and names of the outlines;
 * `symbols`: the symbols of buildings, equipment and areas are badges (the 3D
 * view draws them flat on the ground instead).
 */
export function layoutBadges(
  layout: LayoutDetail,
  styles: readonly OutlineStyle[],
  picture: MapPicture | null,
  lines: boolean,
  plain: boolean,
  scale: number,
  place: (point: PlanPoint, voltage: number) => EuiPoint,
  symbols = true,
): ViewBadge[] {
  const badges: ViewBadge[] = [];
  // Step 1: outlines, in muted colour as on a map: the symbol of the kind inside the upper left corner and the
  // typed name after it; a fence only has its name, beside its start. Neither is shown where it does not fit
  for (const item of plain ? [] : layout.outlines) {
    const spots = item.points.map((point) => place(point, 0));
    if (!spots.length) continue;
    if (item.kind === "fence") {
      if (item.name)
        badges.push({ key: item.uid, x: spots[0]!.x + 6, y: spots[0]!.y - 18, text: item.name, look: "outline" });
      continue;
    }
    const xs = spots.map((p) => p.x);
    const width = Math.max(...xs) - Math.min(...xs);
    const symbol = symbols ? styles.find((s) => s.kind === item.kind)?.symbol : undefined;
    const room = width - 8 - (symbol ? SYMBOL : 0);
    const corner = spots.reduce((best, p) => (p.x + p.y < best.x + best.y ? p : best));
    if (item.name && room < textWidth(item.name)) {
      // A typed name that does not fit goes above the outline, the symbol stays inside if it fits
      badges.push({ key: `${item.uid}-name`, x: corner.x, y: corner.y - 16, text: item.name, look: "outline" });
      if (symbol && width >= SYMBOL + 8)
        badges.push({ key: item.uid, x: corner.x + 4, y: corner.y + 3, text: "", symbol, look: "outline" });
    } else if (item.name || (symbol && room >= 0))
      badges.push({ key: item.uid, x: corner.x + 4, y: corner.y + 3, text: item.name, symbol, look: "outline" });
  }
  // Step 2: electrodes that have a name, in a frame of the colour of their earth network. The networks themselves
  // are known by their colours, so their names are not repeated on the drawing
  for (const item of layout.electrodes) {
    const text = String(item.values.name ?? "");
    if (!text) continue;
    const points = [
      ...item.shape.lines.flatMap(([x1, y1, , x2, y2]): PlanPoint[] => [
        [x1, y1],
        [x2, y2],
      ]),
      ...item.shape.plates.flat().map(([x, y]): PlanPoint => [x, y]),
    ].map((point) => place(point, 0));
    const corner = points.reduce((best, p) => (p.x + p.y < best.x + best.y ? p : best));
    badges.push({
      key: item.uid,
      x: corner.x,
      y: corner.y - 8,
      text,
      color: networkColor(layout, item.network),
      look: "electrode",
    });
  }
  if (!picture) return badges;
  // Step 3: the highest voltage, then the values of the contour lines where there is room for them
  if (picture.map.at)
    badges.push({
      key: "highest",
      ...place(picture.map.at, picture.map.max!),
      text: `${short(picture.map.max, 4)} V`,
      look: "highest",
    });
  if (!lines) return badges;
  const taken = badges.map(box);
  for (const line of picture.map.lines) {
    if (line.length * scale < SHORTEST) continue;
    const badge: ViewBadge = {
      key: `line-${line.value}`,
      ...place(line.label, line.value),
      text: `${rounded(line.value)} V`,
      look: "value",
      centre: true,
    };
    const own = box(badge);
    if (taken.some((b) => own[0] < b[2] && b[0] < own[2] && own[1] < b[3] && b[1] < own[3])) continue;
    taken.push(own);
    badges.push(badge);
  }
  return badges;
}

/** Width of the symbol of an outline with its gap (px). */
const SYMBOL = 17;

/** Width of a text on the screen (px), an estimate. */
function textWidth(text: string): number {
  return 6.5 * text.length;
}

/** Room that a badge takes on the screen (px): left, top, right, bottom. The width is an estimate. */
function box(badge: ViewBadge): [number, number, number, number] {
  const width = 8 + 7 * badge.text.length + (badge.symbol ? SYMBOL : 0);
  if (badge.look === "highest") return [badge.x + 8, badge.y - 28, badge.x + 8 + width, badge.y - 6];
  if (badge.look === "electrode") return [badge.x, badge.y - 19, badge.x + width, badge.y];
  if (badge.centre) return [badge.x - width / 2, badge.y - 7, badge.x + width / 2, badge.y + 7];
  return [badge.x, badge.y, badge.x + width, badge.y + 19];
}

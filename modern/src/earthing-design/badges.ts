// SPDX-License-Identifier: GPL-3.0-or-later
// Badges of the plan and the 3D view.
import type { EuiPoint } from "@kavilgroup/engineering-ui/drawing";
import type { MapPicture } from "./mapPicture";
import { networkColor, outlineColor, rounded, short } from "./plan";
import type { LayoutDetail, OutlineStyle, PlanPoint } from "./types";

export interface ViewBadge {
  key: string;
  /** Place on the screen (px). */
  x: number;
  y: number;
  text: string;
  /** Colour of the frame: the earth network, or the kind of outline. */
  color?: string;
  symbol?: string;
  look?: "symbol" | "name" | "network" | "highest" | "value";
  /** The place is the middle of the badge. */
  centre?: boolean;
}

/** Contour lines shorter than this have no value (px). */
const SHORTEST = 90;

/**
 * Badges of a layout. `place` gives the screen position of a point of the plan
 * (m) with its voltage (V, 0 on the ground); `scale`: pixels for one metre.
 */
export function layoutBadges(
  layout: LayoutDetail,
  styles: readonly OutlineStyle[],
  picture: MapPicture | null,
  lines: boolean,
  scale: number,
  place: (point: PlanPoint, voltage: number) => EuiPoint,
): ViewBadge[] {
  const badges: ViewBadge[] = [];
  // Step 1: outlines. The frame has the colour of the earth network that the metal is connected to
  for (const item of layout.outlines) {
    const style = styles.find((s) => s.kind === item.kind);
    const spots = item.points.map((point) => place(point, 0));
    // The corner nearest to the upper left of the screen; a fence is marked at its start
    const corner =
      item.kind === "fence" ? spots[0]! : spots.reduce((best, p) => (p.x + p.y < best.x + best.y ? p : best));
    const inside = item.kind === "fence" ? { x: -9, y: -9 } : { x: 4, y: 4 };
    badges.push({
      key: item.uid,
      x: corner.x + inside.x,
      y: corner.y + inside.y,
      text: item.name,
      symbol: style?.symbol,
      color: item.network ? networkColor(layout, item.network) : outlineColor(item.kind),
      look: item.name ? "name" : "symbol",
    });
  }
  // Step 2: each earth network once, at its first electrode, and electrodes that have a name
  const seen = new Set<string>();
  for (const item of layout.electrodes) {
    const first = !seen.has(item.network);
    seen.add(item.network);
    const network = layout.networks.find((n) => n.uid === item.network)?.name ?? "";
    const text = [first ? network : "", String(item.values.name ?? "")].filter(Boolean).join(" · ");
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
      look: "network",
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

/** Room that a badge takes on the screen (px): left, top, right, bottom. The width is an estimate. */
function box(badge: ViewBadge): [number, number, number, number] {
  const width = 8 + 7 * badge.text.length + (badge.symbol ? 18 : 0);
  if (badge.look === "highest") return [badge.x + 8, badge.y - 28, badge.x + 8 + width, badge.y - 6];
  if (badge.look === "network") return [badge.x, badge.y - 19, badge.x + width, badge.y];
  if (badge.centre) return [badge.x - width / 2, badge.y - 7, badge.x + width / 2, badge.y + 7];
  return [badge.x, badge.y, badge.x + width, badge.y + 19];
}

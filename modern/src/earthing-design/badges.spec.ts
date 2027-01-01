// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { layoutBadges } from "./badges";
import type { MapPicture } from "./mapPicture";
import type { LayoutDetail } from "./types";

const rod = (uid: string, network: string, x: number, name = "") => ({
  uid,
  type: "rod",
  network,
  values: { name },
  shape: { lines: [[x, 0, -0.5, x, 0, -3.5]], plates: [], backfill: null },
});
const layout = {
  networks: [
    { uid: "n1", name: "Main earth" },
    { uid: "n2", name: "Neutral earth" },
  ],
  electrodes: [rod("a", "n1", 0), rod("b", "n1", 5), rod("c", "n1", 9, "Pit 3"), rod("d", "n2", 20)],
  outlines: [
    {
      uid: "o1",
      kind: "building",
      name: "",
      network: null,
      isolated: false,
      points: [
        [30, 0],
        [40, 0],
        [40, 9],
      ],
    },
    {
      uid: "o2",
      kind: "fence",
      name: "West fence",
      network: "n1",
      points: [
        [50, 0],
        [60, 0],
      ],
    },
  ],
} as unknown as LayoutDetail;
const place = ([x, y]: [number, number]) => ({ x: 10 * x, y: -10 * y });

describe("badges of the plan", () => {
  it("shows the symbol of an outline and typed names, but not the names of the networks", () => {
    const styles = [{ kind: "building", name: "Building", symbol: "M0 0", hatch: [] }] as never[];
    const badges = layoutBadges(layout, styles, null, true, false, 10, place);
    expect(badges.map((b) => [b.key, b.text, b.symbol ?? "", b.look])).toEqual([
      ["o1", "", "M0 0", "outline"],
      ["o2", "West fence", "", "outline"],
      ["c", "Pit 3", "", "electrode"],
    ]);
    // The plain display has no symbols and names of outlines; the 3D view draws the symbols itself
    expect(layoutBadges(layout, styles, null, true, true, 10, place).map((b) => b.key)).toEqual(["c"]);
    expect(layoutBadges(layout, styles, null, true, false, 10, place, false).map((b) => b.key)).toEqual(["o2", "c"]);
    // Nothing where the outline is too small for its symbol
    const small = ([x, y]: [number, number]) => ({ x: x / 10, y: -y / 10 });
    expect(layoutBadges(layout, styles, null, true, false, 1, small).map((b) => b.key)).not.toContain("o1");
  });

  it("leaves out contour values without room", () => {
    const line = (value: number, x: number, length: number) => ({ value, path: "", label: [x, 40], length });
    const picture = {
      map: { at: [0, 30], max: 95, lines: [line(10, 80, 50), line(20, 80.5, 50), line(30, 90, 2)] },
    } as unknown as MapPicture;
    const texts = (lines: boolean) =>
      layoutBadges(layout, [], picture, lines, true, 10, place)
        .slice(1)
        .map((b) => b.text);
    // 20 V lies on 10 V, and the line of 30 V is short
    expect(texts(true)).toEqual(["95.00 V", "10 V"]);
    expect(texts(false)).toEqual(["95.00 V"]);
  });
});

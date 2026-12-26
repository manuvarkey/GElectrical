// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { profileChart } from "./profile";
import type { LayoutDetail, VoltageProfile } from "./types";

const layout = {
  networks: [{ uid: "n1", name: "Main earth" }],
  electrodes: [{ uid: "e1", title: "Mesh", network: "n1" }],
  outlines: [
    { uid: "b", kind: "building", name: "" },
    { uid: "f", kind: "fence", name: "West fence" },
  ],
} as unknown as LayoutDetail;

const result = {
  distance: [0, 5, 10],
  potential: [100, 300, 200],
  touch: [400, 200, 300],
  step: [20, 60, 30],
  network: "n1",
  limits: { touch: 199, step: null, note: "" },
  crossings: {
    electrodes: [{ uid: "e1", at: 2 }],
    outlines: [
      { uid: "f", from: 1, to: 1 },
      { uid: "b", from: 4, to: 8 },
    ],
  },
} as unknown as VoltageProfile;

describe("chart of the voltages along a line", () => {
  it("has the three voltages, a limit line where there is a limit, and the places along the line", () => {
    const chart = profileChart(
      result,
      layout,
      [{ kind: "building", name: "Building" }] as never[],
      "Main earth",
      (c) => (c === "var(--eui-chart-1)" ? "#2563eb" : c),
    );
    expect(chart.series.map((item) => [item.id, item.role ?? "curve"])).toEqual([
      ["potential", "curve"],
      ["touch", "curve"],
      ["step", "curve"],
      ["touch-limit", "reference"],
    ]);
    expect(chart.series[3]!.points).toEqual([
      [0, 199],
      [10, 199],
    ]);
    // An electrode in the colour of its network, a fence as a mark, a building as a span with the name of its kind
    expect(chart.marks).toEqual([
      { id: "e0", label: "Mesh", value: 2, color: "#2563eb" },
      { id: "o0", label: "West fence", value: 1 },
    ]);
    expect(chart.spans).toEqual([{ id: "o1", label: "Building", from: 4, to: 8 }]);
    expect(chart.length).toBe(10);
    expect(chart.top).toBeCloseTo(440);
  });
});

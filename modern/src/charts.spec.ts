// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { coordinationData, coordinationGroups, coordinationKey, isResultGraph, resultGraphAxes } from "./charts";
import type { CoordinationGraph } from "./services/types";

describe("result graphs (C05)", () => {
  it("recognises time-series graph results", () => {
    const value = ["[1 | μ: 2 | 3]", [{ mode: 1, title: "P", xval: [0, 1], yval: [1, 3] }]];
    expect(isResultGraph({ type: "graph", value })).toBe(true);
    expect(isResultGraph({ type: "float", value: 1 })).toBe(false);
    expect(isResultGraph({ type: "graph", value: "text" })).toBe(false);
  });

  it("takes labels and limits from the graph options", () => {
    const axes = resultGraphAxes({
      x_limits: [0, 23, 1],
      y_limits: [0.9, 1.1, 0.1],
      x_label: "Time (Hr)",
      y_label: "Voltage (pu)",
    });
    expect(axes.x).toEqual({ label: "Time (Hr)", unit: "", range: [0, 23] });
    expect(axes.y).toEqual({ label: "Voltage (pu)", unit: "", range: [0.9, 1.1] });
  });
});

describe("coordination curve list", () => {
  const model = (title: string, xval = [1, 2]) => ({ mode: 1, title, xval, yval: [10, 1] });
  const graph = {
    title: "Line protection",
    x_limits: [1, 1e5],
    y_limits: [0.01, 1e4],
    x_label: "",
    y_label: "",
    items: [
      { role: "device", uid: "a", curve: "pcurve_l", model: model("Q1 - L") },
      { role: "damage", uid: "b", curve: "dcurve", model: model("W1 - Damage") },
      { role: "starting", uid: "b", curve: "dcurve", model: model("", []) },
      {
        role: "limit",
        uid: null,
        curve: null,
        model: { ...model("Max disc. time = 5 s"), xval: [1e-8, 1e8], yval: [5, 5] },
      },
      {
        role: "fault-sym-max",
        uid: "N[x]",
        curve: null,
        model: { ...model("N1 Isc sym max = 9 kA"), xval: [9e3, 9e3] },
      },
      {
        role: "fault-lg-max",
        uid: "N[x]",
        curve: null,
        model: { ...model("N1 Isc L-G max = 7 kA"), xval: [7e3, 7e3] },
        hidden: true,
      },
    ],
  } as unknown as CoordinationGraph;

  it("groups curves by element and node, without empty curves", () => {
    const groups = coordinationGroups(graph, { a: "Q1 (Circuit Breaker)", "N[x]": "Node 1" });
    expect(groups.map((g) => [g.label, g.curves.map((c) => c.label)])).toEqual([
      ["Q1 (Circuit Breaker)", ["Q1 - L"]],
      ["b", ["W1 - Damage"]],
      ["Limits", ["Max disc. time = 5 s"]],
      ["Node 1", ["N1 Isc sym max = 9 kA", "N1 Isc L-G max = 7 kA"]],
    ]);
    expect(groups[3]!.curves.map((c) => c.hidden)).toEqual([false, true]);
  });

  it("draws the selectivity limit Is as a limit on the current axis", () => {
    const withIs = {
      ...graph,
      items: [
        ...graph.items,
        {
          role: "selectivity-limit",
          uid: "a",
          curve: null,
          model: { ...model("Is (Q1) = 3.59 kA, partial (Peak)"), xval: [3590, 3590] },
        },
      ],
    } as unknown as CoordinationGraph;
    const marker = coordinationData(withIs).markers.at(-1)!;
    expect([marker.label, marker.role, marker.axis, marker.value]).toEqual([
      "Is (Q1) = 3.59 kA, partial (Peak)",
      "limit",
      "x",
      3590,
    ]);
  });

  it("draws a let-through graph with its own axes, device curves and level lines", () => {
    const energy = {
      title: "Let-through energy",
      x_limits: [100, 200000],
      y_limits: [100, 1e10],
      x_label: "PROSPECTIVE CURRENT IN AMPERES",
      y_label: "I2t IN A2S",
      axes: { x: { label: "Prospective current", unit: "A" }, y: { label: "Let-through I²t", unit: "A²s" } },
      items: [
        {
          role: "let-through",
          uid: "a",
          curve: "pcurve_l",
          model: { mode: 0, title: "I²t Q2", xval: [1000, 10000], yval: [1e4, 1e5] },
        },
        {
          role: "withstand",
          uid: "b",
          curve: null,
          model: { ...model("k²S² phase W2 = 82,700 A²s"), yval: [82656, 82656] },
        },
        {
          role: "pre-arcing",
          uid: "c",
          curve: null,
          model: { ...model("Pre-arcing I²t F1 = 9,000 A²s"), yval: [9000, 9000] },
        },
      ],
    } as unknown as CoordinationGraph;
    const data = coordinationData(energy);
    expect([data.x.label, data.y.label, data.y.unit, data.y.range]).toEqual([
      "Prospective current",
      "Let-through I²t",
      "A²s",
      [100, 1e10],
    ]);
    expect(data.series.map((s) => [s.label, s.role, s.points])).toEqual([
      [
        "I²t Q2",
        "curve",
        [
          [1000, 1e4],
          [10000, 1e5],
        ],
      ],
    ]);
    expect(data.markers.map((m) => [m.role, m.axis, m.value])).toEqual([
      ["limit", "y", 82656],
      ["limit", "y", 9000],
    ]);
  });

  it("draws the prospective reference line as a dotted series", () => {
    const peak = {
      title: "Cut-off peak",
      x_limits: [10, 200000],
      y_limits: [10, 500000],
      x_label: "PROSPECTIVE CURRENT IN AMPERES",
      y_label: "PEAK CURRENT IN AMPERES",
      items: [
        {
          role: "prospective",
          uid: null,
          curve: null,
          model: { mode: 0, title: "Prospective peak (n × √2 × Ik)", xval: [10, 200000], yval: [19.9, 622254] },
        },
      ],
    } as unknown as CoordinationGraph;
    const data = coordinationData(peak);
    expect(data.series.map((s) => [s.label, s.role, s.points.length])).toEqual([
      ["Prospective peak (n × √2 × Ik)", "starting", 2],
    ]);
    expect(data.markers).toEqual([]);
  });

  it("lists the prospective line of each voltage on its own", () => {
    const line = (title: string) => ({
      role: "prospective",
      uid: null,
      curve: null,
      model: { mode: 0, title, xval: [10, 200000], yval: [19.9, 622254] },
    });
    const peak = {
      ...graph,
      items: [line("Prospective peak at 11 kV"), line("Prospective peak at 0.415 kV")],
    } as unknown as CoordinationGraph;
    expect(coordinationGroups(peak)[0]!.curves.map((c) => c.label)).toEqual([
      "Prospective peak at 11 kV",
      "Prospective peak at 0.415 kV",
    ]);
    expect(coordinationData(peak, new Set([coordinationKey(peak.items[0]!)])).series.map((s) => s.label)).toEqual([
      "Prospective peak at 0.415 kV",
    ]);
  });

  it("leaves hidden curves out of the plot", () => {
    const all = coordinationData(graph);
    expect([all.bands.length, all.series.length, all.markers.length]).toEqual([1, 1, 3]);
    const hidden = new Set([0, 4, 5].map((i) => coordinationKey(graph.items[i]!)));
    const some = coordinationData(graph, hidden);
    expect([some.bands.length, some.series.length, some.markers.map((m) => m.label)]).toEqual([
      0,
      1,
      ["Max disc. time = 5 s"],
    ]);
  });
});

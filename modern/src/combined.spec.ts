// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import {
  checkId,
  checkName,
  checkReadout,
  checkVerdict,
  combinedData,
  combinedGraph,
  studyGroups,
  studyNote,
  studyPanels,
} from "./combined";
import type { Coordination, CoordinationItem, Study, StudyCheck, StudyStrip } from "./services/types";

const item = (role: CoordinationItem["role"], uid: string | null, title: string, x: number[], y: number[]) =>
  ({
    role,
    uid,
    curve: role === "device" ? "pcurve_l" : null,
    model: { mode: 0, title, xval: x, yval: y },
  }) as CoordinationItem;

const graph = (items: CoordinationItem[], label: string, unit: string) => ({
  title: "Line protection",
  x_limits: [1, 1e5],
  y_limits: [0.01, 3600],
  x_label: "",
  y_label: "",
  axes: { x: { label: "Current", unit: "A" }, y: { label, unit } },
  items,
});

// An HV fuse F1 (11 kV) above a breaker Q1 and a cable W1 (0.4 kV), drawn at 0.4 kV
const view: Coordination = {
  graphs: {
    line: graph(
      [
        item("device", "f", "F1 - L", [2750, 27500, 27500], [100, 0.01, 0.1]),
        item("device", "q", "Q1 - L", [100, 1000, 1000], [100, 0.01, 0.1]),
        item("damage", "w", "W1", [200, 9000], [1000, 0.01]),
        item("starting", "w", "", [], []),
        item("limit", null, "Max disc. time = 5 s", [1e-8, 1e8], [5, 5]),
        item("fault-sym-max", "N[1]", "Isc sym max", [6000, 6000], [1e-8, 1e8]),
        item("selectivity-limit", "q", "Is Q1", [4000, 4000], [1e-8, 1e8]),
      ],
      "Time",
      "s",
    ),
    energy: graph(
      [
        item("let-through", "q", "I²t Q1", [1000, 10000], [1e4, 1e5]),
        item("withstand", "w", "k²S² phase W1 = 127,000 A²s", [1e-8, 1e8], [1.27e5, 1.27e5]),
        item("withstand", "w", "k²S² PE W1 = 1,000 A²s", [1e-8, 1e8], [1e3, 1e3]),
        item("prospective", null, "Prospective I²t", [10, 1e5], [1, 1e8]),
      ],
      "Let-through I²t",
      "A²s",
    ),
  },
  tabs: [],
  labels: { f: "F1 (Fuse)", q: "Q1 (Circuit Breaker)", w: "W1 (Cable)" },
  voltages: [11, 0.4],
  base_kv: 0.4,
};

const strip = (values: Partial<StudyStrip>): StudyStrip => ({
  fault: "max",
  share: 1,
  vn_kv: 0.4,
  i_max_a: 6000,
  is_a: null,
  ik_min_a: null,
  intervals: [],
  readout: null,
  ...values,
});
const check = (values: Partial<StudyCheck>): StudyCheck => ({
  group: "selectivity",
  device: "f",
  element: "q",
  status: "passed",
  result: "Total",
  reason: "",
  rules: [],
  panels: ["time"],
  strips: [],
  levels: [],
  ...values,
});

const partial = check({
  status: "warning",
  result: "Partial",
  strips: [
    strip({
      fault: "lg",
      share: 0.5,
      is_a: 4000,
      ik_min_a: 300,
      intervals: [
        { i_lo: 100, i_hi: 4000, status: "selective", method: "Curves" },
        { i_lo: 4000, i_hi: 6000, status: "not_proven", method: "No maker data" },
      ],
      readout: {
        current_a: [100, 1000, 6000],
        clear_s: [100, 0.1, 0.02],
        trip_s: [null, 5, 0.3],
        time_margin_s: [null, 4.9, 0.28],
      },
    }),
  ],
});
const cable = check({
  group: "protection",
  device: "q",
  element: "w",
  status: "failed",
  result: "",
  panels: ["time", "energy"],
  strips: [strip({ intervals: [{ i_lo: 200, i_hi: 6000, status: "not_protected", method: "Energy" }] })],
  levels: [{ uid: "w", panel: "energy", vn_kv: 0.4, i_lo: 1000, i_hi: 6000 }],
});
const study: Study = {
  state: "current",
  checks: [partial, cable],
  ranges: [
    { uid: "f", vn_kv: 11, ik_max_a: 20000, ik_min_a: null, isc_a: 40000 },
    { uid: "q", vn_kv: 0.4, ik_max_a: 6000, ik_min_a: 300, isc_a: 10000 },
  ],
  refs: { f: "F1", q: "Q1", w: "W1" },
};

describe("combined coordination view", () => {
  it("opens the panels that the checks use, and lets the user change them", () => {
    expect([...studyPanels(study)]).toEqual(["time", "energy"]);
    expect(combinedData(view, study).panels.map((panel) => panel.id)).toEqual(["time", "energy"]);
    expect(combinedData(view, study, { panels: { energy: false } }).panels.map((panel) => panel.id)).toEqual(["time"]);
    expect(combinedData(view, null).panels.map((panel) => panel.id)).toEqual(["time"]);
  });

  it("draws a second faint curve for a line to ground fault, and fades above the largest fault", () => {
    const [time] = combinedData(view, study).panels;
    expect(time!.bands.map((band) => [band.group, band.points[0]![0], !!band.faint])).toEqual([
      ["f", 2750, false],
      ["f", 5500, true],
      ["q", 100, false],
    ]);
    // 20 kA at 11 kV is 550 kA at 0.4 kV
    expect(time!.bands[0]!.fadeFrom).toBeCloseTo(550000);
    expect(time!.bands[2]!.fadeFrom).toBe(6000);
    expect(time!.markers.map((marker) => [marker.axis, marker.value])).toEqual([
      ["y", 5],
      ["x", 6000],
    ]);
  });

  it("draws a limit only over the currents at which a check uses it", () => {
    const energy = combinedData(view, study).panels[1]!;
    expect(energy.levels!.map(({ value, from, to }) => ({ value, from, to }))).toEqual([
      { value: 1.27e5, from: 1000, to: 6000 },
    ]);
    expect(energy.y.range).toEqual([1e4, 1e6]);
    const unused = combinedData(view, null, { panels: { energy: true } }).panels[1]!;
    expect(unused.levels).toEqual([]);
  });

  it("names the strips with the verdict, the fault and the reason", () => {
    const { rows } = combinedData(view, study);
    expect(rows.map((row) => row.label)).toEqual([
      "Selectivity",
      "F1 → Q1, line to ground fault: Partial selectivity to 4 kA, faults to 6 kA, overload to 300 A",
      "Protection",
      "Q1 → W1: Not protected, faults to 6 kA",
      "Fault currents at each device (smallest to largest)",
      "F1: smallest not known to 20 kA",
      "Q1: 300 A to 6 kA",
    ]);
    expect(rows[1]!.intervals!.map((part) => [part.tone, part.label])).toEqual([
      ["ok", "Selective"],
      ["unknown", "Not proven: No maker data"],
    ]);
    expect(rows[1]!.marks).toEqual([4000]);
    expect(combinedData(view, study, { open: new Set(["protection"]) }).rows[0]!.label).toBe("Protection");
  });

  it("moves the currents of the checks to the voltage of the curves", () => {
    const high = combinedData({ ...view, base_kv: 11 }, study);
    expect(high.rows[1]!.intervals![0]!.to).toBeCloseTo((4000 * 0.4) / 11);
    expect(high.x.label).toBe("Current at 11 kV");
    // From the start of the first curve (100 A) to the largest fault (20 kA at 11 kV)
    expect(combinedData(view, study).x.range).toEqual([100, 1e6]);
    // The names keep the values at the element
    expect(high.rows[1]!.label).toContain("to 4 kA");
  });

  it("shades the faults of the selected check and reads its values", () => {
    expect(combinedData(view, study).shade).toBeNull();
    expect(combinedData(view, study, { selected: checkId(partial) }).shade).toEqual({ from: 300, to: 6000 });
    expect(checkReadout(partial, view, study, 990)).toEqual(
      [
        { label: "At Q1, line to ground fault", value: "990 A" },
        { label: "Q1 clears within", value: "0.1 s" },
        { label: "F1 can trip after", value: "5 s" },
        { label: "Time margin", value: "4.9 s" },
      ].slice(1),
    );
    expect(checkReadout(partial, view, study, 100).at(1)).toEqual({
      label: "F1 can trip after",
      value: "does not trip",
    });
    expect(checkReadout(partial, view, study, 50000)).toEqual([]);
    expect(checkReadout(undefined, view, study, 990)).toEqual([]);
  });

  it("groups the checks with their worst status and words", () => {
    expect(studyGroups(study).map((group) => [group.label, group.status])).toEqual([
      ["Selectivity", "warning"],
      ["Protection", "failed"],
    ]);
    expect(checkName(cable, study.refs)).toBe("Q1 → W1");
    expect(checkVerdict(partial)).toBe("Partial selectivity");
    expect(checkVerdict(check({ status: "failed", result: "Not selective" }))).toBe("Not selective");
    expect(checkVerdict(check({ status: "not_checked", result: "" }))).toBe("Not checked");
    expect(checkVerdict(check({ group: "starting", result: "" }))).toBe("Passed");
  });

  it("says what the checks stand on", () => {
    expect(studyNote(study)).toBe("");
    expect(studyNote({ ...study, state: "edited" })).toContain("follow your changes");
    expect(studyNote({ ...study, state: "stale", checks: [] })).toContain("Run the analysis again");
    expect(studyNote({ ...study, state: "none", checks: [] })).toContain("Run the analysis");
    expect(studyNote({ ...study, checks: [] })).toContain("No check between");
  });

  it("lists the curves of every panel once, without the Is markers", () => {
    const titles = combinedGraph(view)!.items.map((entry) => entry.model.title);
    expect(titles).toContain("I²t Q1");
    expect(titles).not.toContain("Is Q1");
    expect(new Set(titles).size).toBe(titles.length);
  });
});

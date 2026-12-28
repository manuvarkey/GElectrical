// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import {
  checkId,
  checkName,
  checkReadout,
  combinedData,
  combinedGraph,
  hasGround,
  studyGroups,
  studyNote,
  studyOf,
  studyPanels,
} from "./combined";
import { coordinationData, coordinationGroups, coordinationKey, withCurves } from "./charts";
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
        { ...item("withstand", "w", "k²S² phase W1 = 127,000 A²s", [1e-8, 1e8], [1.27e5, 1.27e5]), symbol: "k²S² W1" },
        item("withstand-pe", "w", "k²S² PE W1 = 1,000 A²s", [1e-8, 1e8], [1e3, 1e3]),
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
  base_curves_kv: 0.4,
};

const strip = (values: Partial<StudyStrip>): StudyStrip => ({
  fault: "max",
  share: 1,
  vn_kv: 0.4,
  vn_curves_kv: 0.4,
  i_max_a: 6000,
  is_a: null,
  ik_min_a: null,
  intervals: [],
  readout: null,
  ...values,
});
const check = (values: Partial<StudyCheck>): StudyCheck => ({
  group: "selectivity",
  group_label: "Selectivity",
  device: "f",
  element: "q",
  status: "passed",
  result: "Total",
  verdict: "Total selectivity",
  reasons: [],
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
  verdict: "Partial selectivity",
  strips: [
    strip({
      fault: "lg",
      share: 0.5,
      is_a: 4000,
      ik_min_a: 300,
      intervals: [
        { i_lo: 100, i_hi: 4000, status: "selective", method: "Curves", panel: "time" },
        { i_lo: 4000, i_hi: 6000, status: "not_proven", method: "No maker data", panel: "time" },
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
  group_label: "Protection",
  device: "q",
  element: "w",
  status: "failed",
  result: "",
  panels: ["time", "energy"],
  strips: [
    strip({ intervals: [{ i_lo: 200, i_hi: 6000, status: "not_protected", method: "Energy", panel: "energy" }] }),
  ],
  levels: [{ uid: "w", panel: "energy", vn_kv: 0.4, vn_curves_kv: 0.4, i_lo: 1000, i_hi: 6000 }],
});
const study: Study = {
  state: "current",
  checks: [partial, cable],
  ranges: [
    { uid: "f", vn_kv: 11, vn_curves_kv: 11, ik_max_a: 20000, ik_min_a: null, isc_a: 40000 },
    { uid: "q", vn_kv: 0.4, vn_curves_kv: 0.4, ik_max_a: 6000, ik_min_a: 300, isc_a: 10000 },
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
    expect(time!.markers.map((marker) => [marker.axis, marker.value, marker.badge])).toEqual([["y", 5, "5 s"]]);
    expect(combinedData(view, study).markers!.map((marker) => marker.value)).toEqual([6000]);
  });

  it("draws the limits of the checks over their currents, and those of no check not at all", () => {
    const energy = combinedData(view, study).panels[1]!;
    expect(energy.levels!.map(({ value, from, to }) => ({ value, from, to }))).toEqual([
      { value: 1.27e5, from: 1000, to: 6000 },
    ]);
    expect(energy.y.range).toEqual([1e4, 1e6]);
    expect(energy.series.map((curve) => curve.role ?? "curve")).toEqual(["curve", "reference"]);
    const unused = combinedData(view, null, { panels: { energy: true } }).panels[1]!;
    expect(unused.levels).toEqual([]);
  });

  it("has a short name for each bar, with the rest in its read-out", () => {
    const { rows } = combinedData(view, study);
    expect(rows.map((row) => [row.label, row.title, !!row.first])).toEqual([
      ["F1 → Q1", "F1 → Q1, fault of one phase (L-G or L-N)", true],
      ["Q1 → W1", "Q1 → W1", true],
    ]);
    expect(rows[0]!.detail).toEqual([
      { label: "Result", value: "Partial selectivity" },
      { label: "Selectivity limit Is", value: "4 kA" },
      { label: "Faults at Q1", value: "300 A – 6 kA" },
      { label: "Faults at F1 (11 kV)", value: "to 20 kA" },
    ]);
    // The axis is the common one, so the bar starts where the axis does: nothing below it
    expect(rows[0]!.intervals.map((part) => [part.tone, part.label ?? "", part.detail])).toEqual([
      ["ok", "", "Selective"],
      ["unknown", "", "Not proven (No maker data)"],
      ["none", "> Ik max", "Above the largest fault"],
    ]);
    expect(rows[1]!.intervals[0]).toMatchObject({
      tone: "none",
      from: 100,
      to: 200,
      detail: "Below the damage curve of W1",
    });
    expect(rows[0]!.marks).toEqual([4000]);
    expect(combinedData(view, study, { open: new Set(["protection"]) }).rows.map((row) => row.label)).toEqual([
      "Q1 → W1",
    ]);
  });

  it("says that the bar of a line starts at the smallest fault", () => {
    // The first cable is not protected from its smallest fault of 300 A on, the damage curve of the second starts at 500 A
    const at = (ik_min_a: number, i_lo: number) => ({
      ...cable,
      strips: [strip({ ik_min_a, intervals: [{ ...cable.strips[0]!.intervals[0]!, i_lo }] })],
    });
    const { rows } = combinedData(view, { ...study, checks: [at(300, 300), at(300, 500), at(300, 200)] });
    expect(rows.map((row) => [row.intervals[0]!.label ?? "", row.intervals[0]!.detail])).toEqual([
      ["< Ik min", "Below the smallest fault at W1"],
      ["", "Below the damage curve of W1"],
      ["", "Below the damage curve of W1"],
    ]);
  });

  it("tells the two bars of a check behind a transformer apart", () => {
    const parts = partial.strips[0]!.intervals;
    const both = { ...partial, strips: [strip({ fault: "3ph", intervals: parts }), partial.strips[0]!] };
    const { rows } = combinedData(view, { ...study, checks: [both] });
    expect(rows.map((row) => row.label)).toEqual(["F1 → Q1", "L-G, L-N"]);
  });

  it("moves the currents of the checks to the voltage of the curves", () => {
    const high = combinedData({ ...view, base_kv: 11, base_curves_kv: 11 }, study);
    const selective = high.rows[0]!.intervals.find((part) => part.tone === "ok")!;
    expect(selective.to).toBeCloseTo((4000 * 0.4) / 11);
    expect(high.x.label).toBe("Current at 11 kV");
    // From the start of the first curve (100 A) to the largest fault (20 kA at 11 kV)
    expect(combinedData(view, study).x.range).toEqual([100, 1e6]);
    // The read-out keeps the values at the element
    expect(high.rows[0]!.detail![1]!.value).toBe("4 kA");
  });

  it.each([
    // Mains of 0.415 kV above, 0.23 kV behind: [transformer, curves voltage behind, base, its curves voltage]
    ["phase to neutral, 230/230 V", 0.415, 0.415, 0.415],
    ["phase to neutral, 230/230 V", 0.415, 0.23, 0.415],
    ["between phases, 400/230 V", 0.238625, 0.415, 0.415],
    ["between phases, 400/230 V", 0.238625, 0.23, 0.238625],
  ])(
    "places the checks behind a single-phase transformer with the curves: %s, %d kV, base %d kV",
    (_, own, base, on) => {
      const at = own / on; // the factor of the curves in Python
      const behind = { vn_kv: 0.23, vn_curves_kv: own };
      const intervals = [
        { i_lo: 100, i_hi: 990, status: "selective" as const, method: "Curves", panel: "time" as const },
      ];
      const readout = { current_a: [100, 300, 990], clear_s: [5, 1, 0.01] };
      const pair = check({ strips: [strip({ ...behind, fault: "lg", i_max_a: 990, is_a: 500, intervals, readout })] });
      const curve = graph([item("device", "q", "Q1 - L", [100 * at, 990 * at], [5, 0.01])], "Time", "s");
      const data = combinedData(
        { ...view, graphs: { line: curve }, voltages: [0.415, 0.23], base_kv: base, base_curves_kv: on },
        { ...study, checks: [pair], ranges: [{ uid: "q", ...behind, ik_max_a: 990, ik_min_a: null, isc_a: null }] },
        { selected: checkId(pair) },
      );
      const [band] = data.panels[0]!.bands;
      const part = data.rows[0]!.intervals.find((entry) => entry.tone === "ok")!;
      expect([part.from, part.to]).toEqual(band!.points.map(([x]) => x));
      expect(data.panels[0]!.regions).toEqual([{ from: part.from, to: part.to, tone: "ok" }]);
      expect(band!.fadeFrom).toBe(part.to);
      expect(data.markers!.find((marker) => marker.id === "check.max")!.value).toBe(part.to);
      expect(data.rows[0]!.marks).toEqual([500 * at]);
      // No second curve: the whole ratio is in the voltages
      expect(data.panels[0]!.bands).toHaveLength(1);
      // The words keep the real voltage, and the read-out the current at the element
      expect(data.x.label).toBe(`Current at ${base} kV`);
      const lines = checkReadout(pair, { ...view, base_kv: base, base_curves_kv: on }, study, 300 * at);
      expect(lines).toContainEqual({ label: "Q1 clears within", value: "1 s" });
    },
  );

  it("marks and tints the range of the selected check, and reads its values", () => {
    const none = combinedData(view, study);
    expect(none.panels.flatMap((panel) => panel.regions)).toEqual([]);
    expect(none.markers!.map((marker) => marker.id)).not.toContain("check.max");
    const chosen = combinedData(view, study, { selected: checkId(partial) });
    expect(chosen.panels[0]!.regions).toEqual([
      { from: 100, to: 4000, tone: "ok" },
      { from: 4000, to: 6000, tone: "unknown" },
    ]);
    expect(chosen.markers!.flatMap((marker) => marker.badge ?? [])).toEqual([
      "Ik max = 6 kA",
      "Is = 4 kA",
      "Ik min = 300 A",
    ]);
    // Energy decides below the cable: the tint is on that graph, and the damaged sides are filled
    const line = combinedData(view, study, { selected: checkId(cable) });
    expect(line.panels.map((panel) => panel.regions!.length)).toEqual([0, 1]);
    expect(line.panels[0]!.series.find((curve) => curve.role === "damage")!.fill).toBe("above");
    expect(line.panels[1]!.levels![0]!.fill).toBe(true);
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
      value: "no trip",
    });
    expect(checkReadout(partial, view, study, 50000)).toEqual([]);
    expect(checkReadout(undefined, view, study, 990)).toEqual([]);
  });

  it("groups the checks with their worst status", () => {
    expect(studyGroups(study).map((group) => [group.label, group.status])).toEqual([
      ["Selectivity", "warning"],
      ["Protection", "failed"],
    ]);
    expect(checkName(cable, study.refs)).toBe("Q1 → W1");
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

  it("lists each limit of an element apart", () => {
    const cable = coordinationGroups(view.graphs.energy!).find((group) => group.uid === "w")!;
    expect(cable.curves.map((curve) => curve.label.split(" = ")[0])).toEqual(["k²S² phase W1", "k²S² PE W1"]);
    const hidden = withCurves(new Set(["other"]), [cable.curves[1]!.key], false);
    expect(coordinationData(view.graphs.energy!, hidden).markers.map((marker) => marker.badge)).toEqual(["k²S² W1"]);
    expect([...withCurves(hidden, [cable.curves[1]!.key], true)]).toEqual(["other"]);
    // Two limits with one role, on two graphs
    const limit = (symbol: string) => ({ ...item("withstand", "b", symbol, [1, 2], [5, 5]), symbol });
    expect(coordinationKey(limit("Icw²t W5"))).not.toBe(coordinationKey(limit("Ipk W5")));
  });

  it("keeps an element in the legend when its curves are switched off", () => {
    const off = new Set(["q|pcurve_l|device", "q||let-through", "q|null|let-through"]);
    const data = combinedData(view, study, { hidden: off });
    expect(data.groups.map((group) => group.id)).toContain("q");
    expect(data.panels[0]!.bands.map((band) => band.group)).not.toContain("q");
    expect(data.hiddenGroups).toEqual(["q"]);
    expect(combinedData(view, study).hiddenGroups).toEqual([]);
  });
});

describe("ground mode (ADR 0076)", () => {
  const releases: Coordination = {
    ...view,
    graphs: {
      ...view.graphs,
      ground: graph(
        [{ ...item("device", "q", "Q1 - G", [20, 1000], [100, 0.3]), curve: "pcurve_g" } as CoordinationItem],
        "Time",
        "s",
      ),
    },
  };
  const earth: StudyCheck = {
    group: "earth",
    group_label: "Earth fault selectivity",
    device: "f",
    element: "q",
    status: "failed",
    result: "Not selective",
    verdict: "Not selective",
    reasons: [],
    reason: "",
    rules: [],
    panels: ["time"],
    levels: [],
    strips: [
      strip({
        fault: "lg",
        i_max_a: 900,
        ik_min_a: 50,
        intervals: [
          { i_lo: 50, i_hi: 90, status: "no_trip", method: "", panel: "time" },
          { i_lo: 90, i_hi: 900, status: "not_selective", method: "Curves", panel: "time" },
        ],
      }),
    ],
  };
  const line: StudyCheck = {
    ...earth,
    group: "selectivity",
    group_label: "Selectivity",
    result: "Total",
    status: "passed",
  };
  const study: Study = { state: "current", checks: [line, earth], ranges: [], refs: { f: "F1", q: "Q1" } };

  it("is offered only with a ground curve", () => {
    expect(hasGround(view)).toBe(false);
    expect(hasGround(releases)).toBe(true);
  });

  it("keeps the checks of the two modes apart", () => {
    expect(studyOf(study, "line")!.checks).toEqual([line]);
    expect(studyOf(study, "ground")!.checks).toEqual([earth]);
    expect(studyNote(studyOf({ ...study, checks: [line] }, "ground"), "ground")).toContain("ground release");
  });

  it("shows the ground and the line curves on the time panel alone, with the earth fault bars", () => {
    const data = combinedData(releases, study, { mode: "ground", selected: checkId(earth) });
    expect(data.panels.map((panel) => panel.id)).toEqual(["time"]);
    expect(data.panels[0]!.bands.map((band) => band.label)).toEqual(["F1 - L", "Q1 - L", "Q1 - G"]);
    expect(data.rows).toHaveLength(1);
    expect(data.rows![0]!.intervals.map((part) => [part.tone, part.detail])).toEqual([
      ["none", "Below the smallest earth fault"],
      ["none", "Neither device trips"],
      ["bad", "Not selective"],
      ["none", "Above the largest fault"],
    ]);
    expect(data.markers!.map((marker) => marker.id)).toEqual(["check.max", "check.min"]);
    // The line mode does not see the ground curve or the check
    expect(combinedData(releases, study).panels[0]!.bands.map((band) => band.label)).toEqual(["F1 - L", "Q1 - L"]);
  });
});

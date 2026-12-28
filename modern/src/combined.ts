// SPDX-License-Identifier: GPL-3.0-or-later
// Combined coordination view (ADR 0075): puts the graphs of
// protection.coordination and the checks of protection.study into the data of
// EuiStackedLogPlot. Every verdict, limit and value comes from Python; this
// module places currents on the common axis, names what a tooltip shows and
// hides what the user has switched off. The report draws the same data in
// gelectrical/reports/coordinationgraph.py (ADR 0078): keep the two alike.
import {
  formatEngineering,
  type EuiAxisSpec,
  type EuiIntervalTone,
  type EuiLevelLine,
  type EuiMarker,
  type EuiPlotRow,
  type EuiReadoutLine,
  type EuiStackedLogData,
  type EuiStackedPanel,
} from "@kavilgroup/engineering-ui/charts";
import { coordinationKey, graphAxes, itemId, LEVEL_ROLES, modelPoints } from "./charts";
import type {
  Coordination,
  CoordinationGraph,
  CoordinationItem,
  Study,
  StudyCheck,
  StudyPanel,
  StudyStatus,
  StudyStrip,
} from "./services/types";

/** Short names of the y axes: the panels are low. */
const PANEL_NAMES = { time: "Time", energy: "I²t", peak: "Peak" } as const;
/** Graph of protection.coordination for each panel. */
const PANEL_GRAPHS = { time: "line", energy: "energy", peak: "peak" } as const;

const INTERVALS: Record<StudyStrip["intervals"][number]["status"], { tone: EuiIntervalTone; detail: string }> = {
  selective: { tone: "ok", detail: "Selective" },
  not_selective: { tone: "bad", detail: "Not selective" },
  not_proven: { tone: "unknown", detail: "Not proven" },
  no_trip: { tone: "none", detail: "Neither device trips" },
  protected: { tone: "ok", detail: "Protected" },
  not_protected: { tone: "bad", detail: "Not protected" },
};

const SEVERITY: StudyStatus[] = ["passed", "not_checked", "warning", "failed", "program_error"];

export function checkId(check: StudyCheck): string {
  return `${check.group}|${check.device}|${check.element}`;
}

/** The two elements of a check, from the supply down. */
export function checkName(check: StudyCheck, refs: Record<string, string>): string {
  return `${refs[check.device] ?? check.device} → ${refs[check.element] ?? check.element}`;
}

export interface StudyGroup {
  id: StudyCheck["group"];
  label: string;
  /** Worst status of its checks. */
  status: StudyStatus;
  checks: StudyCheck[];
}

/** Checks by group, each with its worst status, in the order of the study. */
export function studyGroups(study: Study | null): StudyGroup[] {
  const all = study?.checks ?? [];
  return [...new Set(all.map((check) => check.group))].map((id) => {
    const checks = all.filter((check) => check.group === id);
    const worst = Math.max(...checks.map((check) => SEVERITY.indexOf(check.status)));
    return { id, label: checks[0]!.group_label, status: SEVERITY[worst]!, checks };
  });
}

/** What the checks stand on, or why there are none. */
export function studyNote(study: Study | null, mode: FaultMode = "line"): string {
  switch (study?.state) {
    case "edited":
      return "The checks follow your changes of the curves, with the fault currents of the last analysis.";
    case "stale":
      return "The network has changed since the last analysis. Run the analysis again to see the checks.";
    case "none":
      return "Run the analysis to see the checks and the fault currents.";
    default:
      if (study && !study.checks.length && mode === "ground")
        return "No check between the selected elements. Select a device with a ground release or an RCD, and the device above or below it.";
      return study && !study.checks.length
        ? "No check between the selected elements. Select a device with the devices, lines, transformers or motors below it."
        : "";
  }
}

/** Faults that the combined view looks at: all, or earth faults with the ground releases. */
export type FaultMode = "line" | "ground";

/** The study with the checks of one mode. */
export function studyOf(study: Study | null, mode: FaultMode): Study | null {
  return (
    study && { ...study, checks: study.checks.filter((check) => (check.group === "earth") === (mode === "ground")) }
  );
}

/** Panels that a check of the selection uses; the time panel always. */
export function studyPanels(study: Study | null): Set<StudyPanel> {
  return new Set<StudyPanel>(["time", ...(study?.checks.flatMap((check) => check.panels) ?? [])]);
}

const amps = (value: number) => formatEngineering(value, "A", 3);

const FAULT_NAMES: Record<StudyStrip["fault"], string> = {
  max: "",
  "3ph": "three phase fault",
  lg: "line to ground fault",
};

/** The strip that tells most about a check: the one with the worst part, or with the larger fault if equal. */
function mainStrip(check: StudyCheck | undefined): StudyStrip | undefined {
  const order: EuiIntervalTone[] = ["ok", "unknown", "bad"];
  const worst = (strip: StudyStrip) =>
    Math.max(-1, ...strip.intervals.map((part) => order.indexOf(INTERVALS[part.status].tone)));
  return check?.strips.reduce<StudyStrip | undefined>(
    (best, strip) => (best && (worst(best) - worst(strip) || best.i_max_a - strip.i_max_a) >= 0 ? best : strip),
    undefined,
  );
}

/** Selectivity limit of a strip where it is below the largest fault. */
const limitOf = (strip: StudyStrip) => (strip.is_a !== null && strip.is_a < strip.i_max_a ? strip.is_a : null);

export interface CombinedOptions {
  /** `ground`: the time panel alone, with the ground and the line curves. */
  mode?: FaultMode;
  hidden?: ReadonlySet<string>;
  /** Optional panels switched on or off by the user; the others follow the checks. */
  panels?: Partial<Record<"energy" | "peak", boolean>>;
  /** Groups whose strips are drawn. */
  open?: ReadonlySet<StudyCheck["group"]>;
  /** Selected check (`checkId`). */
  selected?: string | null;
}

export interface CombinedData extends EuiStackedLogData {
  /** Groups of which the user has switched every curve off. */
  hiddenGroups: string[];
}

/** Whole decades around positive values, or `fallback` without any. */
function decades(values: number[], fallback: [number, number]): [number, number] {
  const usable = values.filter((value) => value > 0 && Number.isFinite(value));
  if (!usable.length) return fallback;
  const low = Math.floor(Math.log10(Math.min(...usable)) + 1e-9);
  const high = Math.ceil(Math.log10(Math.max(...usable)) - 1e-9);
  return [10 ** low, 10 ** Math.max(high, low + 1)];
}

/** The checks placed on the axis, as the steps of `combinedData` need them. */
interface Placement {
  study: Study | null;
  /** Factor from the currents of a check, range or limit to the current of the axis. */
  scale: (currents: Referred) => number;
  /** Largest fault of a device on the axis: its curve is drawn faint above it. */
  fadeFrom: (uid: string | null) => number | undefined;
  /**
   * An upper device sees only a part of an L-G or L-N fault behind a transformer: its
   * curve for that fault lies further to the right, by this factor. Of a fault between two
   * phases it can see more, and the curve lies further to the left.
   */
  shifts: Map<string, number>;
  chosen?: StudyCheck;
  /** Strip of the selected check that is shown on the panels. */
  strip?: StudyStrip;
}

/** Currents of a check, range or limit, with the voltage from Python that refers them to the axis. */
type Referred = { vn_curves_kv: number | null };

/** Factor from such currents to the axis, whose voltage is `base_curves_kv` of the view. */
const scaleTo =
  (base: number | null | undefined) =>
  ({ vn_curves_kv: voltage }: Referred): number =>
    voltage && base ? voltage / base : 1;

function placement(study: Study | null, base: number | null, selected: string | null): Placement {
  const scale = scaleTo(base);
  const ranges = new Map((study?.ranges ?? []).map((range) => [range.uid, range]));
  const shifts = new Map<string, number>();
  for (const check of study?.checks ?? []) {
    for (const strip of check.strips)
      if (strip.fault === "lg" && strip.share !== 1) shifts.set(check.device, 1 / strip.share);
  }
  const chosen = study?.checks.find((check) => checkId(check) === selected);
  const main = mainStrip(chosen);
  // Below a device there can be checks with different parts: the selected one counts
  if (chosen && main?.fault === "lg" && main.share !== 1) shifts.set(chosen.device, 1 / main.share);
  return {
    study,
    scale,
    shifts,
    chosen,
    strip: main,
    fadeFrom: (uid) => {
      const range = uid ? ranges.get(uid) : undefined;
      return range?.ik_max_a ? range.ik_max_a * scale(range) : undefined;
    },
  };
}

/** Roles of the curves of an element; the other items are limits, markers and reference lines. */
const CURVE_ROLES: ReadonlySet<string> = new Set(["device", "damage", "starting", "let-through"]);

/** One panel without the switched off items, and the fault currents that cross every panel. */
function stackedPanel(
  id: StudyPanel,
  graph: CoordinationGraph,
  place: Placement,
  isOff: (item: CoordinationItem) => boolean,
): { panel: EuiStackedPanel; common: EuiMarker[] } {
  const { chosen, strip, scale, fadeFrom } = place;
  const common: EuiMarker[] = [];
  const panel: EuiStackedPanel = {
    id,
    y: { ...graphAxes(graph).y, label: PANEL_NAMES[id] },
    weight: id === "time" ? 1.8 : 1,
    bands: [],
    series: [],
    markers: [],
    levels: [],
  };
  graph.items.forEach((item, order) => {
    if (!item.model.xval.length || isOff(item)) return;
    const key = itemId(item, order);
    const group = item.uid ?? undefined;
    const points = modelPoints(item.model);
    const label = item.model.title;
    if (item.role === "device") {
      // A ground release sees no part of a fault behind such a transformer
      const shift = item.curve === "pcurve_g" ? undefined : place.shifts.get(item.uid ?? "");
      // The curve for the fault of the selected check is the strong one
      const other = !!shift && chosen?.device === item.uid && strip?.fault === "lg";
      panel.bands.push({ id: key, label, group, points, fadeFrom: fadeFrom(item.uid), faint: other });
      if (shift) {
        const moved = points.map(([x, y]) => [x * shift, y] as [number, number]);
        panel.bands.push({ id: `${key}.lg`, label: `${label} (L-G, L-N)`, group, points: moved, faint: !other });
      }
    } else if (item.role === "let-through") {
      panel.series.push({ id: key, label, group, points, fadeFrom: fadeFrom(item.uid), showPoints: true });
    } else if (item.role === "prospective") {
      panel.series.push({ id: key, label, points, role: "reference" });
    } else if (item.role === "damage" || item.role === "starting") {
      // The side of the curve on which the element is damaged, or the device must not trip
      const fills = chosen?.element === item.uid && (chosen!.group === "starting") === (item.role === "starting");
      const fill = !fills ? undefined : item.role === "damage" ? ("above" as const) : ("below" as const);
      panel.series.push({ id: key, label, group, points, role: item.role, showPoints: true, fill });
    } else if (LEVEL_ROLES.has(item.role) && item.role !== "limit") {
      const level = levelLine(place, id, item, key, points[0]![1]);
      if (level) panel.levels!.push(level);
    } else if (item.role !== "selectivity-limit") {
      // Is is marked on the strips
      const marker = markerLine(item.role, key, label, points[0]!);
      // Fault currents cross every panel, a time limit only its own
      if (marker) (marker.axis === "x" ? common : panel.markers).push(marker);
    }
  });
  // The range of the selected check, in the panel that decides each part of it
  panel.regions = (strip?.intervals ?? [])
    .filter((part) => part.panel === id)
    .map((part) => ({
      from: part.i_lo * scale(strip!),
      to: part.i_hi * scale(strip!),
      tone: INTERVALS[part.status].tone,
    }));
  if (id !== "time") {
    const values = [
      ...panel.series.filter((curve) => curve.group).flatMap((curve) => curve.points.map((point) => point[1])),
      ...panel.levels!.map((level) => level.value),
    ];
    // Two decades or more, so that a limit alone does not fill the panel
    const [low, high] = decades(values, panel.y.range);
    panel.y = { ...panel.y, range: [Math.min(low, high / 100), high] };
  }
  return { panel, common };
}

/** Range of the common axis, from where the first curve starts to the largest fault. */
function currentRange(
  panels: EuiStackedPanel[],
  common: EuiMarker[],
  { study, scale }: Placement,
  fallback: [number, number],
): [number, number] {
  const starts = panels.flatMap((panel) =>
    [...panel.bands, ...panel.series.filter((curve) => curve.group)].map((curve) =>
      Math.min(...curve.points.map((point) => point[0])),
    ),
  );
  const faults = [
    ...(study?.ranges ?? []).map((range) => (range.ik_max_a ?? 0) * scale(range)),
    ...(study?.checks ?? []).flatMap((check) => check.strips.map((strip) => strip.i_max_a * scale(strip))),
    ...common.map((marker) => marker.value),
  ];
  const curveEnds = panels.flatMap((panel) => panel.bands.flatMap((band) => band.points.map((point) => point[0])));
  return decades([...starts, ...(faults.some((value) => value > 0) ? faults : curveEnds)], fallback);
}

/** Data of the combined plot. Currents of the checks are moved to the voltage of the curves. */
export function combinedData(
  source: Coordination,
  allChecks: Study | null,
  options: CombinedOptions = {},
): CombinedData {
  const { hidden, panels = {}, open, selected = null, mode = "line" } = options;
  const study = studyOf(allChecks, mode);
  const view = mode === "ground" ? { ...source, graphs: groundGraphs(source) } : source;
  const base = view.base_kv ?? null;
  const refs = study?.refs ?? {};
  const labels = view.labels ?? {};
  const place = placement(study, view.base_curves_kv ?? null, selected);
  const isOff = (item: CoordinationItem) => !!hidden?.has(coordinationKey(item));

  // Step 1: the panels
  const used = studyPanels(study);
  const shown = (["time", "energy", "peak"] as const).filter(
    (id) => view.graphs[PANEL_GRAPHS[id]] && (id === "time" || (panels[id] ?? used.has(id))),
  );
  const built = shown.map((id) => stackedPanel(id, view.graphs[PANEL_GRAPHS[id]]!, place, isOff));
  const drawn = built.map((part) => part.panel);
  const common = built.flatMap((part) => part.common);

  // Step 2: the common axis and the rows
  const line = view.graphs.line ?? view.graphs.energy ?? view.graphs.peak;
  const axis: EuiAxisSpec = line ? graphAxes(line).x : { label: "Current", unit: "A", range: [1, 1e5] };
  const range = currentRange(drawn, common, place, axis.range);
  const voltages = view.voltages ?? [];
  const rows = combinedRows(study, refs, place.scale, open, range);
  if (place.strip) common.push(...checkMarkers(place.strip, place.scale(place.strip)));

  // Step 3: the legend, one entry for each element with a curve in a shown panel
  const curves = shown
    .flatMap((id) => view.graphs[PANEL_GRAPHS[id]]!.items)
    .filter((item) => item.uid && CURVE_ROLES.has(item.role) && item.model.xval.length);
  const present = new Set(curves.map((item) => item.uid!));
  const visible = new Set(curves.filter((item) => !isOff(item)).map((item) => item.uid!));
  // In the order of the first graph, so that an element keeps its colour
  const order = new Set([...(line?.items ?? []).map((item) => item.uid), ...present]);
  return {
    title: "Coordination",
    x: { ...axis, label: voltages.length > 1 && base ? `Current at ${base} kV` : "Current", range },
    groups: [...order]
      .filter((uid): uid is string => !!uid && present.has(uid))
      .map((uid) => ({ id: uid, label: labels[uid] ?? refs[uid] ?? uid })),
    hiddenGroups: [...present].filter((uid) => !visible.has(uid)),
    panels: drawn,
    markers: common,
    rows,
  };
}

/** Largest and smallest fault of the lower element and the selectivity limit, at their place on the axis. */
function checkMarkers(strip: StudyStrip, at: number): EuiMarker[] {
  const marker = (id: string, symbol: string, role: EuiMarker["role"], value: number | null): EuiMarker[] => {
    if (!value) return [];
    const text = `${symbol} = ${amps(value * at)}`;
    return [{ id: `check.${id}`, label: text, badge: text, role, axis: "x", value: value * at }];
  };
  return [
    ...marker("max", "Ik max", "fault-max", strip.i_max_a),
    ...marker("is", "Is", "limit", limitOf(strip)),
    ...marker("min", "Ik min", "fault-min", strip.ik_min_a),
  ];
}

/** A limit of the let-through panels, over the currents at which a check uses it; none if no check does. */
function levelLine(
  { study, chosen, scale }: Placement,
  panel: StudyPanel,
  item: CoordinationItem,
  id: string,
  value: number,
): EuiLevelLine | null {
  // The limit of the protective conductor is not part of these checks
  if (item.role === "withstand-pe") return null;
  const used = (study?.checks ?? []).flatMap((c) => c.levels).filter((l) => l.uid === item.uid && l.panel === panel);
  if (!used.length) return null;
  return {
    id,
    label: item.model.title.split(" = ")[0]!,
    badge: item.symbol,
    group: item.uid ?? undefined,
    value,
    from: Math.min(...used.map((level) => level.i_lo * scale(level))),
    to: Math.max(...used.map((level) => level.i_hi * scale(level))),
    // The side on which the line of the selected check is damaged
    fill: item.role === "withstand" && chosen?.group === "protection" && chosen.element === item.uid,
  };
}

function markerLine(role: string, id: string, label: string, [x, y]: [number, number]): EuiMarker | null {
  if (role === "limit") return { id, label, badge: formatEngineering(y, "s", 3), role: "limit", axis: "y", value: y };
  return x > 0 ? { id, label, role: role.endsWith("-min") ? "fault-min" : "fault-max", axis: "x", value: x } : null;
}

/** Where a check does not apply: below its range and above the largest fault. */
const BELOW: Record<StudyCheck["group"], { label?: string; detail: (names: [string, string]) => string }> = {
  selectivity: { label: "< Itrip", detail: ([, element]) => `${element} does not trip` },
  protection: { detail: ([, element]) => `Below the damage curve of ${element}` },
  earth: { label: "< Ik min", detail: () => "Below the smallest earth fault" },
  starting: { detail: () => "" },
};

function combinedRows(
  study: Study | null,
  refs: Record<string, string>,
  scale: (currents: Referred) => number,
  open: ReadonlySet<StudyCheck["group"]> | undefined,
  axis: [number, number],
): EuiPlotRow[] {
  const ranges = new Map((study?.ranges ?? []).map((range) => [range.uid, range]));
  const rows: EuiPlotRow[] = [];
  for (const group of studyGroups(study)) {
    const checks = group.checks.filter((check) => check.strips.some((strip) => strip.intervals.length));
    if (open && !open.has(group.id)) continue;
    checks.forEach((check, order) => {
      const names: [string, string] = [refs[check.device] ?? check.device, refs[check.element] ?? check.element];
      const strips = check.strips.filter((strip) => strip.intervals.length);
      strips.forEach((strip, index) => {
        const at = scale(strip);
        // Only the checks for earth faults are about L-G alone
        const single = strip.fault === "lg" && check.group !== "earth";
        const fault = single ? "fault of one phase (L-G or L-N)" : FAULT_NAMES[strip.fault];
        const limit = limitOf(strip);
        const first = strip.intervals[0]!.i_lo;
        // The strip of a line starts at the smallest fault, or at its damage curve if this is higher or if a
        // generator can feed the line
        const smallest =
          check.group === "protection" && strip.ik_min_a !== null && Math.abs(first / strip.ik_min_a - 1) < 1e-6;
        const below = smallest
          ? { label: "< Ik min", detail: () => `Below the smallest fault at ${names[1]}` }
          : BELOW[check.group];
        const device = ranges.get(check.device);
        rows.push({
          id: checkId(check),
          // A second strip is of the same check, for a fault of one phase
          label: index ? "L-G, L-N" : checkName(check, refs),
          title: `${checkName(check, refs)}${fault ? `, ${fault}` : ""}`,
          detail: [
            { label: "Result", value: check.verdict },
            ...(limit === null ? [] : [{ label: "Selectivity limit Is", value: amps(limit) }]),
            {
              label: `Faults at ${names[1]}`,
              value: strip.ik_min_a ? `${amps(strip.ik_min_a)} – ${amps(strip.i_max_a)}` : `to ${amps(strip.i_max_a)}`,
            },
            // Its largest fault may be of another type
            ...(device?.ik_max_a && check.group !== "earth"
              ? [
                  {
                    label: `Faults at ${names[0]}${device.vn_kv && device.vn_kv !== strip.vn_kv ? ` (${device.vn_kv} kV)` : ""}`,
                    value: `${device.ik_min_a ? `${amps(device.ik_min_a)} – ` : "to "}${amps(device.ik_max_a)}`,
                  },
                ]
              : []),
          ],
          selectable: true,
          first: !order && !index,
          intervals: [
            {
              from: axis[0],
              to: first * at,
              tone: "none" as const,
              label: below.label,
              detail: below.detail(names),
            },
            ...strip.intervals.map((part) => {
              const { tone, detail } = INTERVALS[part.status];
              // The method is named where it is not the plain comparison of the curves
              const method = part.method && part.method !== "Curves" ? ` (${part.method})` : "";
              return { from: part.i_lo * at, to: part.i_hi * at, tone, detail: detail + method };
            }),
            {
              from: strip.i_max_a * at,
              to: axis[1],
              tone: "none" as const,
              label: "> Ik max",
              detail: "Above the largest fault",
            },
          ].filter((part) => part.to > part.from),
          marks: limit === null ? [] : [limit * at],
        });
      });
    });
  }
  return rows;
}

/** Position of the sample nearest to `value` (rising samples, compared by ratio), or -1 outside them. */
function nearest(samples: number[], value: number): number {
  if (!samples.length || value < samples[0]! / 1.03 || value > samples.at(-1)! * 1.03) return -1;
  let best = 0;
  for (let index = 1; index < samples.length; index++) {
    if (Math.abs(Math.log(samples[index]! / value)) < Math.abs(Math.log(samples[best]! / value))) best = index;
  }
  return best;
}

const READOUT_LINES: [key: string, caption: (check: string[]) => string, unit: string][] = [
  ["clear_s", ([device, element]) => `${element ?? device} clears within`, "s"],
  ["trip_s", ([device]) => `${device} can trip after`, "s"],
  ["withstand_s", ([, element]) => `${element} withstands`, "s"],
  ["time_margin_s", () => "Time margin", "s"],
  ["i2t", () => "Let-through I²t", "A²s"],
  ["i2t_limit", () => "I²t limit", "A²s"],
  ["i2t_margin_perc", () => "I²t margin", "%"],
  ["peak", () => "Cut-off peak", "A"],
  ["peak_limit", () => "Peak limit", "A"],
  ["peak_margin_perc", () => "Peak margin", "%"],
];

/** Read-out of a selected check at `x` on the axis: the values and margins from Python at that current. */
export function checkReadout(
  check: StudyCheck | undefined,
  view: Coordination,
  study: Study | null,
  x: number,
): EuiReadoutLine[] {
  if (!check || !study) return [];
  const names = [study.refs[check.device] ?? "", study.refs[check.element] ?? ""];
  const several = check.strips.length > 1;
  return check.strips.flatMap((strip) => {
    if (!strip.readout) return [];
    const at = scaleTo(view.base_curves_kv)(strip);
    const index = nearest(strip.readout.current_a, x / at);
    if (index < 0) return [];
    const lines: EuiReadoutLine[] = [];
    if (at !== 1 || several) {
      const fault = FAULT_NAMES[strip.fault];
      lines.push({ label: `At ${names[1]}${fault ? `, ${fault}` : ""}`, value: amps(x / at) });
    }
    for (const [key, caption, unit] of READOUT_LINES) {
      const values = strip.readout[key];
      const value = Array.isArray(values) ? values[index] : values;
      if (value === undefined) continue;
      // In a protection check the upper device clears the fault
      const pair = key === "clear_s" && check.group === "protection" ? [names[0]!] : names;
      const none = key === "clear_s" || key === "trip_s" ? "no trip" : "–";
      lines.push({ label: caption(pair), value: value === null ? none : formatEngineering(value, unit, 3) });
    }
    return lines;
  });
}

/** Graphs of the ground mode: the ground graph with the line curves, as the first release to act counts. */
function groundGraphs(view: Coordination): Coordination["graphs"] {
  const { line, ground } = view.graphs;
  if (!ground) return {};
  const lines = (line?.items ?? []).filter((item) => item.role === "device");
  // The line curves first, so that each element keeps the colour of the line mode
  return { line: { ...ground, items: [...lines, ...ground.items] } };
}

/** True if a selected device has a ground protection curve. */
export function hasGround(view: Coordination | null): boolean {
  return !!view?.graphs.ground?.items.some((item) => item.role === "device");
}

/** Graph whose curves the Curves menu lists in the combined view: every panel's, each curve once. */
export function combinedGraph(view: Coordination, mode: FaultMode = "line"): CoordinationGraph | null {
  const { line, energy, peak } = mode === "ground" ? groundGraphs(view) : view.graphs;
  const graphs = [line, energy, peak].filter((g): g is CoordinationGraph => !!g);
  if (!graphs.length) return null;
  const seen = new Set<string>();
  const items = graphs
    .flatMap((graph) => graph.items)
    .filter((item) => {
      const key = `${coordinationKey(item)}|${item.model.title}`;
      if (seen.has(key) || item.role === "selectivity-limit") return false;
      seen.add(key);
      return true;
    });
  return { ...graphs[0]!, items };
}

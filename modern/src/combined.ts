// SPDX-License-Identifier: GPL-3.0-or-later
// Combined coordination view (ADR 0075): puts the graphs of
// protection.coordination and the checks of protection.study into the data of
// EuiStackedLogPlot. Every verdict, limit and value comes from Python; this
// module chooses words, places currents on the common axis and hides what the
// user has switched off.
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
import { coordinationKey, graphAxes, LEVEL_ROLES, modelPoints } from "./charts";
import type {
  Coordination,
  CoordinationGraph,
  Study,
  StudyCheck,
  StudyPanel,
  StudyStatus,
  StudyStrip,
} from "./services/types";

export const GROUP_LABELS: Record<StudyCheck["group"], string> = {
  selectivity: "Selectivity",
  protection: "Protection",
  starting: "Inrush and starting",
};

/** Graph of protection.coordination for each panel. */
const PANEL_GRAPHS = { time: "line", energy: "energy", peak: "peak" } as const;

const INTERVALS: Record<StudyStrip["intervals"][number]["status"], { tone: EuiIntervalTone; label: string }> = {
  selective: { tone: "ok", label: "Selective" },
  not_selective: { tone: "bad", label: "Not selective" },
  not_proven: { tone: "unknown", label: "Not proven" },
  protected: { tone: "ok", label: "Protected" },
  not_protected: { tone: "bad", label: "Not protected" },
};

const STATUS_WORDS: Record<StudyStatus, string> = {
  passed: "Passed",
  failed: "Failed",
  warning: "Warning",
  not_checked: "Not checked",
  program_error: "Program error",
};
const PROTECTION_WORDS: Partial<Record<StudyStatus, string>> = { passed: "Protected", failed: "Not protected" };

const SEVERITY: StudyStatus[] = ["passed", "not_checked", "warning", "failed", "program_error"];

export function checkId(check: StudyCheck): string {
  return `${check.group}|${check.device}|${check.element}`;
}

/** Verdict of a check in words. */
export function checkVerdict(check: StudyCheck): string {
  if (check.group === "selectivity" && check.result) {
    return check.result === "Not selective" ? check.result : `${check.result} selectivity`;
  }
  return (check.group === "protection" ? PROTECTION_WORDS[check.status] : undefined) ?? STATUS_WORDS[check.status];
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

/** Checks by group, each with its worst status. */
export function studyGroups(study: Study | null): StudyGroup[] {
  return (Object.keys(GROUP_LABELS) as StudyCheck["group"][]).flatMap((id) => {
    const checks = study?.checks.filter((check) => check.group === id) ?? [];
    if (!checks.length) return [];
    const worst = Math.max(...checks.map((check) => SEVERITY.indexOf(check.status)));
    return [{ id, label: GROUP_LABELS[id], status: SEVERITY[worst]!, checks }];
  });
}

/** What the checks stand on, or why there are none. */
export function studyNote(study: Study | null): string {
  switch (study?.state) {
    case "edited":
      return "The checks follow your changes of the curves, with the fault currents of the last analysis.";
    case "stale":
      return "The network has changed since the last analysis. Run the analysis again to see the checks.";
    case "none":
      return "Run the analysis to see the checks and the fault currents.";
    default:
      return study && !study.checks.length
        ? "No check between the selected elements. Select a device with the devices, lines, transformers or motors below it."
        : "";
  }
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

/** Name of a strip: the pair, its verdict and the currents at the lower element. */
function stripLabel(check: StudyCheck, strip: StudyStrip, refs: Record<string, string>, zone: boolean): string {
  const fault = FAULT_NAMES[strip.fault];
  const limited = strip.is_a !== null && strip.is_a < strip.i_max_a;
  const facts = [
    checkVerdict(check) + (limited ? ` to ${amps(strip.is_a!)}` : ""),
    `faults to ${amps(strip.i_max_a)}`,
    ...(zone ? [`overload to ${amps(strip.ik_min_a!)}`] : []),
  ];
  return `${checkName(check, refs)}${fault ? `, ${fault}` : ""}: ${facts.join(", ")}`;
}

export interface CombinedOptions {
  hidden?: ReadonlySet<string>;
  /** Optional panels switched on or off by the user; the others follow the checks. */
  panels?: Partial<Record<"energy" | "peak", boolean>>;
  /** Groups whose strips are drawn. */
  open?: ReadonlySet<StudyCheck["group"]>;
  /** Selected check (`checkId`). */
  selected?: string | null;
}

/** Whole decades around positive values, or `fallback` without any. */
function decades(values: number[], fallback: [number, number]): [number, number] {
  const usable = values.filter((value) => value > 0 && Number.isFinite(value));
  if (!usable.length) return fallback;
  const low = Math.floor(Math.log10(Math.min(...usable)) + 1e-9);
  const high = Math.ceil(Math.log10(Math.max(...usable)) - 1e-9);
  return [10 ** low, 10 ** Math.max(high, low + 1)];
}

/** Data of the combined plot. Currents of the checks are moved to the voltage of the curves. */
export function combinedData(
  view: Coordination,
  study: Study | null,
  options: CombinedOptions = {},
): EuiStackedLogData {
  const { hidden, panels = {}, open, selected = null } = options;
  const base = view.base_kv ?? null;
  const scale = (vn: number | null) => (vn && base ? vn / base : 1);
  const refs = study?.refs ?? {};
  const labels = view.labels ?? {};
  const ranges = new Map((study?.ranges ?? []).map((range) => [range.uid, range]));
  const used = studyPanels(study);
  const chosen = study?.checks.find((check) => checkId(check) === selected);

  /** Largest fault of a device on the axis: its curve is drawn faint above it. */
  const fadeFrom = (uid: string | null) => {
    const range = uid ? ranges.get(uid) : undefined;
    return range?.ik_max_a ? range.ik_max_a * scale(range.vn_kv) : undefined;
  };
  /** An upper device sees only a part of an L-G fault behind a transformer: its curve lies further right. */
  const shifts = new Map<string, number>();
  for (const check of study?.checks ?? []) {
    for (const strip of check.strips)
      if (strip.fault === "lg" && strip.share < 1) shifts.set(check.device, 1 / strip.share);
  }

  // Step 1: the panels
  const shown = (["time", "energy", "peak"] as const).filter(
    (id) => view.graphs[PANEL_GRAPHS[id]] && (id === "time" || (panels[id] ?? used.has(id))),
  );
  const built: EuiStackedPanel[] = shown.map((id) => {
    const graph = view.graphs[PANEL_GRAPHS[id]]!;
    const panel: EuiStackedPanel = {
      id,
      y: graphAxes(graph).y,
      weight: id === "time" ? 1.8 : 1,
      bands: [],
      series: [],
      markers: [],
      levels: [],
    };
    graph.items.forEach((item, order) => {
      if (hidden?.has(coordinationKey(item)) || !item.model.xval.length) return;
      const key = `${item.uid ?? item.role}.${item.curve ?? item.role}.${order}`;
      const group = item.uid ?? undefined;
      const points = modelPoints(item.model);
      const label = item.model.title;
      if (item.role === "device") {
        const shift = shifts.get(item.uid ?? "");
        panel.bands.push({ id: key, label, group, points, fadeFrom: fadeFrom(item.uid) });
        if (shift) {
          const moved = points.map(([x, y]) => [x * shift, y] as [number, number]);
          panel.bands.push({
            id: `${key}.lg`,
            label: `${label} (line to ground fault)`,
            group,
            points: moved,
            faint: true,
          });
        }
      } else if (item.role === "let-through") {
        panel.series.push({ id: key, label, group, points, fadeFrom: fadeFrom(item.uid) });
      } else if (item.role === "damage" || item.role === "starting" || item.role === "prospective") {
        panel.series.push({ id: key, label, group, points, role: item.role === "damage" ? "damage" : "starting" });
      } else if (LEVEL_ROLES.has(item.role) && item.role !== "limit") {
        const level = levelLine(study, id, item.uid, key, label, points[0]![1], scale);
        if (level) panel.levels!.push(level);
      } else if (item.role !== "selectivity-limit") {
        // Is is marked on the strips
        const marker = markerLine(item.role, key, label, points[0]!);
        if (marker) panel.markers.push(marker);
      }
    });
    if (id !== "time") {
      const values = [
        ...panel.series.filter((curve) => curve.group).flatMap((curve) => curve.points.map((point) => point[1])),
        ...panel.levels!.map((level) => level.value),
      ];
      panel.y = { ...panel.y, range: decades(values, panel.y.range) };
    }
    return panel;
  });

  // Step 2: the common axis, from where the first curve starts to the largest fault
  const starts = built.flatMap((panel) =>
    [...panel.bands, ...panel.series.filter((curve) => curve.group)].map((c) =>
      Math.min(...c.points.map((point) => point[0])),
    ),
  );
  const faults = [
    ...[...ranges.values()].map((range) => (range.ik_max_a ?? 0) * scale(range.vn_kv)),
    ...(study?.checks ?? []).flatMap((check) => check.strips.map((strip) => strip.i_max_a * scale(strip.vn_kv))),
    ...built.flatMap((panel) => panel.markers.filter((m) => m.axis === "x").map((m) => m.value)),
  ];
  const line = view.graphs.line ?? view.graphs.energy ?? view.graphs.peak;
  const axis: EuiAxisSpec = line ? graphAxes(line).x : { label: "Current", unit: "A", range: [1, 1e5] };
  const curveEnds = built.flatMap((panel) => panel.bands.flatMap((band) => band.points.map((point) => point[0])));
  const range = decades([...starts, ...(faults.some((value) => value > 0) ? faults : curveEnds)], axis.range);
  const voltages = view.voltages ?? [];

  // Step 3: the rows
  const rows = combinedRows(study, refs, scale, open, checkId);
  const present = new Set(
    built.flatMap((panel) => [...panel.bands, ...panel.series, ...panel.levels!].map((item) => item.group)),
  );
  const order = [...new Set(line ? line.items.map((item) => item.uid) : [])].filter((uid): uid is string => !!uid);
  for (const uid of present) if (uid && !order.includes(uid)) order.push(uid);

  const shadeStrip = chosen?.strips.at(-1);
  const shadeRange = chosen ? ranges.get(chosen.element) : undefined;
  return {
    title: "Coordination",
    x: { ...axis, label: voltages.length > 1 && base ? `Current at ${base} kV` : "Current", range },
    groups: order.filter((uid) => present.has(uid)).map((uid) => ({ id: uid, label: labels[uid] ?? refs[uid] ?? uid })),
    panels: built,
    rows,
    // The faults that the lower element of the selected check meets
    shade: shadeStrip
      ? {
          from:
            (shadeRange?.ik_min_a || shadeStrip.ik_min_a || shadeStrip.intervals[0]?.i_lo || range[0]) *
            scale(shadeStrip.vn_kv),
          to: Math.max(...chosen!.strips.map((strip) => strip.i_max_a)) * scale(shadeStrip.vn_kv),
        }
      : null,
  };
}

/** A limit of the let-through panels, over the currents at which a check uses it; none if no check does. */
function levelLine(
  study: Study | null,
  panel: StudyPanel,
  uid: string | null,
  id: string,
  label: string,
  value: number,
  scale: (vn: number | null) => number,
): EuiLevelLine | null {
  const used = (study?.checks ?? []).flatMap((c) => c.levels).filter((l) => l.uid === uid && l.panel === panel);
  // The limit of the protective conductor is not part of these checks
  if (!used.length || label.includes("k²S² PE")) return null;
  return {
    id,
    label,
    group: uid ?? undefined,
    value,
    from: Math.min(...used.map((level) => level.i_lo * scale(level.vn_kv))),
    to: Math.max(...used.map((level) => level.i_hi * scale(level.vn_kv))),
  };
}

function markerLine(role: string, id: string, label: string, [x, y]: [number, number]): EuiMarker | null {
  if (role === "limit") return { id, label, role: "limit", axis: "y", value: y };
  return x > 0 ? { id, label, role: role.endsWith("-min") ? "fault-min" : "fault-max", axis: "x", value: x } : null;
}

function combinedRows(
  study: Study | null,
  refs: Record<string, string>,
  scale: (vn: number | null) => number,
  open: ReadonlySet<StudyCheck["group"]> | undefined,
  id: (check: StudyCheck) => string,
): EuiPlotRow[] {
  const rows: EuiPlotRow[] = [];
  for (const group of studyGroups(study)) {
    const strips = group.checks.filter((check) => check.strips.length);
    if (!strips.length || (open && !open.has(group.id))) continue;
    rows.push({ id: `heading.${group.id}`, label: group.label, heading: true });
    for (const check of strips) {
      check.strips.forEach((strip) => {
        const at = scale(strip.vn_kv);
        const first = strip.intervals[0]?.i_lo ?? 0;
        const zone = check.group === "selectivity" && !!strip.ik_min_a && strip.ik_min_a > first;
        rows.push({
          id: id(check),
          label: stripLabel(check, strip, refs, zone),
          selectable: true,
          intervals: strip.intervals.map((part) => {
            const { tone, label } = INTERVALS[part.status];
            // The method is named where it is not the plain comparison of the curves
            return {
              from: part.i_lo * at,
              to: part.i_hi * at,
              tone,
              label: part.method && part.method !== "Curves" ? `${label}: ${part.method}` : label,
            };
          }),
          marks: strip.is_a !== null && strip.is_a < strip.i_max_a ? [strip.is_a * at] : [],
          zone: zone ? { from: first * at, to: Math.min(strip.ik_min_a!, strip.i_max_a) * at } : undefined,
        });
      });
    }
  }
  const ranges = (study?.ranges ?? []).filter((range) => range.ik_max_a);
  if (ranges.length) {
    rows.push({ id: "heading.ranges", label: "Fault currents at each device (smallest to largest)", heading: true });
    for (const range of ranges) {
      const at = scale(range.vn_kv);
      const low = range.ik_min_a;
      rows.push({
        id: `range.${range.uid}`,
        label: `${refs[range.uid] ?? range.uid}: ${low === null ? "smallest not known" : amps(low)} to ${amps(range.ik_max_a!)}`,
        group: range.uid,
        thin: true,
        intervals: low ? [{ from: low * at, to: range.ik_max_a! * at, tone: "neutral" }] : [],
        marks: [range.ik_max_a! * at],
      });
    }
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
    const at = strip.vn_kv && view.base_kv ? strip.vn_kv / view.base_kv : 1;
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
      const none = key === "clear_s" || key === "trip_s" ? "does not trip" : "–";
      lines.push({ label: caption(pair), value: value === null ? none : formatEngineering(value, unit, 3) });
    }
    return lines;
  });
}

/** Graph whose curves the Curves menu lists in the combined view: every panel's, each curve once. */
export function combinedGraph(view: Coordination): CoordinationGraph | null {
  const graphs = [view.graphs.line, view.graphs.energy, view.graphs.peak].filter((g): g is CoordinationGraph => !!g);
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

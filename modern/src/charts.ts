// SPDX-License-Identifier: GPL-3.0-or-later
// Presentation of backend graph models in the EngineeringUI chart types.
// Only shapes data for display: every point and limit comes from Python
// (protection.coordination, field values, load profiles).
import {
  formatEngineering,
  type EuiAxisSpec,
  type EuiBand,
  type EuiCurveSeries,
  type EuiLogLogData,
  type EuiMarker,
  type EuiPoint,
} from "@kavilgroup/engineering-ui/charts";
import type {
  CoordinationGraph,
  CoordinationItem,
  CurveData,
  FieldSchema,
  GraphModel,
  GraphOptions,
  LoadProfiles,
  ResultField,
} from "./services/types";

/** Legacy graph model modes (gelectrical/core/constants.py). */
export const GRAPH_MODE = { free: 0, profile: 1, polygon: 2, marker: 3 } as const;

export function modelPoints(model: GraphModel): EuiPoint[] {
  return model.xval.map((x, index) => [x, model.yval[index] ?? 0]);
}

const CURRENT_AXIS = (range: number[]): EuiAxisSpec => ({
  label: "Current",
  unit: "A",
  range: [range[0] ?? 1, range[1] ?? 1e5],
});
const TIME_AXIS = (range: number[]): EuiAxisSpec => ({
  label: "Time",
  unit: "s",
  range: [range[0] ?? 0.01, range[1] ?? 3600],
});

/** Level lines of the let-through graphs, drawn as limits on the y axis. */
export const LEVEL_ROLES = new Set(["limit", "withstand", "withstand-pe", "pre-arcing", "peak-threshold"]);

/** Axes of a coordination graph: from the backend, else current against time. */
export function graphAxes(graph: CoordinationGraph): { x: EuiAxisSpec; y: EuiAxisSpec } {
  if (!graph.axes) return { x: CURRENT_AXIS(graph.x_limits), y: TIME_AXIS(graph.y_limits) };
  return {
    x: { ...graph.axes.x, range: [graph.x_limits[0] ?? 1, graph.x_limits[1] ?? 1e5] },
    y: { ...graph.axes.y, range: [graph.y_limits[0] ?? 1, graph.y_limits[1] ?? 1e5] },
  };
}

/** Stable key of a coordination item (element or node, curve and role) for showing or hiding it. */
export function coordinationKey(item: CoordinationItem): string {
  const key = `${item.uid ?? ""}|${item.curve ?? ""}|${item.role}`;
  // An element can have several limits (Icw²t and Ipk of bus trunking): the short name tells them apart
  if (item.symbol) return `${key}|${item.symbol}`;
  // One prospective line per voltage: the title tells them apart
  return item.role === "prospective" ? `${key}|${item.model.title}` : key;
}

/** Short text of a marker on its axis: symbol and value, or symbol and element of a let-through limit. */
function markerBadge(item: CoordinationItem, value: number): string | undefined {
  if (item.role === "limit") return formatEngineering(value, "s", 3);
  if (item.role === "selectivity-limit") return `Is = ${formatEngineering(value, "A", 3)}`;
  if (LEVEL_ROLES.has(item.role)) return item.symbol;
  return `Ik ${item.role.includes("-lg-") ? "L-G " : ""}${item.role.endsWith("-min") ? "min" : "max"} = ${formatEngineering(value, "A", 3)}`;
}

/** The legacy view adds empty damage and starting curves with no title; they are not drawn. */
function drawable(item: CoordinationItem): boolean {
  return !((item.role === "damage" || item.role === "starting") && !item.model.xval.length);
}

export interface CoordinationCurve {
  key: string;
  label: string;
  /** Hidden until the user shows it (from the backend). */
  hidden: boolean;
}

export interface CoordinationGroup {
  /** Element uid or result node key; null for the disconnection time line. */
  uid: string | null;
  label: string;
  curves: CoordinationCurve[];
}

/** Curves of a coordination graph grouped by element or node, in plot order (the curve list). */
export function coordinationGroups(graph: CoordinationGraph, labels: Record<string, string> = {}): CoordinationGroup[] {
  const groups: CoordinationGroup[] = [];
  for (const item of graph.items) {
    if (!drawable(item)) continue;
    const uid = item.uid ?? null;
    let group = groups.find((g) => g.uid === uid);
    if (!group) {
      group = { uid, label: uid === null ? "Limits" : (labels[uid] ?? uid), curves: [] };
      groups.push(group);
    }
    const key = coordinationKey(item);
    if (!group.curves.some((c) => c.key === key))
      group.curves.push({ key, label: item.model.title || item.role, hidden: !!item.hidden });
  }
  return groups;
}

/** The hidden curves after some of them are shown or hidden. */
export function withCurves(hidden: ReadonlySet<string>, keys: string[], visible: boolean): Set<string> {
  const next = new Set(hidden);
  for (const key of keys) {
    if (visible) next.delete(key);
    else next.add(key);
  }
  return next;
}

/** Id of an item in the plot. */
export const itemId = (item: CoordinationItem, order: number) =>
  `${item.uid ?? item.role}.${item.curve ?? item.role}.${order}`;

/** `EuiLogLogPlot` data of a coordination graph (same mapping as the M8 fixtures), without the `hidden` curves. */
export function coordinationData(graph: CoordinationGraph, hidden?: ReadonlySet<string>): EuiLogLogData {
  const bands: EuiBand[] = [];
  const series: EuiCurveSeries[] = [];
  const markers: EuiMarker[] = [];
  graph.items.forEach((item, order) => {
    if (hidden?.has(coordinationKey(item))) return;
    const key = itemId(item, order);
    const model = item.model;
    if (item.role === "device") bands.push({ id: key, label: model.title, points: modelPoints(model) });
    else if (item.role === "let-through") {
      if (model.xval.length)
        series.push({ id: key, label: model.title, role: "curve", points: modelPoints(model), showPoints: true });
    } else if (item.role === "prospective") {
      // What a fault lets through with no limiting device
      if (model.xval.length)
        series.push({ id: key, label: model.title, role: "reference", points: modelPoints(model) });
    } else if (item.role === "damage" || item.role === "starting") {
      // The legacy view adds empty curves with no title
      if (model.xval.length)
        series.push({ id: key, label: model.title, role: item.role, points: modelPoints(model), showPoints: true });
    } else {
      const axis = LEVEL_ROLES.has(item.role) ? "y" : "x";
      const value = axis === "y" ? model.yval[0] : model.xval[0];
      if (value === undefined || value === null || !Number.isFinite(value)) return;
      // Result node currents share the fault marker styles (the label tells them apart);
      // the selectivity limit Is is drawn as a limit, on the current axis
      const role =
        LEVEL_ROLES.has(item.role) || item.role === "selectivity-limit"
          ? "limit"
          : item.role.endsWith("-min")
            ? "fault-min"
            : "fault-max";
      markers.push({ id: key, label: model.title, role, axis, value, badge: markerBadge(item, value) });
    }
  });
  return { title: graph.title, ...graphAxes(graph), bands, series, markers };
}

/** Preview of a protection or damage curve field value (legacy field view graph). */
export function curveFieldData(
  value: CurveData | null,
  options: GraphOptions | null | undefined,
): EuiLogLogData | null {
  const graph = value?.graph_model;
  if (!graph || graph.length < 2) return null;
  const [title, models] = graph as [string, GraphModel[]];
  const bands: EuiBand[] = [];
  const series: EuiCurveSeries[] = [];
  models.forEach((model, index) => {
    if (!model || !model.xval.length) return;
    const id = `${index}`;
    if (model.mode === GRAPH_MODE.polygon) bands.push({ id, label: model.title, points: modelPoints(model) });
    else
      series.push({
        id,
        label: model.title,
        role: value?.type === "damage" ? (index === 0 ? "damage" : "starting") : "curve",
        points: modelPoints(model),
        // The legacy graph view marks the points of profile curves
        showPoints: model.mode === GRAPH_MODE.profile,
      });
  });
  return {
    title,
    x: CURRENT_AXIS(options?.x_limits ?? []),
    y: TIME_AXIS(options?.y_limits ?? []),
    bands,
    series,
    markers: [],
  };
}

export interface ProfileAxes {
  x: EuiAxisSpec;
  y: EuiAxisSpec;
  xStep: number;
  yStep: number;
}

/** Load profile axes from the field's graph options (legacy limits 0–23 h, 0–1.5 with 1 h and 0.05 steps). */
export function profileAxes(options?: GraphOptions | null): ProfileAxes {
  const x = options?.x_limits ?? [0, 23, 1];
  const y = options?.y_limits ?? [0, 1.5, 0.05];
  return {
    x: { label: "Time", unit: "h", range: [x[0] ?? 0, x[1] ?? 23] },
    y: { label: "Multiplier of rated power", unit: "", range: [y[0] ?? 0, y[1] ?? 1.5] },
    xStep: x[2] ?? 1,
    yStep: y[2] ?? 0.05,
  };
}

/** Axes of a time-series result graph from its graph options (labels and limits from Python). */
export function resultGraphAxes(options?: GraphOptions | null): { x: EuiAxisSpec; y: EuiAxisSpec } {
  const x = options?.x_limits ?? [0, 23];
  const y = options?.y_limits ?? [0, 1];
  return {
    x: { label: options?.x_label ?? "Time (Hr)", unit: "", range: [x[0] ?? 0, x[1] ?? 23] },
    y: { label: options?.y_label ?? "", unit: "", range: [y[0] ?? 0, y[1] ?? 1] },
  };
}

/** A result field drawn as a graph (time-series results). */
export function isResultGraph(field: { type: string | null; value: unknown }): boolean {
  const value = field.value;
  return field.type === "graph" && Array.isArray(value) && typeof value[0] === "string" && Array.isArray(value[1]);
}

/** A graph to draw: a step series (load profiles, time-series results) or a log-log plot (curves). */
export type GraphView = { title: string; label: string } & (
  | { kind: "series"; series: { id: string; label: string; points: EuiPoint[] }[]; x: EuiAxisSpec; y: EuiAxisSpec }
  | { kind: "loglog"; data: EuiLogLogData }
);

/** Graph of a graph field (load profile) or data field (protection or damage curve), or null. */
export function fieldGraph(field: FieldSchema, value: unknown, profiles: LoadProfiles | null): GraphView | null {
  if (field.type === "graph") {
    const entry = typeof value === "string" ? profiles?.[value] : undefined;
    if (!entry) return null;
    const [title, models] = entry;
    const axes = profileAxes(field.graph_options);
    return {
      kind: "series",
      title,
      label: `${field.caption}: ${title}`,
      x: axes.x,
      y: axes.y,
      series: models.map((model, index) => ({
        id: `${index}`,
        label: model.title || title,
        points: modelPoints(model),
      })),
    };
  }
  if (field.type === "data") {
    const data = curveFieldData(value as CurveData | null, field.graph_options);
    return data
      ? { kind: "loglog", title: data.title ?? "", label: `${field.caption}: ${data.title ?? ""}`, data }
      : null;
  }
  return null;
}

/** Graph of a time-series result field. */
export function resultGraph(field: ResultField): GraphView {
  const [title, models] = field.value as [string, GraphModel[]];
  const axes = resultGraphAxes(field.graph_options);
  return {
    kind: "series",
    title,
    label: `${field.caption}: ${title}`,
    x: axes.x,
    y: axes.y,
    series: models.map((model, index) => ({
      id: `${index}`,
      label: model.title || field.caption,
      points: modelPoints(model),
    })),
  };
}

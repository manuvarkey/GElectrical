// SPDX-License-Identifier: GPL-3.0-or-later
// Presentation of backend graph models in the EngineeringUI chart types.
// Only shapes data for display: every point and limit comes from Python
// (protection.coordination, field values, load profiles).
import type {
  EuiAxisSpec,
  EuiBand,
  EuiCurveSeries,
  EuiLogLogData,
  EuiMarker,
  EuiPoint,
} from "@kavilgroup/engineering-ui/charts";
import type {
  CoordinationGraph,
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

/** `EuiLogLogPlot` data of a coordination graph (same mapping as the M8 fixtures). */
export function coordinationData(graph: CoordinationGraph): EuiLogLogData {
  const bands: EuiBand[] = [];
  const series: EuiCurveSeries[] = [];
  const markers: EuiMarker[] = [];
  graph.items.forEach((item, order) => {
    const key = `${item.uid ?? item.role}.${item.curve ?? item.role}.${order}`;
    const model = item.model;
    if (item.role === "device") bands.push({ id: key, label: model.title, points: modelPoints(model) });
    else if (item.role === "damage" || item.role === "starting") {
      // The legacy view adds empty curves with no title
      if (model.xval.length)
        series.push({ id: key, label: model.title, role: item.role, points: modelPoints(model), showPoints: true });
    } else {
      const axis = item.role === "limit" ? "y" : "x";
      const value = axis === "y" ? model.yval[0] : model.xval[0];
      if (value === undefined || value === null || !Number.isFinite(value)) return;
      markers.push({ id: key, label: model.title, role: item.role, axis, value });
    }
  });
  return { title: graph.title, x: CURRENT_AXIS(graph.x_limits), y: TIME_AXIS(graph.y_limits), bands, series, markers };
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
    y: { label: "Diversity factor", unit: "", range: [y[0] ?? 0, y[1] ?? 1.5] },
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

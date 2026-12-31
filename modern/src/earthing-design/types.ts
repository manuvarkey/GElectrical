// SPDX-License-Identifier: GPL-3.0-or-later
// Data of the earthing design module (ADR 0080) as the backend sends it
// (modern/backend/services/earthing_design.py). Lengths are in metres; x is to
// the right and y upwards on the plan, z is negative below the ground.
import type { EuiFieldMessage, EuiFieldSchema, EuiFieldValue } from "@kavilgroup/engineering-ui";

export type PlanPoint = [x: number, y: number];
export type FieldValues = Record<string, EuiFieldValue>;

/** Shape of an electrode: straight conductors and plates (corner points). */
export interface ElectrodeShape {
  lines: [x1: number, y1: number, z1: number, x2: number, y2: number, z2: number][];
  plates: [x: number, y: number, z: number][][];
  /** Space of the backfill around the metal; null without backfill. */
  backfill: BackfillShape | null;
}

export interface BackfillShape {
  /** Pieces seen from above, without corners that point inwards; their points all go in the same direction. */
  plan: PlanPoint[][];
  /** Depths below the ground (m). */
  top: number;
  bottom: number;
}

export interface ElectrodeType {
  type: string;
  name: string;
  icon: string;
  tooltip: string;
  /** Drawn point by point (a strip); others are placed at a point. */
  drawn: boolean;
  values: FieldValues;
  field_schema: EuiFieldSchema[];
}

export type MapKind = "potential" | "touch" | "step";

/** A kind of outline and how it is drawn. */
export interface OutlineStyle {
  kind: string;
  name: string;
  /** SVG path of the symbol: lines on a 24 x 24 grid. */
  symbol: string;
  /** Directions of the hatching (degrees, anticlockwise from the horizontal). */
  hatch: number[];
}

/** earthing_design.types */
export interface DesignTypes {
  electrodes: ElectrodeType[];
  outlines: OutlineStyle[];
  maps: { kind: MapKind; name: string }[];
}

export interface LayoutSummary {
  uid: string;
  name: string;
  networks: string[];
  solved: boolean;
  /** The result belongs to the present geometry. */
  current: boolean;
}

/** earthing_design.layouts */
export interface LayoutList {
  layouts: LayoutSummary[];
  /** Earth networks of the project that are in no layout. */
  free_networks: { uid: string; name: string; r_earth: number }[];
  /** False if the design data was made with a newer version of the program. */
  editable: boolean;
}

export interface LayoutNetwork {
  uid: string;
  name: string;
  r_earth: number;
  basis: string;
  /** Number of electrodes. */
  electrodes: number;
  solved: boolean;
}

export interface Electrode {
  uid: string;
  type: string;
  network: string;
  values: FieldValues;
  points?: PlanPoint[];
  title: string;
  shape: ElectrodeShape;
  field_schema: EuiFieldSchema[];
}

export interface Outline {
  uid: string;
  kind: string;
  name: string;
  /** Earth network the metal is connected to, or null. */
  network: string | null;
  /** Without a network: metal without a connection to earth, which is checked too, or only for reference. */
  isolated: boolean;
  points: PlanPoint[];
}

/** One result of an electrode or an earth network. */
export interface ResultRow {
  caption: string;
  value: number;
  unit: string;
  tooltip: string;
}

export interface LayoutResult {
  /** Identifies the electrodes and soil that were calculated. */
  hash: string;
  networks: string[];
  /** Resistance matrix (ohm) in the order of `networks`: earth resistances on the diagonal, transfer resistances beside it. */
  r: number[][];
  elements: number;
  /** Largest relative change of an earth resistance with elements of twice the size; null if not known. */
  check: number | null;
  check_ok: boolean;
  check_limit: number;
  current: boolean;
  /** Voltage to remote earth by network (V) for the earth currents of the layout; null without currents. */
  voltages: Record<string, number> | null;
  /** Results by earth network, and by electrode for the earth currents of the layout. */
  network_results: Record<string, ResultRow[]>;
  electrode_results: Record<string, ResultRow[]>;
  /** Current density of the electrodes for the earth currents of the layout; null without currents. */
  density: Density | null;
  /** Can the concrete around an electrode split? By electrode in concrete; `ok` is null where it cannot be checked. */
  concrete: Record<string, { current: number; limit: number | null; ok: boolean | null; text: string }> | null;
}

export type SoilLayer = "upper" | "lower";

/** Average current density of each electrode (A/m²) against the limit. With two soil layers that of its worst part. */
export interface Density {
  electrodes: Record<string, number>;
  /** At the metal inside a backfill, for information only: the values above are at the edge of the soil. */
  metal: Record<string, number>;
  /** Limit of each electrode, which depends on the soil layer; null if there is none. */
  limits: Record<string, number> | null;
  /** Layer of the worst part of each electrode. Uniform soil counts as the upper layer. */
  layers: Record<string, SoilLayer>;
  /** The worst electrode, which is nearest to its limit or furthest above it, with its value and limit. */
  value: number;
  electrode: string;
  limit: number | null;
  ok: boolean | null;
  /** Electrodes above the limit. */
  over: string[];
  /** Why there is no limit. */
  note: string;
  standard: string;
}

/** earthing_design.layout */
/** Readings of the soil with four pins, and what Python finds from them. */
export interface SoilMeasurements {
  values: FieldValues;
  field_schema: EuiFieldSchema[];
  /** Resistance (ohm), resistivity (ohm metre), and how far the curve is from the reading (%). */
  readings: { use: boolean; spacing: number; resistance: number; resistivity: number; difference: number | null }[];
  /** The two layers found; null with too few readings. */
  soil: { rho_upper: number; rho_lower: number; layer_depth: number } | null;
  /** Largest difference (%) of the readings that are used. */
  largest: number | null;
  /** Spacing and resistivity along the curve of the soil found. */
  curve: [spacing: number, resistivity: number][];
  /** Ranges of the chart axes; null without readings. */
  ranges: { spacing: [number, number]; resistivity: [number, number] } | null;
  messages: EuiFieldMessage[];
  /** What the fit does, and what to keep in mind. */
  notes: string[];
}

export interface LayoutDetail {
  uid: string;
  name: string;
  values: FieldValues;
  field_schema: EuiFieldSchema[];
  /** Soil used: resistivity (ohm metre) of uniform soil or of the upper layer. The lower layer and the depth where it
   *  starts (m) are null for uniform soil. `text`: the soil in words. */
  soil: { rho: number; rho_lower: number | null; layer_depth: number | null; text: string };
  networks: LayoutNetwork[];
  electrodes: Electrode[];
  outlines: Outline[];
  /** Lines of the voltages along them. */
  lines: ProfileLine[];
  measurements: SoilMeasurements;
  /** Earth current into the soil by network (A), negative back out of it. */
  currents: Record<string, number>;
  /** Fault of the analysis that the currents are from; null if they are typed. `current`: the present results still
   *  have the same currents and duration (null: there are no present results). */
  fault: { node: string; name: string; i_k1_ka: number; current: boolean | null } | null;
  /** Fault duration that the limits are for, and where it comes from. */
  duration: { text: string; basis: string };
  extent: [x0: number, y0: number, x1: number, y1: number] | null;
  result: LayoutResult | null;
  limits: { touch: number | null; step: number | null; note: string };
  /** What the user should look at, with the uids of the items. */
  warnings: { text: string; uids: string[] }[];
}

/** Entry of earthing_design.faults: a line-to-earth fault of the last analysis. */
export interface EarthFault {
  node: string;
  name: string;
  u_kv: number | null;
  i_k1_ka: number;
  /** How long the fault lasts, and which device gives this time. */
  duration: string;
  basis: string;
  currents: Record<string, number>;
  voltages: Record<string, number> | null;
  /** Highest average current density of an electrode (A/m²); null if the calculation is not up to date. */
  density: { value: number; limit: number | null; ok: boolean | null } | null;
}
export interface FaultList {
  faults: EarthFault[];
  /** Node of a fault that is above the limit of the current density, and further above it than the chosen fault. */
  worse_density: string | null;
  /** The project was changed since the analysis. */
  stale: boolean;
}

/** Values that are shown in one colour. */
export interface Band {
  from: number;
  to: number;
  /** Above the limit. */
  over: boolean;
}

/** Colour band of a map (V). */
export interface MapBand extends Band {
  /** SVG path (mm, y upwards) of everything from `from` upwards: the higher bands are drawn over it. */
  path: string;
}

/** Contour line of a map. */
export interface MapLine {
  /** V */
  value: number;
  path: string;
  /** Where the value is written (m). */
  label: PlanPoint;
  /** Length of the longest part (m). */
  length: number;
}

/** Highest touch voltage of an outline: `value` (V) at `at`, `metal` is the voltage of the metal to remote earth. */
export interface OutlineResult {
  value: number;
  at: PlanPoint;
  metal: number;
  /** Within the limit; null without a limit. */
  ok: boolean | null;
}

/** Result of the earthing_design.outlines job: the touch voltage of the outlines without the map. */
export interface OutlineTouch {
  outlines: Record<string, OutlineResult>;
  limit: number | null;
}

/** Result of the earthing_design.profile job: voltages along a line, at the distances from its start. */
export interface VoltageProfile {
  distance: number[];
  potential: number[];
  /** Touch voltage of `network`, the earth network with the highest voltage, at every point. */
  touch: number[];
  step: number[];
  network: string;
  /** `note` says why a limit is missing. */
  limits: { touch: number | null; step: number | null; note: string };
  start: PlanPoint;
  end: PlanPoint;
  /** Places of the electrodes and outlines along the line (m from its start). */
  crossings: {
    electrodes: { uid: string; at: number }[];
    /** A fence gives the place where the line crosses it: `from` equals `to`. */
    outlines: { uid: string; from: number; to: number }[];
  };
}

/** A line of the voltages along it, kept in the layout and printed in the report. */
export interface ProfileLine {
  uid: string;
  name: string;
  points: [PlanPoint, PlanPoint];
}

/** Result of the earthing_design.map job. */
export interface VoltageMap {
  layout: string;
  kind: MapKind;
  name: string;
  x0: number;
  y0: number;
  spacing: number;
  nx: number;
  ny: number;
  /** Base64 of little-endian float32 rows from y0 upwards; NaN where there is no value. */
  values: string;
  min: number | null;
  max: number | null;
  at: PlanPoint | null;
  limit: number | null;
  within_limit: boolean | null;
  bands: MapBand[];
  lines: MapLine[];
  /** Highest touch voltage by outline. */
  outlines: Record<string, OutlineResult>;
  standard: string;
  /** Touch voltage worked out everywhere, because no outline is connected to an earth network. */
  everywhere: boolean;
  hash: string;
  currents: Record<string, number>;
}

/** earthing_design.shape: an electrode that is about to be placed, at (0, 0). */
export interface FloatingElectrode {
  values: FieldValues;
  shape: ElectrodeShape;
  field_schema: EuiFieldSchema[];
}

/** earthing_design.mesh: the elements of the calculation. */
export interface ElementMesh {
  /** Middle of each element. */
  loc: [x: number, y: number, z: number][];
  /** What it is a piece of: a plate, a flat strip, or a rod or round conductor. */
  kind: ("plate" | "strip" | "round")[];
  /** Vectors along the two sides of a piece (m); a round one has no second side. */
  along: [x: number, y: number, z: number][];
  across: [x: number, y: number, z: number][];
  /** Radius of a round piece (m), otherwise 0. */
  radius: number[];
  /** Pieces of the edge of a backfill, where the current enters the soil. They are not metal. */
  backfill: boolean[];
  network: string[];
  /** Electrode (uid) of each element. */
  electrode: string[];
  /** Current of each electrode into the soil (A) by uid; null without earth currents. */
  electrode_currents: Record<string, number> | null;
  /** Current of each element into the soil (A), and for its surface (A/m²); null without earth currents. */
  current: number[] | null;
  density: number[] | null;
  /** Colours of the density. */
  bands: Band[] | null;
}

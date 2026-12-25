// SPDX-License-Identifier: GPL-3.0-or-later
// Data of the earthing design module (ADR 0080) as the backend sends it
// (modern/backend/services/earthing_design.py). Lengths are in metres; x is to
// the right and y upwards on the plan, z is negative below the ground.
import type { EuiFieldSchema, EuiFieldValue } from "@kavilgroup/engineering-ui";

export type PlanPoint = [x: number, y: number];
export type FieldValues = Record<string, EuiFieldValue>;

/** Shape of an electrode: straight conductors and plates (corner points). */
export interface ElectrodeShape {
  lines: [x1: number, y1: number, z1: number, x2: number, y2: number, z2: number][];
  plates: [x: number, y: number, z: number][][];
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
}

/** earthing_design.layout */
export interface LayoutDetail {
  uid: string;
  name: string;
  values: FieldValues;
  field_schema: EuiFieldSchema[];
  /** Soil resistivity used (ohm metre). */
  rho: number;
  networks: LayoutNetwork[];
  electrodes: Electrode[];
  outlines: Outline[];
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
}
export interface FaultList {
  faults: EarthFault[];
  /** The project was changed since the analysis. */
  stale: boolean;
}

/** Colour band of a map (V). */
export interface MapBand {
  from: number;
  to: number;
  /** Above the limit. */
  over: boolean;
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
  outlines: Record<string, { value: number; at: PlanPoint; metal: number }>;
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
  /** From end to end of a piece of a strip or rod; null for an element of a plate, which is a disc. */
  span: ([x: number, y: number, z: number] | null)[];
  /** At a right angle to a disc. */
  normal: [x: number, y: number, z: number][];
  /** Radius of the conductor or the disc (m). */
  radius: number[];
  network: string[];
  /** Electrode (uid) of each element. */
  electrode: string[];
  /** Current of each electrode into the soil (A) by uid; null without earth currents. */
  electrode_currents: Record<string, number> | null;
  /** Current of each element into the soil (A); null without earth currents. */
  current: number[] | null;
}

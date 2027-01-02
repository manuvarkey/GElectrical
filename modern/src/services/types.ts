// SPDX-License-Identifier: GPL-3.0-or-later
// Backend DTOs used by the shell (docs/architecture/backend-protocol.md).
// Hand-written subset of modern/backend/schemas/; generation from the JSON
// Schemas is proposed (frontend.md §4) once the DTO set settles.
import type { EuiFieldSchema, EuiFieldValue } from "@kavilgroup/engineering-ui";
import type { SceneElement, SheetScene, WidthCode } from "../schematic/types";

export interface BackendErrorData {
  code: string;
  message: string;
  field?: string;
  details?: unknown;
}

export interface HistoryState {
  can_undo: boolean;
  can_redo: boolean;
  undo_text: string;
  redo_text: string;
  undo_count: number;
  redo_count: number;
}

export interface AnalysisSettingsSummary {
  diagnostics: boolean;
  powerflow: boolean;
  pf_method: string;
  three_phase: boolean;
  sc_sym: boolean;
  sc_gf: boolean;
}

export interface AnalysisSummary {
  job: string;
  revision: number;
  stale: boolean;
  completed: boolean;
  error: string | null;
  steps: string[];
  diagnostics_ret_code: number | null;
  rules_check_ready: boolean;
  rules_checked: boolean;
  settings: AnalysisSettingsSummary;
  duration_s: number | null;
}

/** Values of the analysis settings dialog (E01, `analysis.settings`). */
export interface AnalysisDialogValues {
  diagnostics: boolean;
  powerflow: boolean;
  pf_method: string;
  three_phase: boolean;
  sc_sym: boolean;
  sc_gf: boolean;
}

export interface AnalysisDialogSettings {
  values: AnalysisDialogValues;
  pf_methods: string[];
}

export interface SheetSummary {
  uid: string;
  name: string;
  sheet_no: string;
}

export interface ProjectState {
  session: string;
  path: string | null;
  revision: number;
  dirty: boolean;
  history: HistoryState;
  sheets: SheetSummary[];
  analysis: AnalysisSummary | null;
}

/** Answer of `project.open`. */
export interface OpenedProject extends ProjectState {
  /** What the user should know about the opened project. */
  warning: string | null;
}

export interface SessionList {
  sessions: ProjectState[];
  active: string | null;
}

export interface RuntimeInfo {
  name: string;
  version: string;
  protocol: number;
  /** Python and main package versions (display name -> version). */
  components?: Record<string, string>;
}

export interface RecentProject {
  path: string;
  name: string;
  exists: boolean;
}

export interface BackendScene extends SheetScene {
  stroke_widths: Record<WidthCode, number>;
  /** Node markers of current results (`id` is the node key), or null. */
  overlay: SceneElement[] | null;
}

/** Earthing systems of a document (`drawing.earthing`, ADR 0037): topology only, no analysis. */
export type EarthingSystem = "TN-S" | "TN-C" | "TN-C-S" | "TT" | "IT";

export interface EarthingElement {
  /** Resolved system, null when no source feeds the element. */
  system: EarthingSystem | null;
  /** uid of the source or busbar that sets the system. */
  origin: string | null;
  /** For example `TT (from B3)`. */
  label: string;
  /** Index of the region (`EarthingData.zones`), null without a source. */
  region: number | null;
}

/** Region: an earthing zone (ends at transformers) split at its busbar overrides. */
export interface EarthingZone {
  index: number;
  /** Earthing zone of the region (shared by its override regions). */
  zone: number;
  system: EarthingSystem | null;
  /** Sources of the zone have different systems (rule E-02). */
  conflict: boolean;
  /** uid and reference of the source or override busbar that sets the system. */
  origin: string;
  origin_ref: string;
  /** Set by a busbar override; `parent` is the system above the busbar. */
  override: boolean;
  parent: EarthingSystem | null;
  /** Sources of the zone. */
  sources: string[];
  source_refs: string[];
  imd_provided: boolean;
  c_leak_uf: number;
  elements: string[];
}

export interface EarthingOverride {
  uid: string;
  ref: string;
  system: EarthingSystem;
  parent: EarthingSystem | null;
  /** The override is allowed below its parent system (rule E-01). */
  valid: boolean;
}

export interface EarthingData {
  default: EarthingSystem;
  elements: Record<string, EarthingElement>;
  zones: EarthingZone[];
  overrides: EarthingOverride[];
}

/** Field schema as the backend sends it (graph limits and labels of graph and data fields). */
export interface FieldSchema extends EuiFieldSchema {
  graph_options?: GraphOptions | null;
  /** The choices are a project list the user can edit (earth networks, ADR 0047). */
  project_list?: "earth_networks" | null;
}

export interface GraphOptions {
  x_limits: number[];
  y_limits: number[];
  x_label: string;
  y_label: string;
}

/** Legacy graph model: `{mode, title, xval, yval}`. */
export interface GraphModel {
  mode: number;
  title: string;
  xval: number[];
  yval: number[];
}

/** Value of a `data` field (protection or damage curve). */
export interface CurveData {
  type: "protection" | "damage";
  parameters: Record<string, unknown>;
  data: unknown;
  /** `[title, models]` or empty. */
  graph_model: [string, GraphModel[]] | [];
}

export interface ElementDetail {
  uid: string;
  code: string;
  name: string;
  sheet_uid: string;
  /** Raw values: graph and data fields hold structured values. */
  fields: Record<string, unknown>;
  field_schema: FieldSchema[];
  field_state: Record<string, { enabled: boolean; editable: boolean }>;
  /** The element has an equipment database. */
  database?: boolean;
}

/** drawing.selection: common properties of several elements of one type. */
export interface SelectionDetail {
  common: boolean;
  code: string | null;
  name: string | null;
  uids: string[];
  fields: Record<string, unknown>;
  field_schema: FieldSchema[];
  mixed: string[];
  database?: boolean;
}

export interface FieldPage {
  fields: FieldSchema[];
  values: Record<string, EuiFieldValue>;
  /** Values of a new project / fresh program settings (reset to default). */
  defaults?: Record<string, EuiFieldValue>;
}

/** project.settings */
export interface ProjectSettings {
  pages: Record<string, FieldPage>;
}

/** Report definition (report.definition, ADR 0031). */
export type ReportKind = string;
export type ReportOrientation = "" | "portrait" | "landscape";
export interface ReportSignature {
  caption: string;
  name: string;
}
export interface ReportSection {
  id: string;
  kind: ReportKind;
  /** Empty: the default title of the kind. */
  title: string;
  enabled: boolean;
  /** Empty: the default orientation of the kind. */
  orientation: ReportOrientation;
  body?: string;
  signatures?: ReportSignature[];
  /** Tables with chosen columns by key (ADR 0032). */
  tables?: Record<string, ReportTable>;
  /** Options of the kind by key. */
  options?: Record<string, boolean | string>;
}
export interface ReportTable {
  enabled: boolean;
  /** Column keys in print order; `null`: the default columns. */
  columns: string[] | null;
}
export interface ReportTableInfo {
  key: string;
  label: string;
  columns: { key: string; label: string }[];
}
export interface ReportDefinition {
  schema_version: number;
  title: string;
  reference: string;
  revision: string;
  issue_date: string;
  paper: string;
  /** Report text and graph fonts "<family> <size>"; empty parts use the program settings (ADR 0032). */
  font: string;
  graph_font: string;
  sections: ReportSection[];
}
export interface ReportKindInfo {
  kind: ReportKind;
  label: string;
  repeatable: boolean;
  default_title: string;
  default_orientation: "portrait" | "landscape";
  /** Its page sizes follow from its content; the orientation is not used. */
  fixed_pages: boolean;
  /** Choices of this kind of section, drawn by the form (ADR 0070). */
  options: ReportOptionInfo[];
  /** Its tables with chosen columns. */
  tables: ReportTableInfo[];
}
export interface ReportOptionInfo {
  key: string;
  caption: string;
  tooltip: string;
  default: boolean | string;
  /** Empty: an on or off option. */
  choices: { value: string; label: string }[];
}
export interface ReportSettings {
  definition: ReportDefinition;
  defaults: ReportDefinition;
  /** Set when parts of the saved definition cannot be used by this version. */
  warning: string;
  kinds: ReportKindInfo[];
  templates: Record<"notes" | "signoff", Omit<ReportSection, "id">>;
  /** Report text and graph fonts of the program settings ("<family> <size>"). */
  default_font: string;
  default_graph_font: string;
  font_families: string[];
  /** Smallest and largest font size (pt). */
  font_sizes: [number, number];
  papers: string[];
  orientations: string[];
  limits: { sections: number; signatures: number };
}
/** Result of the report.preview job */
export interface ReportPreview {
  html: string;
  /** The preview includes current analysis results. */
  results: boolean;
}

/** Load profiles: `{key: [title, graphs]}`. */
export type LoadProfiles = Record<string, [string, GraphModel[]]>;

/** earthnetworks.get entry (ADR 0047): an earth network and the elements on it. */
export interface EarthNetwork {
  uid: string;
  name: string;
  /** Resistance to remote earth (ohm); 0 is an ideal earth. */
  r_earth: number;
  basis: string;
  notes: string;
  members: string[];
  /** Layout of the earthing design that works out the resistance (ADR 0080); null if it is entered here. */
  layout: { uid: string; name: string; current: boolean } | null;
}

/** Connection point of an element on an earth network (ADR 0047 §7). */
export interface EarthNetworkMark {
  /** neutral: neutral earth; body: body earth (transformer tank, generator frame); busbar: busbar earth; return: earth of the LV protective conductors at a transformer. */
  point: "neutral" | "body" | "busbar" | "return";
  /** Winding of a three-winding transformer ("mv" or "lv"); "" otherwise. */
  winding: string;
  /** Standard designation of the earth: RB system earth, RE substation earth, RA installation earth, PE the LV return earth of a transformer; null if the voltage is unknown. */
  designation: string | null;
  network: string;
  /** Text of the badge: the designation, with the winding of a three-winding transformer; "E" if the voltage is unknown. */
  label: string;
  /** Badge on the sheet: x, y, width, height. */
  box: [number, number, number, number];
  /** Width of the filled block with the label, at the left of the badge. */
  tag_width: number;
}

/** Worst earth potential rise of each earth network, from the last completed analysis. */
export interface EarthNetworkEpr {
  /** Worst earth potential rise (V) per network uid; networks without a value are left out. */
  values: Record<string, number>;
  /** True when the project changed after the analysis. */
  stale: boolean;
}

/** earthnetworks.overlay: the earth network overlay, from the inputs, plus the worst earth potential rise of the last analysis. */
export interface EarthNetworkOverlay {
  /** Networks with their members. */
  networks: EarthNetwork[];
  /** Connection points in use, per element uid. */
  marks: Record<string, EarthNetworkMark[]>;
  /** Return conductor ends that are not connected, per line uid: positions on the line's sheet. */
  open_ends: Record<string, [number, number][]>;
  /** Badge text size in drawing units: the element text size (Drawing Font setting). */
  font_size: number;
  /** Worst earth potential rise per network; null without a completed analysis. */
  epr: EarthNetworkEpr | null;
}

/** Judgement of a value in the results overlay (ADR 0067). */
export type ResultState = "ok" | "near" | "over" | "unknown";

/** One value of the results overlay. */
export interface ResultValue {
  /** Element uid or node key. */
  key: string;
  ref: string;
  value: number | null;
  limit: number | null;
  /** Null for a result without a limit: `band` then tells its range. */
  state: ResultState | null;
  band?: number;
  text: string;
  note: string;
  /** Elements to colour: the element, or the wires and busbars of the node. */
  uids: string[];
  /** Sheet uid and position of a node on each of its sheets. */
  at: [sheet: string, x: number, y: number][];
  /** Where to draw the coloured boxes and the badges (drawing units). */
  boxes: ResultPlace[];
  badges: ResultPlace[];
}
export type ResultPlace = [sheet: string, x: number, y: number, width: number, height: number];

export interface ResultQuantity {
  id: string;
  group: string;
  caption: string;
  description: string;
  over: "node" | "element";
  limit_caption: string;
  /** Texts of the ranges of values without a limit, lowest first. */
  bands: string[];
  /** Words and sign of each state; the sign is a path in a 10 x 10 box. */
  states: Record<ResultState, { label: string; sign: string }>;
  /** Why there are no values, else null. */
  missing: string | null;
  values: ResultValue[];
}

/** Results that can be shown over the drawing (`analysis.overlay`). */
export interface ResultOverlay {
  summary: AnalysisSummary;
  /** Badge text size in drawing units (Drawing Font setting). */
  font_size: number;
  quantities: ResultQuantity[];
}

/** earthnetworks.set entry: no uid for a new network. */
export interface EarthNetworkInput {
  uid?: string;
  name: string;
  r_earth: number;
  notes: string;
}

/** earthnetworks.couplings entry (ADR 0081): two earth networks that act on each other through the soil. */
export interface SoilCoupling {
  a: string;
  b: string;
  /** Transfer resistance (ohm). */
  r_ohm: number;
  /** Name of the earthing layout it comes from. */
  layout: string;
}

/** earthnetworks.links entry (ADR 0047 phase 3c): a conductor between two earth networks. */
export interface EarthLink {
  uid: string;
  name: string;
  /** uid of one network. */
  a: string;
  /** uid of the other network. */
  b: string;
  /** Resistance (ohm). */
  r_ohm: number;
  /** Reactance (ohm). */
  x_ohm: number;
  notes: string;
}

/** earthnetworks.set link entry: no uid for a new link. */
export interface EarthLinkInput {
  uid?: string;
  name: string;
  a: string;
  b: string;
  r_ohm: number;
  x_ohm: number;
  notes: string;
}

/** loadprofiles.library entry. */
export interface LibraryProfile {
  category: string;
  item: string;
  profile: [string, GraphModel[]];
  /** What the value 1.0 stands for, how to enter the load, and where the values come from. */
  basis: string;
  basis_help: string;
  source: string;
}

/** library.catalogue */
export interface LibraryCatalogue {
  database: string;
  categories: { category: string; items: string[] }[];
}

export interface CoordinationItem {
  role:
    | "device"
    | "damage"
    | "starting"
    | "limit"
    | "fault-min"
    | "fault-max"
    | "fault-sym-min"
    | "fault-sym-max"
    | "fault-lg-min"
    | "fault-lg-max"
    | "fault-lg-hv-min"
    | "fault-lg-hv-max"
    /** Selectivity limit Is of a protection device with its upstream device. */
    | "selectivity-limit"
    /** Let-through I²t or cut-off peak curve of a device (let-through graphs). */
    | "let-through"
    /** Level lines of the let-through graphs: withstand of a line, fuse pre-arcing I²t, breaker peak threshold. */
    | "withstand"
    | "withstand-pe"
    | "pre-arcing"
    | "peak-threshold"
    /** Prospective (non-limiting) reference line of the let-through graphs: Ik² × 0.03 s, n × Ik. */
    | "prospective";
  uid: string | null;
  curve: string | null;
  model: GraphModel;
  /** Shown only on request at first (node markers other than the largest and smallest current). */
  hidden?: boolean;
  /** Short name of a limit of the let-through graphs (k²S² W1). */
  symbol?: string;
}

export interface CoordinationGraph {
  title: string;
  x_limits: number[];
  y_limits: number[];
  x_label: string;
  y_label: string;
  /** Axis names and units; absent in older data (current against time). */
  axes?: { x: { label: string; unit: string }; y: { label: string; unit: string } };
  items: CoordinationItem[];
}

export interface CoordinationTab {
  uid: string;
  curve: "pcurve_l" | "pcurve_g" | "dcurve";
  title: string;
  element: FieldPage;
  parameters: FieldPage;
}

/** protection.coordination */
export interface Coordination {
  /** Time-current graphs, and the let-through I²t and cut-off peak graphs. */
  graphs: {
    line?: CoordinationGraph;
    ground?: CoordinationGraph;
    energy?: CoordinationGraph;
    peak?: CoordinationGraph;
  };
  tabs: CoordinationTab[];
  /** Element and result node names by uid (reference and type). */
  labels?: Record<string, string>;
  /** Voltages (kV) of the elements, highest first, and the one the curves are referred to. */
  voltages?: number[];
  base_kv?: number | null;
  /** Refers the currents of a `Study` to that voltage: current × `vn_curves_kv` / `base_curves_kv`. */
  base_curves_kv?: number | null;
}

/** Voltage the curves are referred to: a voltage in kV, the one most elements have, or the highest (null). */
export type CoordinationBase = number | "common" | null;

export type StudyPanel = "time" | "energy" | "peak";
export type StudyStatus = "passed" | "failed" | "warning" | "not_checked" | "program_error";

/** How a check stands over the fault current, for one type of fault. Currents are in A at `vn_kv`. */
export interface StudyStrip {
  /** Largest of all, three phase, or a fault of one phase (L-G or L-N, the larger). */
  fault: "max" | "3ph" | "lg";
  /** Part of the fault current that the upper device sees (L-G or L-N fault behind a transformer). */
  share: number;
  vn_kv: number | null;
  /** Use this one to place the currents on the axis, and `vn_kv` for texts. */
  vn_curves_kv: number | null;
  i_max_a: number;
  is_a: number | null;
  ik_min_a: number | null;
  intervals: {
    i_lo: number;
    i_hi: number;
    status: "selective" | "not_selective" | "not_proven" | "no_trip" | "protected" | "not_protected";
    method: string;
    /** Graph that shows why the status holds. */
    panel: StudyPanel;
  }[];
  /** Values at the currents `current_a`: lists of the same length, and the limits. */
  readout: ({ current_a: number[] } & Record<string, (number | null)[] | number>) | null;
}

export interface StudyCheck {
  /** `earth`: selectivity for earth faults (ADR 0076). */
  group: "selectivity" | "earth" | "protection" | "starting";
  /** Name of the group. */
  group_label: string;
  /** The upper device. */
  device: string;
  /** The lower device, line, transformer or motor. */
  element: string;
  status: StudyStatus;
  /** Selectivity: Total, Partial or Not selective; for earth faults also Not proven. */
  result: string;
  /** The verdict in words, and why: the rules that do not pass, or the reason. */
  verdict: string;
  reasons: string[];
  reason: string;
  rules: { id: string; caption: string; status: StudyStatus; reason: string }[];
  panels: StudyPanel[];
  strips: StudyStrip[];
  levels: {
    uid: string;
    panel: StudyPanel;
    vn_kv: number | null;
    vn_curves_kv: number | null;
    i_lo: number;
    i_hi: number;
  }[];
}

/** protection.study */
export interface Study {
  state: "current" | "edited" | "stale" | "none";
  checks: StudyCheck[];
  ranges: {
    uid: string;
    vn_kv: number | null;
    vn_curves_kv: number | null;
    ik_max_a: number | null;
    ik_min_a: number | null;
    isc_a: number | null;
  }[];
  /** References of the elements by uid. */
  refs: Record<string, string>;
}

export interface ResultField {
  code: string;
  caption: string;
  unit: string;
  type: string | null;
  value: unknown;
  decimal: number | null;
  /** Result graphs (time-series results, C05). */
  graph_options?: GraphOptions | null;
  /** Of each curve of a time series; the label is empty for a single curve. */
  statistics?: { label: string; min: number | null; avg: number | null; max: number | null }[];
  /** Short description of the result (shown as a tooltip). */
  tooltip?: string;
  /** Heading the result is shown under (Load flow, Short circuit, ...). */
  category?: string;
}

export interface NodeResult {
  key: string;
  gnode: number;
  members: [string, string][];
  /** [sheet uid, x, y] */
  positions: [string, number, number][];
  results: ResultField[];
}

export interface AnalysisMessage {
  category: string;
  severity: string;
  text: string;
  uids: string[];
  nodes: string[];
  /** Elements at the message's nodes (legacy select callback). */
  node_uids?: string[];
}

export interface AnalysisResults {
  summary: AnalysisSummary;
  elements: Record<string, ResultField[]>;
  nodes: NodeResult[] | null;
  diagnostics: AnalysisMessage[];
  rules: AnalysisMessage[] | null;
}

export interface JobInfo {
  job: string;
  session: string;
  kind: string;
  status: "queued" | "running" | "finished" | "failed" | "cancelled";
  revision: number;
  fraction: number;
  message: string | null;
  stage: string | null;
  error?: BackendErrorData;
  result?: unknown;
}

/** analysis.start / export.* answer. */
export interface JobStarted {
  job: string;
  status: string;
}

export type ChangeKind =
  | "document"
  | "project"
  | "loadprofiles"
  | "sheet"
  | "sheet_removed"
  | "element_added"
  | "element"
  | "element_removed"
  | "analysis"
  | "saved";

export type BackendEvent =
  | {
      event: "changed";
      session: string;
      revision: number;
      changes: { kind: ChangeKind; uids?: string[] }[];
      source: string;
      dirty: boolean;
      /** Undo label of the command (commands, undo and redo). */
      label?: string;
    }
  | {
      event: "progress";
      session: string;
      job: string;
      kind: string;
      stage: string;
      fraction: number;
      message: string | null;
    }
  | ({ event: "job_finished" } & JobInfo)
  | { event: "session_closed"; session: string }
  | ({ event: "mcp_status" } & Omit<McpStatus, "token">);

/** A skill library of the MCP server (mcp.status). */
export interface McpSkillLibrary {
  id: string;
  name: string;
  description: string;
  bundled: boolean;
}

export type McpAccess = "read" | "read-write";

/** mcp.status: listener state and settings; `token` only in replies, never in events. */
export interface McpStatus {
  running: boolean;
  enabled: boolean;
  port: number;
  url: string;
  access: McpAccess;
  token?: string;
  requests: number;
  last_tool: string;
  last_activity: string | null;
  error: string | null;
  skill_library: string;
  skills: {
    libraries: McpSkillLibrary[];
    active_library: string;
    requested_library: string;
    user_directory: string | null;
    issues: string[];
  };
  tools: string[];
}

/** mcp.configure values. */
export interface McpSettings {
  enabled?: boolean;
  port?: number;
  access?: McpAccess;
  skill_library?: string;
  regenerate_token?: boolean;
}

/** catalog.element_types entry. */
export interface ElementType {
  code: string;
  name: string;
  group: string | null;
  icon: string | null;
  tooltip: string;
  advanced: boolean;
  ports: [number, number][];
  fields: EuiFieldSchema[];
}

/** blocks.list: a reusable block (ADR 0085); `error` says why its file cannot be used. */
export interface BlockItem {
  source: "user" | "bundled";
  category: string;
  name: string;
  /** The files of the block, at least one. Their options select one ({}: no variants). */
  variants: BlockVariant[];
  error: string | null;
}

export interface BlockVariant {
  id: string;
  name: string;
  description: string;
  options: Record<string, string>;
}

export interface ElementCatalog {
  groups: string[];
  types: ElementType[];
}

/** drawing.floating_scene: what an insert or paste would place, attachment port at (0, 0). */
export interface FloatingScene {
  elements: SceneElement[];
  port_count: number;
  rotatable: boolean;
  /** Fields of the new element (palette inserts only; null for paste). */
  values: Record<string, unknown> | null;
  field_schema: EuiFieldSchema[] | null;
  stroke_widths: Record<WidthCode, number>;
}

/** Result of every command (backend-protocol.md §3). */
export interface CommandResult<T = unknown> {
  value: T;
  changes: { kind: ChangeKind; uids?: string[] }[];
  label: string | null;
  revision: number;
  preview: boolean;
}

export interface SheetElement {
  uid: string;
  code: string;
  name: string;
  fields: Record<string, unknown>;
}

/** drawing.sheet (detail adds field schemas). */
export interface SheetDetail {
  uid: string;
  index: number;
  name: string;
  fields: Record<string, EuiFieldValue>;
  sheet_no: string;
  field_schema: EuiFieldSchema[];
  elements: SheetElement[];
}

export interface FontWarning {
  code: string;
  caption: string;
  family: string;
  fallback: string;
}

/** Desktop interface font: family and size as CSS text (`11pt`, `12px`). */
export interface DesktopFont {
  family?: string | null;
  size?: string | null;
}

/** settings.get: program settings pages. */
export interface ProgramSettings {
  pages: Record<string, FieldPage>;
  library_dir: string;
  font_warnings: FontWarning[];
  drawing_font: { family: string; size: number | null };
  /** Graph view font (size in points; null: default). */
  graph_font?: { family: string; size: number | null };
  /** Window font: empty family is the system font; size in points (null: default). */
  interface_font?: { family: string; size: number | null };
  /** Windows interface font (system metrics; size as CSS text); empty elsewhere. */
  desktop_font?: DesktopFont;
  /** Installed font families with the bundled ones (A11). */
  font_families?: string[];
  /** Fonts shipped with GElectrical (osifont, Iosevka). */
  bundled_fonts?: string[];
  /** Window view state: panel widths and dialog sizes in px (settings.set_view). */
  view?: Record<string, ViewValue>;
}

/** A view state value: a size or [width, height] in px. */
export type ViewValue = number | number[];

/** protection.curve_field */
/** Short-circuit data of a line protection curve (the curve file's let-through block). */
export interface LetThroughView {
  /** Facts in plain words: source, current limiting, Icw, Ii min, the chart used. */
  rows: { label: string; value: string; tooltip: string }[];
  /** Let-through I²t and cut-off peak of the charts for the device's rating. */
  graphs: { energy?: CoordinationGraph; peak?: CoordinationGraph };
}

export interface CurveField {
  uid: string;
  curve: string;
  caption: string;
  value: CurveData | null;
  /** `hidden`: while the parameter `code` has this value, `fields` do not apply. */
  parameters: FieldPage & { hidden: { code: string; value: EuiFieldValue; fields: string[] }[] };
  loadable: boolean;
  /** Line protection curve only; null without short-circuit data. */
  let_through?: LetThroughView | null;
}

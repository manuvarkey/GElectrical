// SPDX-License-Identifier: GPL-3.0-or-later
// Typed backend client (frontend.md §4). Backend method names appear only
// here, in services/ and in composables; components receive data and emit
// intents. Several requests may be in flight; the transport matches replies.
import { createBridgeTransport, createTauriTransport, inTauri, type Transport } from "./transport";
import type {
  AnalysisDialogSettings,
  AnalysisDialogValues,
  AnalysisResults,
  BackendErrorData,
  BackendEvent,
  BackendScene,
  CommandResult,
  Coordination,
  CoordinationBase,
  CurveField,
  EarthLink,
  EarthNetwork,
  EarthNetworkOverlay,
  EarthingData,
  BlockItem,
  ElementCatalog,
  ElementDetail,
  FloatingScene,
  JobInfo,
  JobStarted,
  LibraryCatalogue,
  LibraryProfile,
  LoadProfiles,
  McpSettings,
  McpStatus,
  ProgramSettings,
  ProjectSettings,
  OpenedProject,
  ProjectState,
  RecentProject,
  ReportDefinition,
  ReportPreview,
  ReportSettings,
  ResultOverlay,
  RuntimeInfo,
  SelectionDetail,
  SessionList,
  SheetDetail,
  ViewValue,
  Study,
  SoilCoupling,
} from "./types";

export type Orientation = "vertical" | "horizontal";
type Params = Record<string, unknown>;

export class BackendError extends Error {
  readonly code: string;
  readonly field?: string;
  readonly details?: unknown;

  constructor(data: BackendErrorData) {
    super(data.message);
    this.name = "BackendError";
    this.code = data.code;
    this.field = data.field;
    this.details = data.details;
  }
}

function asBackendError(error: unknown): BackendError {
  if (error instanceof BackendError) return error;
  if (error && typeof error === "object" && "code" in error && "message" in error) {
    return new BackendError(error as BackendErrorData);
  }
  return new BackendError({ code: "BACKEND_ERROR", message: String(error) });
}

export class BackendClient {
  constructor(readonly transport: Transport) {}

  async request<T>(method: string, params?: Record<string, unknown>, session?: string): Promise<T> {
    try {
      return (await this.transport.request(method, params, session)) as T;
    } catch (error) {
      throw asBackendError(error);
    }
  }

  onEvent(listener: (event: BackendEvent) => void): () => void {
    return this.transport.onEvent(listener);
  }

  onExit(listener: (detail: { status: string; stderr: string[] }) => void): () => void {
    return this.transport.onExit(listener);
  }

  // runtime ------------------------------------------------------------------
  info = () => this.request<RuntimeInfo>("runtime.info");
  sessions = () => this.request<SessionList>("session.list");
  createSession = () => this.request<ProjectState>("session.create");
  activateSession = (session: string) => this.request<{ active: string }>("session.activate", { session });
  closeSession = (session: string) => this.request<unknown>("session.close", { session });
  elementTypes = (advanced: boolean) => this.request<ElementCatalog>("catalog.element_types", { advanced });
  icons = () => this.request<Record<string, string>>("catalog.icons");
  /** SVG text of selection list images by name (C01). */
  images = (names: string[]) => this.request<Record<string, string>>("catalog.images", { names });
  settings = () => this.request<ProgramSettings>("settings.get");
  // MCP server (M13): desktop-only control, never reachable from MCP tools
  mcpStatus = () => this.request<McpStatus>("mcp.status");
  mcpConfigure = (values: McpSettings) => this.request<McpStatus>("mcp.configure", { values });
  mcpStart = () => this.request<McpStatus>("mcp.start");
  mcpStop = () => this.request<McpStatus>("mcp.stop");
  mcpRefreshSkills = () => this.request<McpStatus>("mcp.refresh_skills");
  mcpSkillsFolder = () => this.request<{ path: string }>("mcp.open_skills_folder");
  setSettings = (values: Record<string, Params>) => this.request<ProgramSettings>("settings.set", { values });
  /** Saves window view state (panel widths, dialog sizes); null removes a key. */
  setView = (values: Record<string, ViewValue | null>) =>
    this.request<{ view: Record<string, ViewValue> }>("settings.set_view", { values });
  recent = () => this.request<RecentProject[]>("recent.list");
  removeRecent = (path: string) => this.request<RecentProject[]>("recent.remove", { path });

  // project (per session) ----------------------------------------------------
  state = (session: string) => this.request<ProjectState>("project.state", {}, session);
  newProject = (session: string) => this.request<ProjectState>("project.new", {}, session);
  open = (session: string, path: string) => this.request<OpenedProject>("project.open", { path }, session);
  save = (session: string) => this.request<ProjectState>("project.save", {}, session);
  saveAs = (session: string, path: string) => this.request<ProjectState>("project.save_as", { path }, session);

  // drawing ------------------------------------------------------------------
  scene = (session: string, sheet: string, results = true) =>
    this.request<BackendScene>("drawing.scene", { sheet, results }, session);
  element = (session: string, uid: string) => this.request<ElementDetail>("drawing.element", { uid }, session);
  /** Earthing systems from the topology (ADR 0037). */
  earthing = (session: string) => this.request<EarthingData>("drawing.earthing", {}, session);

  sheet = (session: string, sheet: string) => this.request<SheetDetail>("drawing.sheet", { sheet }, session);
  floatingScene = (session: string, sheet: string, source: { code: string } | { text: string }, options: Params) =>
    this.request<FloatingScene>("drawing.floating_scene", { sheet, ...source, ...options }, session);
  copy = (session: string, uids: string[]) => this.request<{ text: string }>("drawing.copy", { uids }, session);
  /** Reusable blocks (ADR 0085); `block` gives clipboard text for drawing.paste. */
  blocks = () => this.request<{ blocks: BlockItem[] }>("blocks.list");
  block = (source: BlockItem["source"], id: string) => this.request<{ text: string }>("blocks.get", { source, id });
  saveBlock = (session: string, uids: string[], values: { name: string; category: string; description: string }) =>
    this.request<{ id: string }>("blocks.save", { uids, ...values }, session);
  deleteBlock = (id: string) => this.request<{ deleted: string }>("blocks.delete", { id });
  selection = (session: string, uids: string[]) =>
    this.request<SelectionDetail>("drawing.selection", { uids }, session);
  projectSettings = (session: string) => this.request<ProjectSettings>("project.settings", {}, session);
  reportDefinition = (session: string) => this.request<ReportSettings>("report.definition", {}, session);
  /** Starts the HTML preview of the report (job); `definition` previews unapplied settings. */
  reportPreview = (session: string, definition?: ReportDefinition) =>
    this.request<JobStarted>("report.preview", definition ? { definition } : {}, session);

  // equipment library, load profiles, protection (M11) ---------------------------
  catalogue = (session: string, uid: string, search = "") =>
    this.request<LibraryCatalogue>("library.catalogue", { uid, search }, session);
  libraryItem = (session: string, uid: string, category: string, item: string) =>
    this.request<{ values: Record<string, string> }>("library.item", { uid, category, item }, session);
  loadProfiles = (session: string) => this.request<LoadProfiles>("loadprofiles.get", {}, session);
  profileLibrary = (session: string) => this.request<LibraryProfile[]>("loadprofiles.library", {}, session);
  earthNetworkOverlay = (session: string) => this.request<EarthNetworkOverlay>("earthnetworks.overlay", {}, session);
  earthNetworks = (session: string) => this.request<EarthNetwork[]>("earthnetworks.get", {}, session);
  soilCouplings = (session: string) => this.request<SoilCoupling[]>("earthnetworks.couplings", {}, session);
  earthLinks = (session: string) => this.request<EarthLink[]>("earthnetworks.links", {}, session);
  coordination = (session: string, uids: string[], base: CoordinationBase = null) =>
    this.request<Coordination>("protection.coordination", { uids, base }, session);
  protectionStudy = (session: string, uids: string[]) => this.request<Study>("protection.study", { uids }, session);
  protectionPath = (session: string, uid: string) =>
    this.request<{ uids: string[] }>("protection.path", { uid }, session);
  curveField = (session: string, uid: string, curve: string) =>
    this.request<CurveField>("protection.curve_field", { uid, curve }, session);
  exportProtectionSettings = (session: string, uids: string[], path: string) =>
    this.request<{ path: string; written: boolean }>("protection.export_settings", { uids, path }, session);

  /** A command (backend-protocol.md §3); `revision` is sent as `if_revision`. */
  command<T = unknown>(session: string, method: string, params: Params, revision?: number) {
    const sent = revision === undefined ? params : { ...params, if_revision: revision };
    return this.request<CommandResult<T>>(method, sent, session);
  }

  undo = (session: string) => this.request<{ revision?: number }>("history.undo", {}, session);
  redo = (session: string) => this.request<{ revision?: number }>("history.redo", {}, session);

  // analysis and exports (jobs) -----------------------------------------------
  analysisSettings = (session: string) => this.request<AnalysisDialogSettings>("analysis.settings", {}, session);
  /** Runs the analysis; `settings` are stored in the project first (one undo entry when they change). */
  startAnalysis = (session: string, options: { settings?: AnalysisDialogValues; rulesCheck?: boolean } = {}) =>
    this.request<JobStarted>(
      "analysis.start",
      {
        ...(options.settings ? { settings: options.settings } : {}),
        rules_check: options.rulesCheck ?? false,
      },
      session,
    );
  clearResults = (session: string) => this.request<unknown>("analysis.clear", {}, session);
  rulesCheck = (session: string) => this.request<JobStarted>("analysis.rules_check", {}, session);
  cancelJob = (session: string, job: string) => this.request<unknown>("analysis.cancel", { job }, session);
  job = (session: string, job: string) => this.request<JobInfo>("analysis.job", { job }, session);
  results = (session: string) => this.request<AnalysisResults>("analysis.results", {}, session);
  resultOverlay = (session: string) => this.request<ResultOverlay>("analysis.overlay", {}, session);
  exportDrawing = (session: string, path: string, withResults: boolean) =>
    this.request<JobStarted>("export.drawing_pdf", { path, with_results: withResults }, session);
  exportReportPdf = (session: string, path: string) => this.request<JobStarted>("export.report_pdf", { path }, session);
  exportReportHtml = (session: string, path: string) =>
    this.request<JobStarted>("export.report_html", { path }, session);
  /** Every output in one folder: graphs, network data, report and drawing. */
  exportAll = (session: string, folder: string) => this.request<JobStarted>("export.all", { folder }, session);
  exportNetworkJson = (session: string, path: string) =>
    this.request<JobStarted>("export.network_json", { path }, session);
  exportNetworkGraph = (session: string, path: string) =>
    this.request<JobStarted>("export.network_html", { path }, session);
  exportEarthGraph = (session: string, path: string) =>
    this.request<JobStarted>("export.earth_html", { path }, session);
  exportChartPdf = (session: string, path: string, svg: string) =>
    this.request<JobStarted>("export.chart_pdf", { path, svg }, session);
  printPdf = (session: string, withResults: boolean) =>
    this.request<JobStarted>("export.print_pdf", { with_results: withResults }, session);
}

let client: BackendClient | null = null;

/** The application's backend client (Tauri in the desktop app, the dev bridge in a browser). */
export function useBackendClient(): BackendClient {
  client ??= new BackendClient(inTauri() ? createTauriTransport() : createBridgeTransport());
  return client;
}

/** Replaces the client (tests). */
export function setBackendClient(value: BackendClient | null): void {
  client = value;
}

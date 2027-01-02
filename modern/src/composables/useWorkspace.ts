// SPDX-License-Identifier: GPL-3.0-or-later
// Open projects (one backend session each), the unsaved-work guard, and the
// per-document caches of backend state: project state, sheet scenes,
// analysis results and the running job (frontend.md §3–5). Python owns the
// state; this module only caches backend responses and reloads them when a
// `changed` event arrives. View state (active sheet, selection) is kept per
// document.
import { computed, reactive, ref, shallowRef, watch } from "vue";
import { BackendError, type BackendClient } from "../services/backend";
import { choosePath, openPath as openWithSystem } from "../services/native";
import type {
  AnalysisDialogSettings,
  AnalysisDialogValues,
  AnalysisResults,
  BackendEvent,
  BackendScene,
  EarthingData,
  ResultOverlay,
  EarthNetworkOverlay,
  JobStarted,
  ProjectState,
  RecentProject,
} from "../services/types";
import { chartFileName } from "../chartExport";
import type { EarthingFocus } from "../earthing";
import { useDialogs } from "./useDialogs";

export interface RunningJob {
  id: string;
  kind: "analysis" | "rules_check" | "export" | "print" | "design";
  label: string;
  stage: string;
  fraction: number;
  /** Exports: what to report when the job finishes. */
  output?: string;
  /** Jobs of a design module: what to do with the result, and when there is none. */
  handler?: JobHandler;
}

export interface JobHandler {
  finished: (job: string) => Promise<void>;
  /** Failed, cancelled or not started (`message` is null if the user cancelled it). */
  stopped?: (message: string | null) => void;
}

export interface ProjectDocument {
  id: string;
  state: ProjectState;
  activeSheet: string;
  scenes: Record<string, BackendScene>;
  selection: string[];
  /** The selection came from a message: drawn in the warning colour (B26). */
  highlight: boolean;
  results: AnalysisResults | null;
  job: RunningJob | null;
  /** Changes made by AI assistants (MCP) since the last review, newest last (mcp.md §4). */
  aiChanges: AiChange[];
  /** Earthing systems (ADR 0037), loaded while the earthing view is on; null otherwise. */
  earthing: EarthingData | null;
  /** Earth networks (ADR 0047 §7), loaded with the earthing systems; null otherwise. */
  earthNetworks: EarthNetworkOverlay | null;
  /** Zone or earth network shown alone in the earthing overlay; null shows all zones. */
  earthingFocus: EarthingFocus | null;
  /** Results overlay (ADR 0067), loaded while it is shown and an analysis has completed; null otherwise. */
  resultOverlay: ResultOverlay | null;
}

/** One MCP command as reported by its `changed` event. */
export interface AiChange {
  revision: number;
  label: string;
  /** Elements added or changed (removed elements cannot be shown). */
  uids: string[];
  removed: number;
  time: string;
}

/** AI change of a `changed` event from an MCP tool, or null for other sources. */
export function aiChange(event: Extract<BackendEvent, { event: "changed" }>, now = new Date()): AiChange | null {
  if (event.source !== "mcp") return null;
  const kinds = event.changes.map((change) => change.kind);
  if (kinds.every((kind) => kind === "analysis" || kind === "saved")) return null;
  const uids: string[] = [];
  let removed = 0;
  for (const change of event.changes) {
    if (change.kind === "element_removed") removed += change.uids?.length ?? 0;
    else if (change.kind === "element_added" || change.kind === "element") uids.push(...(change.uids ?? []));
  }
  const label = event.label ?? (kinds.includes("document") ? "AI: Replaced the project" : "AI: Changed the project");
  return { revision: event.revision, label, uids, removed, time: now.toLocaleTimeString() };
}

/** The analysis settings dialog (E01) of a document. */
export interface AnalysisDialogState {
  session: string;
  settings: AnalysisDialogSettings;
}

export interface Notice {
  tone: "success" | "info" | "warning" | "danger";
  title: string;
  text?: string;
  /** Stays until the user closes it. */
  keep?: boolean;
}

type JobFinished = Extract<BackendEvent, { event: "job_finished" }>;

export const PROJECT_EXTENSION = "gepro";

export function fileName(path: string | null): string {
  if (!path) return "";
  const parts = path.split(/[\\/]/);
  return parts[parts.length - 1] ?? path;
}

export function documentTitle(doc: Pick<ProjectDocument, "state">): string {
  return fileName(doc.state.path).replace(/\.gepro$/, "") || "Untitled";
}

function pristine(doc: ProjectDocument): boolean {
  return !doc.state.path && !doc.state.dirty && doc.state.history.undo_count === 0;
}

export function createWorkspace(client: BackendClient, notify: (notice: Notice) => void) {
  const dialogs = useDialogs();
  const documents = ref<ProjectDocument[]>([]);
  const activeId = ref("");
  const recent = shallowRef<RecentProject[]>([]);
  const connected = ref(false);
  const backendError = ref("");
  const analysisDialog = shallowRef<AnalysisDialogState | null>(null);

  const active = computed(() => documents.value.find((doc) => doc.id === activeId.value) ?? null);
  const activeScene = computed(() => {
    const doc = active.value;
    return doc ? (doc.scenes[doc.activeSheet] ?? null) : null;
  });
  const hasUnsaved = computed(() => documents.value.some((doc) => doc.state.dirty));

  function find(id: string): ProjectDocument | undefined {
    return documents.value.find((doc) => doc.id === id);
  }

  function report(error: unknown, title: string) {
    const text = error instanceof Error ? error.message : String(error);
    notify({ tone: "danger", title, text });
  }

  function adopt(state: ProjectState): ProjectDocument {
    const existing = find(state.session);
    if (existing) {
      existing.state = state;
      return existing;
    }
    const doc = reactive<ProjectDocument>({
      id: state.session,
      state,
      activeSheet: state.sheets[0]?.uid ?? "",
      scenes: {},
      selection: [],
      highlight: false,
      results: null,
      job: null,
      aiChanges: [],
      earthing: null,
      earthNetworks: null,
      earthingFocus: null,
      resultOverlay: null,
    }) as ProjectDocument;
    documents.value = [...documents.value, doc];
    return doc;
  }

  // -- loading ---------------------------------------------------------------

  async function loadScene(doc: ProjectDocument, sheet = doc.activeSheet) {
    if (!sheet) return;
    const scene = await client.scene(doc.id, sheet, true);
    doc.scenes = { ...doc.scenes, [sheet]: scene };
  }

  async function loadResults(doc: ProjectDocument) {
    const summary = doc.state.analysis;
    if (!summary) {
      doc.results = null;
      return;
    }
    try {
      doc.results = await client.results(doc.id);
    } catch (error) {
      if (error instanceof BackendError && error.code === "NOT_FOUND") doc.results = null;
      else throw error;
    }
  }

  /** Earthing view (ADR 0037, ADR 0047): while on, each document's earthing
   *  systems and earth networks follow its revisions. */
  const earthingView = ref(false);

  async function loadEarthing(doc: ProjectDocument) {
    if (!earthingView.value) {
      doc.earthing = null;
      doc.earthNetworks = null;
      doc.earthingFocus = null;
      return;
    }
    const [earthing, networks] = await Promise.all([client.earthing(doc.id), client.earthNetworkOverlay(doc.id)]);
    doc.earthing = earthing;
    doc.earthNetworks = networks;
    // A zone or network shown alone may be gone after an edit
    const focus = doc.earthingFocus;
    if (
      (focus?.kind === "zone" && !earthing.zones.some((zone) => zone.index === focus.index)) ||
      (focus?.kind === "network" && !networks.networks.some((item) => item.uid === focus.uid))
    )
      doc.earthingFocus = null;
  }

  watch([earthingView, activeId], () => {
    const doc = active.value;
    if (!doc) return;
    if (earthingView.value && !doc.earthing) {
      void loadEarthing(doc).catch((error) => report(error, "Could not load the earthing systems"));
    }
    if (!earthingView.value)
      for (const item of documents.value) {
        item.earthing = null;
        item.earthNetworks = null;
        item.earthingFocus = null;
      }
  });

  /** Results overlay (ADR 0067): while on, each document's overlay follows its
   *  results. The chosen result is kept for all documents. */
  const resultsView = ref(false);
  const resultsQuantity = ref("voltage_drop");
  const shownQuantity = computed(() => {
    const quantities = active.value?.resultOverlay?.quantities ?? [];
    return quantities.find((item) => item.id === resultsQuantity.value) ?? quantities[0] ?? null;
  });

  async function loadResultOverlay(doc: ProjectDocument) {
    const wanted = resultsView.value && doc.state.analysis?.completed;
    doc.resultOverlay = wanted ? await client.resultOverlay(doc.id) : null;
  }

  watch([resultsView, activeId], () => {
    const doc = active.value;
    if (!doc) return;
    if (!resultsView.value) for (const item of documents.value) item.resultOverlay = null;
    else if (!doc.resultOverlay)
      void loadResultOverlay(doc).catch((error) => report(error, "Could not load the results overlay"));
  });

  /** One overlay at a time: both colour the elements. */
  function toggleOverlay(overlay: "earthing" | "results") {
    earthingView.value = overlay === "earthing" && !earthingView.value;
    resultsView.value = overlay === "results" && !resultsView.value;
  }

  /** The newest reload of each document. */
  const reloads = new Map<string, Promise<void>>();

  /** Reloads state, results and the active scene; other sheets reload when shown.
   *  The shown scene is replaced only when the new one has arrived, so the
   *  editor stays mounted (view, focus) across edits. */
  function refresh(doc: ProjectDocument): Promise<void> {
    const reload = reloadDocument(doc);
    reloads.set(doc.id, reload);
    return reload;
  }

  const refreshes = new Map<string, number>();
  async function reloadDocument(doc: ProjectDocument) {
    // Edits can follow each other faster than the reloads: an older reload never overwrites a newer one
    const token = (refreshes.get(doc.id) ?? 0) + 1;
    refreshes.set(doc.id, token);
    const state = await client.state(doc.id);
    if (refreshes.get(doc.id) !== token) return;
    doc.state = state;
    if (!doc.state.sheets.some((sheet) => sheet.uid === doc.activeSheet)) {
      doc.activeSheet = doc.state.sheets[0]?.uid ?? "";
    }
    await loadResults(doc);
    await loadEarthing(doc);
    await loadResultOverlay(doc);
    let sheet: string;
    let scene: BackendScene | null;
    // Another sheet may be shown while its scene loads: then load that one
    do {
      sheet = doc.activeSheet;
      scene = sheet ? await client.scene(doc.id, sheet, true) : null;
      if (refreshes.get(doc.id) !== token) return;
    } while (sheet !== doc.activeSheet);
    doc.scenes = scene ? { [sheet]: scene } : {};
    if (scene) {
      // Deleted or undone elements leave the selection
      const present = new Set([...scene.elements.map((e) => e.id), ...(scene.overlay ?? []).map((n) => n.id)]);
      const kept = doc.selection.filter((id) => present.has(id));
      if (kept.length !== doc.selection.length) doc.selection = kept;
    }
  }

  async function refreshActive() {
    if (active.value) await refresh(active.value).catch((error) => report(error, "Could not refresh the project"));
  }

  async function refreshRecent() {
    try {
      recent.value = await client.recent();
    } catch (error) {
      report(error, "Recent projects unavailable");
    }
  }

  // -- events ----------------------------------------------------------------

  // Events and request replies travel separately (Tauri events / SSE), so a
  // fast job can finish before its start request has answered.
  const finishedEarly = new Map<string, JobFinished>();

  function rememberFinished(event: JobFinished) {
    finishedEarly.set(event.job, event);
    if (finishedEarly.size > 50) finishedEarly.delete(finishedEarly.keys().next().value!);
  }

  /** Waits for the new results of an analysis or rules check. The backend sends "changed" just before the
   *  end of such a job, and that event has started the reload. */
  async function resultsLoaded(doc: ProjectDocument) {
    await reloads.get(doc.id);
  }

  function finishJob(doc: ProjectDocument, event: JobFinished) {
    const job = doc.job;
    if (!job) return;
    doc.job = null;
    if (event.status !== "finished")
      job.handler?.stopped?.(event.status === "failed" ? (event.error?.message ?? "") : null);
    if (event.status === "failed") {
      notify({ tone: "danger", title: `${job.label} failed`, text: event.error?.message });
    } else if (event.status === "cancelled") {
      notify({ tone: "info", title: `${job.label} cancelled` });
    } else if (job.handler) {
      void job.handler.finished(event.job).catch((error) => report(error, `${job.label} failed`));
    } else if (job.kind === "export") {
      notify({ tone: "success", title: `${job.label} finished`, text: job.output });
    } else if (job.kind === "print") {
      void openPrintPdf(doc, event.job);
    } else {
      void resultsLoaded(doc)
        .then(() => {
          const summary = doc.state.analysis;
          if (summary?.error) notify({ tone: "warning", title: `${job.label} stopped`, text: summary.error });
          else notify({ tone: "success", title: `${job.label} finished` });
        })
        .catch(() => undefined); // the reload itself reports an error
    }
  }

  function onEvent(event: BackendEvent) {
    if (event.event === "mcp_status") return;
    const doc = find(event.session);
    if (!doc) return;
    if (event.event === "changed") {
      const change = aiChange(event);
      if (change) {
        doc.aiChanges = [...doc.aiChanges, change].slice(-200);
        notify({ tone: "info", title: change.label });
      }
      doc.state = { ...doc.state, revision: event.revision, dirty: event.dirty };
      const kinds = new Set(event.changes.map((change) => change.kind));
      if (kinds.has("saved") && kinds.size === 1) {
        void client.state(doc.id).then((state) => (doc.state = state));
        return;
      }
      void refresh(doc).catch((error) => report(error, "Could not refresh the project"));
    } else if (event.event === "progress") {
      if (doc.job?.id === event.job) doc.job = { ...doc.job, stage: event.stage, fraction: event.fraction };
    } else if (event.event === "job_finished") {
      if (doc.job?.id === event.job) finishJob(doc, event);
      else rememberFinished(event);
    } else if (event.event === "session_closed") {
      documents.value = documents.value.filter((item) => item.id !== event.session);
    }
  }

  // -- start-up --------------------------------------------------------------

  async function init() {
    try {
      await client.info();
      connected.value = true;
      client.onEvent(onEvent);
      client.onExit((detail) => {
        connected.value = false;
        backendError.value = `Backend stopped (${detail.status})`;
        notify({ tone: "danger", title: "The calculation backend stopped", text: detail.stderr.slice(-3).join("\n") });
      });
      const list = await client.sessions();
      for (const state of list.sessions) adopt(state);
      activeId.value = list.active && find(list.active) ? list.active : (documents.value[0]?.id ?? "");
      if (!documents.value.length) await newDocument();
      await Promise.all(documents.value.map((doc) => refresh(doc)));
      await refreshRecent();
    } catch (error) {
      connected.value = false;
      backendError.value = error instanceof Error ? error.message : String(error);
      report(error, "Backend unavailable");
    }
  }

  // -- documents -------------------------------------------------------------

  async function activate(id: string) {
    if (!find(id)) return;
    activeId.value = id;
    try {
      await client.activateSession(id);
      const doc = find(id)!;
      if (!doc.scenes[doc.activeSheet]) await loadScene(doc);
    } catch (error) {
      report(error, "Could not switch project");
    }
  }

  async function newDocument() {
    try {
      const state = await client.createSession();
      const doc = adopt(state);
      await refresh(doc);
      await activate(doc.id);
    } catch (error) {
      report(error, "Could not create a project");
    }
  }

  /** Opens a project file (A02, A03); a path already open activates its document. */
  async function openPath(path: string) {
    const already = documents.value.find((doc) => doc.state.path === path);
    if (already) {
      await activate(already.id);
      return;
    }
    const target = active.value && pristine(active.value) ? active.value : null;
    let created: string | null = null;
    try {
      const session = target?.id ?? (created = (await client.createSession()).session);
      const state = await client.open(session, path);
      const doc = adopt(state);
      doc.selection = [];
      doc.activeSheet = state.sheets[0]?.uid ?? "";
      await refresh(doc);
      await activate(doc.id);
      notify({ tone: "success", title: "Project opened", text: state.path ?? path });
      if (state.warning) notify({ tone: "warning", title: "Check the trip curves", text: state.warning, keep: true });
    } catch (error) {
      if (created) await client.closeSession(created).catch(() => undefined);
      report(error, `Could not open ${fileName(path)}`);
    } finally {
      await refreshRecent();
    }
  }

  async function openDialog() {
    const path = await choosePath({
      kind: "open",
      title: "Open project",
      extension: PROJECT_EXTENSION,
      filterName: "GElectrical project",
    });
    if (path) await openPath(path);
  }

  async function saveAs(doc = active.value): Promise<boolean> {
    if (!doc) return false;
    const path = await choosePath({
      kind: "save",
      title: "Save project as",
      defaultPath: doc.state.path ?? `${documentTitle(doc)}.${PROJECT_EXTENSION}`,
      extension: PROJECT_EXTENSION,
      filterName: "GElectrical project",
    });
    if (!path) return false;
    try {
      doc.state = await client.saveAs(doc.id, path);
      notify({ tone: "success", title: "Project saved", text: doc.state.path ?? undefined });
      await refreshRecent();
      return true;
    } catch (error) {
      report(error, "Could not save the project");
      return false;
    }
  }

  async function save(doc = active.value): Promise<boolean> {
    if (!doc) return false;
    if (!doc.state.path) return saveAs(doc);
    try {
      doc.state = await client.save(doc.id);
      notify({ tone: "success", title: "Project saved", text: doc.state.path ?? undefined });
      return true;
    } catch (error) {
      report(error, "Could not save the project");
      return false;
    }
  }

  /** Unsaved-work guard (A07): true when the documents may be discarded. */
  async function confirmDiscard(docs: ProjectDocument[]): Promise<boolean> {
    const dirty = docs.filter((doc) => doc.state.dirty);
    if (!dirty.length) return true;
    const choice = await dialogs.askUnsaved(dirty.map(documentTitle));
    if (choice === "cancel") return false;
    if (choice === "discard") return true;
    for (const doc of dirty) {
      await activate(doc.id);
      if (!(await save(doc))) return false;
    }
    return true;
  }

  async function close(id: string) {
    const doc = find(id);
    if (!doc || !(await confirmDiscard([doc]))) return;
    const index = documents.value.indexOf(doc);
    try {
      await client.closeSession(id);
    } catch (error) {
      report(error, "Could not close the project");
      return;
    }
    documents.value = documents.value.filter((item) => item.id !== id);
    if (!documents.value.length) await newDocument();
    else if (activeId.value === id) await activate(documents.value[Math.max(0, index - 1)]!.id);
  }

  /** Window close (A07): asks about every unsaved document. */
  async function confirmExit(): Promise<boolean> {
    return confirmDiscard(documents.value);
  }

  // -- view state --------------------------------------------------------------

  async function showSheet(uid: string) {
    const doc = active.value;
    if (!doc) return;
    doc.activeSheet = uid;
    if (!doc.scenes[uid]) await loadScene(doc, uid).catch((error) => report(error, "Could not load the sheet"));
  }

  function select(ids: string[]) {
    if (!active.value) return;
    active.value.selection = ids;
    active.value.highlight = false;
  }

  /** Selects message targets in the warning colour (B26), showing the sheet of
   *  the first element. Node messages select the elements at the nodes, as the
   *  legacy select callback did, and the result node markers. */
  async function reveal(uids: string[], nodes: string[] = [], nodeUids: string[] = []) {
    const doc = active.value;
    if (!doc) return;
    uids = [...uids, ...nodeUids.filter((uid) => !uids.includes(uid))];
    const ids = [...uids, ...nodes];
    const onSheet = (sheet: string) => doc.scenes[sheet]?.elements.some((e) => uids.includes(e.id));
    let sheet = doc.state.sheets.find((s) => onSheet(s.uid))?.uid;
    if (!sheet && uids.length) {
      const detail = await client.element(doc.id, uids[0]!).catch(() => null);
      sheet = detail?.sheet_uid;
    }
    if (!sheet && nodes.length) {
      const node = doc.results?.nodes?.find((n) => n.key === nodes[0]);
      sheet = node?.positions[0]?.[0];
    }
    if (sheet && sheet !== doc.activeSheet) await showSheet(sheet);
    doc.selection = ids;
    doc.highlight = ids.length > 0;
  }

  // -- analysis and exports --------------------------------------------------

  async function startJob(
    doc: ProjectDocument,
    kind: RunningJob["kind"],
    label: string,
    start: () => Promise<JobStarted>,
    output?: string,
    handler?: JobHandler,
  ) {
    if (doc.job) {
      notify({ tone: "warning", title: `${doc.job.label} is still running` });
      return;
    }
    try {
      const started = await start();
      doc.job = { id: started.job, kind, label, stage: "queued", fraction: 0, output, handler };
      const early = finishedEarly.get(started.job);
      if (early) {
        finishedEarly.delete(started.job);
        finishJob(doc, early);
      }
    } catch (error) {
      report(error, `${label} could not start`);
      handler?.stopped?.(error instanceof Error ? error.message : String(error));
    }
  }

  /** A job of a design module on the active project (ADR 0080). */
  async function runJob(label: string, start: (session: string) => Promise<JobStarted>, handler: JobHandler) {
    const doc = active.value;
    if (doc) await startJob(doc, "design", label, () => start(doc.id), undefined, handler);
  }

  /** Opens the analysis settings dialog (E01); the run starts from the dialog. */
  async function analyse() {
    const doc = active.value;
    if (!doc) return;
    if (doc.job) {
      notify({ tone: "warning", title: `${doc.job.label} is still running` });
      return;
    }
    try {
      analysisDialog.value = { session: doc.id, settings: await client.analysisSettings(doc.id) };
    } catch (error) {
      report(error, "Analysis settings unavailable");
    }
  }

  /** Runs the analysis with the dialog values; they are stored in the project
   *  first (legacy dialog). */
  async function runAnalysis(values: AnalysisDialogValues) {
    const dialog = analysisDialog.value;
    const doc = dialog ? find(dialog.session) : undefined;
    analysisDialog.value = null;
    if (!doc) return;
    await startJob(doc, "analysis", "Analysis", () => client.startAnalysis(doc.id, { settings: values }));
  }

  /** Runs the analysis again with the settings of the project; `done` is called with the new results loaded. */
  async function rerunAnalysis(done: () => Promise<void>) {
    const doc = active.value;
    if (!doc) return;
    await startJob(doc, "analysis", "Analysis", () => client.startAnalysis(doc.id), undefined, {
      finished: async () => {
        await resultsLoaded(doc);
        const error = doc.state.analysis?.error;
        if (error) {
          notify({ tone: "warning", title: "Analysis stopped", text: error });
          return;
        }
        notify({ tone: "success", title: "Analysis finished" });
        await done();
      },
    });
  }

  /** Clears the results and the node markers (E10). */
  async function clearResults() {
    const doc = active.value;
    if (!doc?.state.analysis) return;
    try {
      await client.clearResults(doc.id);
      doc.highlight = false;
      notify({ tone: "info", title: "Analysis results cleared" });
    } catch (error) {
      report(error, "Could not clear the results");
    }
  }

  /** Print (F02 Changed): the drawing PDF opens in the system viewer, which prints it. */
  async function printDrawing() {
    const doc = active.value;
    if (!doc) return;
    const withResults = !!doc.state.analysis && !doc.state.analysis.stale && doc.state.analysis.completed;
    await startJob(doc, "print", "Print", () => client.printPdf(doc.id, withResults));
  }

  async function openPrintPdf(doc: ProjectDocument, job: string) {
    try {
      const info = await client.job(doc.id, job);
      const path = (info.result as { path?: string } | undefined)?.path;
      if (!path) return;
      await openWithSystem(path);
      notify({ tone: "info", title: "Drawing opened for printing", text: path });
    } catch (error) {
      report(error, "Could not open the drawing for printing");
    }
  }

  async function rulesCheck() {
    const doc = active.value;
    if (doc) await startJob(doc, "rules_check", "Rules check", () => client.rulesCheck(doc.id));
  }

  async function cancelJob() {
    const doc = active.value;
    if (doc?.job) await client.cancelJob(doc.id, doc.job.id).catch((error) => report(error, "Could not cancel"));
  }

  function suggested(doc: ProjectDocument, suffix: string): string {
    const base = doc.state.path ? doc.state.path.replace(/\.gepro$/, "") : documentTitle(doc);
    return `${base}${suffix}`;
  }

  async function exportDrawing() {
    const doc = active.value;
    if (!doc) return;
    const path = await choosePath({
      kind: "save",
      title: "Export drawing PDF",
      defaultPath: suggested(doc, ".pdf"),
      extension: "pdf",
      filterName: "PDF document",
    });
    if (!path) return;
    const withResults = !!doc.state.analysis && !doc.state.analysis.stale && doc.state.analysis.completed;
    await startJob(doc, "export", "Drawing export", () => client.exportDrawing(doc.id, path, withResults), path);
  }

  /** Graph view to PDF (graph dialog, curve and coordination views). */
  async function exportChartPdf(svg: string, name: string) {
    const doc = active.value;
    if (!doc) return;
    // Next to the project file, named after the graph
    const separator = doc.state.path?.includes("\\") ? "\\" : "/";
    const folder = doc.state.path ? doc.state.path.slice(0, doc.state.path.lastIndexOf(separator)) : "";
    const file = `${chartFileName(name)}.pdf`;
    const path = await choosePath({
      kind: "save",
      title: "Export graph PDF",
      defaultPath: folder ? `${folder}${separator}${file}` : file,
      extension: "pdf",
      filterName: "PDF document",
    });
    if (!path) return;
    await startJob(doc, "export", "Graph export", () => client.exportChartPdf(doc.id, path, svg), path);
  }

  /** The project report as one PDF file or one web page. */
  async function exportReport(format: "pdf" | "html") {
    const doc = active.value;
    if (!doc) return;
    const label = `Report ${format.toUpperCase()}`;
    const path = await choosePath({
      kind: "save",
      title: `Export report ${format.toUpperCase()}`,
      defaultPath: suggested(doc, `_report.${format}`),
      extension: format,
      filterName: format === "pdf" ? "PDF document" : "Web page",
    });
    if (!path) return;
    const start = format === "pdf" ? client.exportReportPdf : client.exportReportHtml;
    await startJob(doc, "export", `${label} export`, () => start(doc.id, path), path);
  }

  /** Every output in one folder: network graphs, network data, report and drawing (F06). */
  async function exportAll() {
    const doc = active.value;
    if (!doc) return;
    const folder = await choosePath({ kind: "folder", title: "Export all to folder" });
    if (!folder) return;
    await startJob(doc, "export", "Export of all outputs", () => client.exportAll(doc.id, folder), folder);
  }

  async function exportNetworkJson() {
    const doc = active.value;
    if (!doc) return;
    const path = await choosePath({
      kind: "save",
      title: "Export network JSON",
      defaultPath: suggested(doc, ".json"),
      extension: "json",
      filterName: "JSON file",
    });
    if (!path) return;
    await startJob(doc, "export", "Network export", () => client.exportNetworkJson(doc.id, path), path);
  }

  /** Graph of the power network or of the earth network as a web page (ADR 0067). */
  async function exportGraph(network: "power" | "earth") {
    const doc = active.value;
    if (!doc) return;
    const label = network === "power" ? "Network graph" : "Earth network graph";
    const path = await choosePath({
      kind: "save",
      title: `Export ${label.toLowerCase()}`,
      defaultPath: suggested(doc, network === "power" ? "_network.html" : "_earth_network.html"),
      extension: "html",
      filterName: "Web page",
    });
    if (!path) return;
    const start = network === "power" ? client.exportNetworkGraph : client.exportEarthGraph;
    await startJob(doc, "export", `${label} export`, () => start(doc.id, path), path);
  }

  /**
   * Undo and redo report the step taken, like the legacy infobar (A18). The
   * legacy "Nothing to undo" is not shown: the commands are disabled then.
   */
  let step: Promise<void> = Promise.resolve();
  /** Undo and redo that are still running. A command waits for them, as it must name the revision they give. */
  const settled = () => step;

  /** Runs one step of undo or redo. The reply gives the revision, as the `changed` event can come later. */
  async function takeStep(doc: ProjectDocument, call: () => Promise<{ revision?: number }>) {
    const reply = call().then(({ revision }) => {
      if (revision && revision > doc.state.revision) doc.state = { ...doc.state, revision };
    });
    step = reply.catch(() => undefined);
    await reply;
  }

  async function undo() {
    const doc = active.value;
    if (!doc) return;
    const { can_undo, undo_text } = doc.state.history;
    if (!can_undo) return;
    try {
      await takeStep(doc, () => client.undo(doc.id));
      notify({ tone: "info", title: undo_text || "Undo" });
    } catch (error) {
      report(error, "Undo failed");
    }
  }

  async function redo() {
    const doc = active.value;
    if (!doc) return;
    const { can_redo, redo_text } = doc.state.history;
    if (!can_redo) return;
    try {
      await takeStep(doc, () => client.redo(doc.id));
      notify({ tone: "info", title: redo_text || "Redo" });
    } catch (error) {
      report(error, "Redo failed");
    }
  }

  return {
    client,
    documents,
    activeId,
    active,
    activeScene,
    recent,
    connected,
    backendError,
    hasUnsaved,
    init,
    activate,
    newDocument,
    openPath,
    openDialog,
    save,
    saveAs,
    close,
    confirmExit,
    showSheet,
    select,
    reveal,
    /** Mark the AI changes of the active document as reviewed. */
    reviewAiChanges: () => {
      if (active.value) active.value.aiChanges = [];
    },
    analyse,
    runJob,
    analysisDialog,
    runAnalysis,
    rerunAnalysis,
    clearResults,
    printDrawing,
    rulesCheck,
    cancelJob,
    exportDrawing,
    exportChartPdf,
    exportReport,
    exportAll,
    exportNetworkJson,
    exportGraph,
    undo,
    settled,
    redo,
    refreshActive,
    refreshRecent,
    earthingView,
    resultsView,
    resultsQuantity,
    shownQuantity,
    toggleOverlay,
    removeRecent: async (path: string) => {
      recent.value = await client.removeRecent(path);
    },
  };
}

export type Workspace = ReturnType<typeof createWorkspace>;

// SPDX-License-Identifier: GPL-3.0-or-later
// Shell view state (panels, ribbon tab, theme, status bar) and the mapping of
// ribbon commands and shortcuts to workspace workflows. Engineering state
// lives in Python; documents and their caches live in useWorkspace.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { createNotificationQueue } from "@kavilgroup/engineering-ui/workspace";
import { useTheme } from "@kavilgroup/engineering-ui/theme";
import type { EuiDocumentItem, EuiStatusItem } from "@kavilgroup/engineering-ui";
import { useBackendClient, type BackendClient } from "../services/backend";
import {
  isDesktop,
  onCloseRequested,
  onOpenFiles,
  onWindowResized,
  openUrl,
  restoreWindow,
  setPathPrompt,
  setWindowTitle,
  showWindow,
  windowAction,
} from "../services/native";
import { HELP_URL } from "../links";
import { applicationMenu, headerActions, headerEndActions, type HeaderState } from "../header";
import { ribbonTabs, type RibbonState } from "../ribbon";
import type { LinkRequest } from "../components/LinkReferencesDialog.vue";
import type { PageValues } from "../components/FieldPagesDialog.vue";
import type { McpAction } from "../components/SettingsDialog.vue";
import type { McpSettings } from "../services/types";
import { createBlocks } from "./useBlocks";
import { useDialogs } from "./useDialogs";
import { createEarthingDesign } from "../earthing-design/useEarthingDesign";
import { createEditor, type RenumberMode } from "./useEditor";
import { createMcp } from "./useMcp";
import { createProperties } from "./useProperties";
import { createReport } from "./useReport";
import { createWorkspace, documentTitle, fileName } from "./useWorkspace";
import { flushView, setView, viewBox, viewSize } from "../viewState";

const REFERENCE_CODES = ["element_reference", "element_reference_box"];
/** Reference codes of unlinked cross references (ProjectModel.link_references). */
const UNLINKED_REFERENCES = ["", "?", "CR?"];

const STAGES: Record<string, string> = {
  queued: "Waiting",
  prepare: "Preparing",
  base_model: "Building network model",
  power_model: "Building power model",
  diagnostics: "Running diagnostics",
  powerflow: "Running power flow",
  sc_sym: "Symmetric short circuit",
  sc_gf: "Line-to-ground short circuit",
  results: "Collecting results",
  rules_check: "Rules check",
  export: "Exporting results",
  report_pdf: "Making the report",
  report_html: "Making the report",
  print_pdf: "Preparing the drawing",
  // Earthing design
  solve: "Calculating",
  potential: "Calculating",
  touch: "Calculating",
  step: "Calculating",
};

export interface SchematicHandle {
  fit(): void;
  zoomStep(direction: 1 | -1): void;
  focus(): void;
}

/** Shortcuts that act on the drawing, not on a focused text field. */
const EDITING_SHORTCUTS = new Set(["cut", "copy", "paste", "select-all", "undo", "redo"]);

/** Shortcuts of the drawing, which the Report tab does not show. */
const DRAWING_SHORTCUTS = new Set([
  "cut",
  "copy",
  "paste",
  "select-all",
  "wire",
  "group",
  "add-sheet",
  "zoom-in",
  "zoom-out",
  "zoom-fit",
]);
/** Commands that read the stored report settings or put others in their place. */
const REPORT_SETTINGS_USERS = new Set([
  "save",
  "save-as",
  "undo",
  "redo",
  "open",
  "analyse",
  "project-settings",
  "close-project",
  "close-window",
  "export-report-pdf",
  "export-report-html",
  "export-all",
]);

function inTextField(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null;
  if (!el?.tagName) return false;
  return el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName);
}

export function useShell(client: BackendClient = useBackendClient()) {
  const theme = useTheme();
  const dialogs = useDialogs();
  // A18: transient notices hide after the legacy infobar time
  // (core.constants.MESSAGE_TIMEOUT, 10 s); errors stay until dismissed.
  const notifications = createNotificationQueue({ defaultTimeout: 10_000 });
  const workspace = createWorkspace(client, ({ keep, ...notice }) =>
    notifications.notify(notice, keep ? 0 : undefined),
  );
  const editor = createEditor(workspace, (notice) => notifications.notify(notice));
  const properties = createProperties(workspace, editor, (notice) => notifications.notify(notice));
  const activeTab = ref("home");
  /** The Report tab shows the report in place of the drawing (ADR 0083). */
  const reportShown = computed(() => activeTab.value === "report");
  const report = createReport(workspace, reportShown, (notice) => notifications.notify(notice));
  const design = createEarthingDesign(workspace, editor, (notice) => notifications.notify(notice));
  // An element being placed does not wait behind the report
  watch(reportShown, (shown) => shown && editor.cancel());
  const blocks = createBlocks(workspace, editor, dialogs, (notice) => notifications.notify(notice));
  /** Page shown when the program settings open (for example "MCP"). */
  const settingsPage = ref<string | undefined>();
  const mcp = createMcp(
    client,
    (notice) => notifications.notify(notice),
    () => openSettings("MCP"),
  );

  // The Design tab shows the earthing design in place of the schematic (ADR
  // 0080); the tabs for work on the schematic and the Report tab leave it.
  // Other tabs keep what is shown.
  watch(activeTab, (tab) => {
    if (tab === "design") design.active = true;
    else if (tab === "home" || tab === "analysis" || tab === "report") design.active = false;
  });
  /** One row of ribbon icons (GEstimator compact ribbon), kept with the view state. */
  const ribbonCompact = ref(false);
  const panels = ref({ showLeft: true, showRight: true, showBottom: true });
  // Panel widths: defaults until the program settings load the saved ones
  const sizes = ref({ left: 260, right: 380, bottom: 150 });
  /** Report settings beside the preview: shown, and their width. */
  const reportPanel = ref(true);
  const reportWidth = ref(400);
  /** Panel sizes of the workspace; the left panel of the Report tab has its own width. */
  const workspaceSizes = computed({
    get: () => (reportShown.value ? { ...sizes.value, left: reportWidth.value } : sizes.value),
    set: (value) => {
      if (!reportShown.value) sizes.value = value;
      else {
        reportWidth.value = value.left;
        sizes.value = { ...value, left: sizes.value.left };
      }
    },
  });
  function restoreSizes() {
    ribbonCompact.value = viewSize("ribbon_compact", 0) === 1;
    watch(ribbonCompact, (value) => setView("ribbon_compact", value ? 1 : 0));
    sizes.value = {
      left: viewSize("left_width", sizes.value.left),
      right: viewSize("right_width", sizes.value.right),
      bottom: viewSize("bottom_height", sizes.value.bottom),
    };
    reportWidth.value = viewSize("report_width", reportWidth.value);
    watch(reportWidth, (value) => setView("report_width", value));
    watch(sizes, (value) => {
      setView("left_width", value.left);
      setView("right_width", value.right);
      setView("bottom_height", value.bottom);
    });
  }
  const inspectorTab = ref<"properties" | "results">("properties");
  const bottomTab = ref<"messages" | "ai">("messages");
  const settingsOpen = properties.settingsOpen;
  // MCP errors show on the MCP page while the program settings are open
  watch(settingsOpen, (open) => (mcp.open.value = open));

  async function openSettings(page?: string) {
    settingsPage.value = page;
    await mcp.load();
    await properties.openSettings();
  }

  /** Apply of the program settings: MCP settings first, then the setting pages. */
  async function applySettings(values: PageValues, mcpChanges: McpSettings | null) {
    if (mcpChanges && !(await mcp.configure(mcpChanges))) return;
    await properties.saveSettings(values);
  }

  /** Immediate actions of the MCP page. */
  function mcpAction(action: McpAction, values?: McpSettings) {
    switch (action) {
      case "configure":
        if (values) void mcp.configure(values);
        break;
      case "start":
        void mcp.start();
        break;
      case "stop":
        void mcp.stop();
        break;
      case "copy":
        void mcp.copyConfig();
        break;
      case "skills-folder":
        void mcp.openSkillsFolder();
        break;
      case "refresh-skills":
        void mcp.refreshSkills();
        break;
    }
  }
  const version = ref("");
  /** Python and main package versions of the backend (About dialog). */
  const components = ref<Record<string, string>>({});

  /** Opens a web page in the system browser; a refused or failed open shows a notice. */
  async function openWebPage(url: string) {
    try {
      await openUrl(url);
    } catch (error) {
      notifications.notify({ tone: "danger", title: "Could not open the link", text: `${url}: ${String(error)}` });
    }
  }
  const pointer = ref<[number, number] | null>(null);
  const zoom = ref(1);
  const schematic = ref<SchematicHandle | null>(null);

  const active = workspace.active;
  const summary = computed(() => active.value?.state.analysis ?? null);
  const hasResults = computed(() => !!summary.value && summary.value.completed && !summary.value.stale);
  const job = computed(() => active.value?.job ?? null);

  /** Shows the messages tab of the bottom panel, opening the panel if hidden. */
  function showMessages() {
    if (!panels.value.showBottom) panels.value = { ...panels.value, showBottom: true };
    bottomTab.value = "messages";
  }
  // New diagnostics or rules-check messages of the active project open the
  // messages pane. Switching projects or refreshing unchanged results does not.
  const messageKey = computed(() => {
    const results = active.value?.results;
    const messages = [...(results?.diagnostics ?? []), ...(results?.rules ?? [])];
    return messages.length ? JSON.stringify(messages.map((m) => [m.severity, m.category, m.text])) : "";
  });
  watch(
    () => [active.value?.id, messageKey.value] as const,
    ([id, key], [previousId, previousKey]) => {
      if (key && id === previousId && key !== previousKey) showMessages();
    },
  );
  /** Progress of the running job (A19), shown with a busy indicator in the status bar. */
  const busy = computed(() => {
    const running = job.value;
    if (!running) return "";
    return `${running.label}: ${STAGES[running.stage] ?? running.stage}… ${Math.round(running.fraction * 100)} %`;
  });

  const ribbonState = computed<RibbonState>(() => ({
    ...panels.value,
    dark: theme.resolved.value === "dark",
    connected: workspace.connected.value,
    running: !!job.value,
    canUndo: !!active.value?.state.history.can_undo,
    canRedo: !!active.value?.state.history.can_redo,
    hasResults: hasResults.value,
    anyResults: !!summary.value,
    undoText: active.value?.state.history.undo_text,
    redoText: active.value?.state.history.redo_text,
    // The edit commands and their shortcuts act on the design while it is shown
    selected: design.active ? design.selection.length : editor.selectedElements.value.length,
    nodesSelected: (active.value?.selection.length ?? 0) - editor.selectedElements.value.length,
    referenceSelected: !!selectedReference(),
    assemblySelected: selectedCodes().includes("element_assembly"),
    canDeleteSheet: (active.value?.state.sheets.findIndex((s) => s.uid === active.value?.activeSheet) ?? 0) > 0,
    drawing: editor.tool.value.mode,
    mcpAvailable: !!mcp.status.value,
    mcpRunning: mcp.running.value,
    mcpEnabled: !!mcp.status.value?.enabled,
    mcpReadOnly: mcp.status.value?.access === "read",
    mcpRequests: mcp.status.value?.requests ?? 0,
    mcpError: mcp.status.value?.error ?? null,
    skillLibraries: mcp.status.value?.skills.libraries ?? [],
    skillLibrary: mcp.status.value?.skill_library,
    aiChanges: active.value?.aiChanges.length ?? 0,
    aiPanel: panels.value.showBottom && bottomTab.value === "ai",
    earthing: workspace.earthingView.value,
    results: workspace.resultsView.value,
    report: reportShown.value,
    reportSettings: reportPanel.value,
    canRefreshReport: !!active.value && !report.kept.value,
  }));
  const tabs = computed(() => {
    const all = ribbonTabs(ribbonState.value);
    return [...all.slice(0, 2), design.ribbon, ...all.slice(2)];
  });
  // Header bar (as GEstimator): application menu, common actions, theme and help
  const headerState = computed<HeaderState>(() => ({
    ...ribbonState.value,
    desktop: isDesktop(),
    documents: workspace.documents.value.length,
  }));
  const menu = computed(() => applicationMenu(headerState.value));
  const actions = computed(() => headerActions(headerState.value));
  const endActions = computed(() => headerEndActions(headerState.value));
  /** Project file name of the header bar title. */
  const projectName = computed(() => fileName(active.value?.state.path ?? null) || "Untitled");

  function selectedCodes(): string[] {
    const scene = workspace.activeScene.value;
    const ids = new Set(editor.selectedElements.value);
    return scene ? scene.elements.filter((e) => ids.has(e.id)).map((e) => e.code) : [];
  }

  function selectedReference(): string | null {
    const scene = workspace.activeScene.value;
    const ids = editor.selectedElements.value;
    if (ids.length !== 1 || !scene) return null;
    const element = scene.elements.find((e) => e.id === ids[0]);
    return element && REFERENCE_CODES.includes(element.code) ? element.id : null;
  }

  /** Link dialog (B15): cross-reference elements of every sheet, except the selected one. */
  async function openLink() {
    const doc = active.value;
    const uid = selectedReference();
    if (!doc || !uid) {
      notifications.notify({ tone: "warning", title: "Select a cross reference element to link" });
      return;
    }
    try {
      const [sheets, scenes] = await Promise.all([
        Promise.all(doc.state.sheets.map((s) => client.sheet(doc.id, s.uid))),
        Promise.all(doc.state.sheets.map((s) => client.scene(doc.id, s.uid, false).catch(() => null))),
      ]);
      const describe = (fields: Record<string, unknown>) =>
        [fields.ref, fields.title, fields.sub_title].filter((v) => v !== undefined && v !== "").join(" – ") ||
        "(no reference)";
      const references = sheets.flatMap((sheet) => sheet.elements.filter((e) => REFERENCE_CODES.includes(e.code)));
      const source = references.find((e) => e.uid === uid);
      // Already linked: the other references with the same code (placeholders do not link)
      const code = String(source?.fields.ref ?? "");
      const linked = UNLINKED_REFERENCES.includes(code)
        ? []
        : references.filter((e) => e.uid !== uid && String(e.fields.ref ?? "") === code).map((e) => e.uid);
      const request: LinkRequest = {
        uid,
        label: source ? describe(source.fields) : "",
        sheets: sheets.map((sheet, index) => ({
          uid: sheet.uid,
          name: sheet.name || `Sheet ${index + 1}`,
          targets: sheet.elements
            .filter((e) => REFERENCE_CODES.includes(e.code) && e.uid !== uid)
            .map((e) => ({ uid: e.uid, label: describe(e.fields) })),
        })),
        linked,
      };
      request.scenes = Object.fromEntries(
        doc.state.sheets.flatMap((s, i) => (scenes[i] ? [[s.uid, scenes[i]!] as const] : [])),
      );
      request.sheet = sheets.find((sheet) => sheet.elements.some((e) => e.uid === uid))?.uid;
      dialogs.state.link = request;
    } catch (error) {
      notifications.notify({ tone: "danger", title: "Could not list the references", text: String(error) });
    }
  }

  async function applyLink(targets: string[]) {
    const request = dialogs.state.link;
    dialogs.state.link = null;
    if (request) await editor.linkReferences(request.uid, targets);
  }

  async function applyRenumber(mode: RenumberMode) {
    dialogs.state.renumber = false;
    await editor.renumber(mode);
  }

  async function removeSheet(uid = active.value?.activeSheet) {
    if (uid) await editor.removeSheet(uid);
  }

  const documentItems = computed<EuiDocumentItem[]>(() =>
    workspace.documents.value.map((doc) => ({
      id: doc.id,
      title: documentTitle(doc),
      path: doc.state.path ?? undefined,
      dirty: doc.state.dirty,
    })),
  );

  const statusItems = computed<EuiStatusItem[]>(() => {
    const doc = active.value;
    const items: EuiStatusItem[] = [];
    if (!workspace.connected.value) {
      items.push({
        id: "backend",
        text: workspace.backendError.value || "Connecting to the backend…",
        tone: "danger",
        icon: "error",
      });
      return items;
    }
    const selected = doc?.selection.length ?? 0;
    if (design.active) items.push(...design.statusItems);
    else items.push({ id: "selection", text: selected ? `${selected} selected` : "Nothing selected" });
    if (summary.value && !design.active) {
      const s = summary.value;
      const text = s.stale
        ? "Results out of date"
        : s.error
          ? "Analysis stopped"
          : s.completed
            ? "Results current"
            : "No results";
      items.push({
        id: "results",
        text,
        tone: s.stale || s.error ? "warning" : s.completed ? "success" : "neutral",
        icon: s.stale || s.error ? "warning" : "check",
      });
    }
    const server = mcp.status.value;
    if (server?.running) {
      items.push({
        id: "mcp",
        text: `MCP ${server.access === "read" ? "read only" : "read and write"} · ${server.requests}`,
        tone: "info",
        icon: "link",
        align: "end",
      });
    }
    if (!design.active) {
      if (pointer.value)
        items.push({ id: "coords", text: `X ${pointer.value[0]}  Y ${pointer.value[1]}`, align: "end" });
      items.push({ id: "zoom", text: `${Math.round(zoom.value * 100)} %`, align: "end" });
    }
    if (doc?.state.dirty) {
      items.push({ id: "dirty", text: "Unsaved changes", align: "end", tone: "warning", icon: "warning" });
    }
    return items;
  });

  // Window title (A08): project file, unsaved mark; also shown in the client-side title bar
  const windowTitle = ref("GElectrical");
  watch(
    () => [active.value?.state.path, active.value?.state.dirty] as const,
    ([path, dirty]) => {
      const name = fileName(path ?? null) || "Untitled";
      windowTitle.value = `${dirty ? "*" : ""}${name} – GElectrical`;
      void setWindowTitle(windowTitle.value);
    },
    { immediate: true },
  );

  // A new selection shows results when they exist
  watch(
    () => active.value?.selection.join("|"),
    () => {
      const doc = active.value;
      const id = doc?.selection.length === 1 ? doc.selection[0]! : null;
      if (id?.startsWith("N[")) inspectorTab.value = "results";
    },
  );

  /** Choice of a ribbon choice command. */
  function select(id: string, value: string) {
    if (design.select(id, value)) return;
    if (id === "mcp-skill-set") void mcp.setSkillLibrary(value);
  }

  /** Stores report settings still being edited; a notice tells why it is not possible. */
  async function storeReport(): Promise<boolean> {
    if (!report.pending.value || (await report.commit())) return true;
    notifications.notify({
      tone: "danger",
      title: "Report settings not stored",
      text: `${report.error.value} Correct or discard the changes on the Report tab.`,
    });
    return false;
  }

  function command(id: string) {
    if (!report.pending.value || !REPORT_SETTINGS_USERS.has(id)) run(id);
    else void storeReport().then((stored) => stored && run(id));
  }

  async function closeDocument(id: string) {
    if (await storeReport()) await workspace.close(id);
  }

  /** Selects the elements of a message on the drawing, which the Report tab does not show. */
  async function reveal(...target: Parameters<typeof workspace.reveal>) {
    if (reportShown.value) activeTab.value = "analysis";
    await workspace.reveal(...target);
  }

  function run(id: string) {
    if (design.command(id)) return;
    switch (id) {
      case "new":
        void workspace.newDocument();
        break;
      case "open":
        void workspace.refreshRecent();
        dialogs.state.recent = true;
        break;
      case "save":
        void workspace.save();
        break;
      case "save-as":
        void workspace.saveAs();
        break;
      case "close-project":
        if (active.value) void workspace.close(active.value.id);
        break;
      case "close-window":
        void windowAction("close");
        break;
      case "undo":
        void workspace.undo();
        break;
      case "redo":
        void workspace.redo();
        break;
      case "analyse":
        void workspace.analyse();
        break;
      case "rules-check":
        showMessages();
        void workspace.rulesCheck();
        break;
      case "clear-results":
        void workspace.clearResults();
        break;
      case "print":
        void workspace.printDrawing();
        break;
      case "cancel":
        void workspace.cancelJob();
        break;
      case "export-drawing":
        void workspace.exportDrawing();
        break;
      case "export-report-pdf":
        void workspace.exportReport("pdf");
        break;
      case "export-report-html":
        void workspace.exportReport("html");
        break;
      case "export-all":
        void workspace.exportAll();
        break;
      case "export-network":
        void workspace.exportNetworkJson();
        break;
      case "export-network-graph":
        void workspace.exportGraph("power");
        break;
      case "export-earth-graph":
        void workspace.exportGraph("earth");
        break;
      case "toggle-left":
        panels.value.showLeft = !panels.value.showLeft;
        break;
      case "toggle-right":
        panels.value.showRight = !panels.value.showRight;
        break;
      case "toggle-bottom":
        panels.value.showBottom = !panels.value.showBottom;
        break;
      case "toggle-earthing":
        workspace.toggleOverlay("earthing");
        break;
      case "toggle-results":
        workspace.toggleOverlay("results");
        break;
      case "zoom-in":
        schematic.value?.zoomStep(1);
        break;
      case "zoom-out":
        schematic.value?.zoomStep(-1);
        break;
      case "cut":
        void editor.cut();
        break;
      case "copy":
        void editor.copy();
        break;
      case "paste":
        void editor.paste();
        schematic.value?.focus();
        break;
      case "wire":
        if (editor.tool.value.mode === "wire") editor.cancel();
        else editor.startWire();
        schematic.value?.focus();
        break;
      case "rotate":
        if (editor.selectedElements.value.length === 1) void editor.rotate(editor.selectedElements.value[0]!);
        break;
      case "delete":
        void editor.remove();
        break;
      case "select-all":
        editor.selectAll();
        break;
      case "group":
        void editor.assemble();
        break;
      case "ungroup":
        void editor.ungroup();
        break;
      case "save-block":
        blocks.openSave();
        break;
      case "link-references":
        void openLink();
        break;
      case "renumber":
        dialogs.state.renumber = true;
        break;
      case "add-sheet":
        void editor.addSheet();
        break;
      case "remove-sheet":
        void removeSheet();
        break;
      case "shortcuts":
        dialogs.state.shortcuts = true;
        break;
      case "zoom-fit":
        schematic.value?.fit();
        break;
      case "toggle-theme":
        theme.toggle();
        break;
      case "settings":
        void openSettings();
        break;
      case "project-settings":
        void properties.openProjectSettings();
        break;
      case "toggle-report-settings":
        reportPanel.value = !reportPanel.value;
        break;
      case "refresh-report":
        report.refresh();
        break;
      case "mcp-connect":
        dialogs.state.connect = true;
        void mcp.load();
        break;
      case "mcp-access":
        void mcp.toggleAccess();
        break;
      case "mcp-reload-skills":
        void mcp.refreshSkills();
        break;
      case "mcp-skills-folder":
        void mcp.openSkillsFolder();
        break;
      case "load-profiles":
        void properties.openLoadProfiles();
        break;
      case "earth-networks":
        void properties.openEarthNetworks();
        break;
      case "coordination":
        void properties.openCoordination();
        break;
      case "protection-path":
        void properties.openProtectionPath();
        break;
      case "help":
        void openWebPage(HELP_URL);
        break;
      case "about":
        dialogs.state.about = true;
        break;
      case "mcp-toggle":
        void mcp.toggle();
        break;
      case "mcp-settings":
        void openSettings("MCP");
        break;
      case "ai-changes":
        if (panels.value.showBottom && bottomTab.value === "ai") bottomTab.value = "messages";
        else {
          panels.value = { ...panels.value, showBottom: true };
          bottomTab.value = "ai";
        }
        break;
    }
  }

  const SHORTCUTS: Record<string, string> = {
    "ctrl+n": "new",
    "ctrl+o": "open",
    "ctrl+s": "save",
    "ctrl+shift+s": "save-as",
    "ctrl+z": "undo",
    "ctrl+shift+z": "redo",
    "ctrl+y": "redo",
    "ctrl+=": "zoom-in",
    "ctrl++": "zoom-in",
    "ctrl+-": "zoom-out",
    "ctrl+0": "zoom-fit",
    "ctrl+x": "cut",
    "ctrl+c": "copy",
    "ctrl+v": "paste",
    "ctrl+a": "select-all",
    "ctrl+w": "wire",
    "ctrl+g": "group",
    "ctrl+shift+n": "add-sheet",
    "ctrl+?": "shortcuts",
    "ctrl+shift+?": "shortcuts",
    "ctrl+/": "shortcuts",
    "ctrl+p": "print",
    f5: "analyse",
    f1: "help",
  };

  function anyDialog(): boolean {
    const d = dialogs.state;
    const p = properties;
    return !!(
      d.unsaved ||
      d.path ||
      d.recent ||
      d.about ||
      d.connect ||
      d.shortcuts ||
      d.renumber ||
      d.link ||
      workspace.analysisDialog.value ||
      settingsOpen.value ||
      p.projectSettings.value ||
      p.databaseRequest.value ||
      p.curveRequest.value ||
      p.profileEditor.value ||
      p.coordination.value ||
      p.networkEditor.value ||
      design.dataOpen ||
      design.measurementsOpen
    );
  }

  function onShortcut(event: KeyboardEvent) {
    if (dialogs.state.unsaved || dialogs.state.path) return;
    const key = [event.ctrlKey || event.metaKey ? "ctrl" : "", event.shiftKey ? "shift" : "", event.key.toLowerCase()]
      .filter(Boolean)
      .join("+");
    const id = SHORTCUTS[key];
    if (!id) return;
    if (EDITING_SHORTCUTS.has(id) && (inTextField(event.target) || anyDialog())) return;
    if (reportShown.value && DRAWING_SHORTCUTS.has(id)) {
      // Copying text goes on; the others are not left to the browser
      if (!EDITING_SHORTCUTS.has(id)) event.preventDefault();
      return;
    }
    const disabled = tabs.value
      .flatMap((tab) => tab.groups.flatMap((g) => g.commands))
      .find((c) => c.id === id)?.disabled;
    event.preventDefault();
    if (!disabled) command(id);
  }

  async function openRecent(path: string) {
    dialogs.state.recent = false;
    await workspace.openPath(path);
  }

  async function browse() {
    dialogs.state.recent = false;
    await workspace.openDialog();
  }

  onMounted(() => {
    setPathPrompt(dialogs.askPath);
    window.addEventListener("keydown", onShortcut);
    window.addEventListener("pagehide", flushView);
    void (async () => {
      try {
        // The theme, interface font and view state (panel widths, drawing
        // zoom) of the program settings apply before the first sheet shows
        await properties.loadProgramSettings(true);
        await workspace.init();
        restoreSizes();
        // Desktop window: saved size (or most of the screen), before it shows
        const saved = viewBox("window_size", [0, 0]);
        await restoreWindow(saved[0] ? { size: saved, maximized: viewSize("window_maximized", 0) === 1 } : null).catch(
          () => undefined,
        );
        void onWindowResized(({ size, maximized }) => {
          setView("window_maximized", maximized ? 1 : 0);
          if (!maximized) setView("window_size", size);
        });
        await editor.loadCatalog();
      } finally {
        await nextTick();
        void showWindow().catch(() => undefined);
      }
      await mcp.load();
      const info = await client.info().catch(() => null);
      version.value = info?.version ?? "";
      components.value = info?.components ?? {};
      await onCloseRequested(
        async () => {
          // Panel widths and dialog sizes are saved before the window closes
          flushView();
          return (await storeReport()) && workspace.confirmExit();
        },
        () => workspace.hasUnsaved.value || report.pending.value,
      );
      await onOpenFiles((paths) => {
        void (async () => {
          for (const path of paths) await workspace.openPath(path);
        })();
      });
    })();
  });
  onBeforeUnmount(() => {
    flushView();
    window.removeEventListener("pagehide", flushView);
    setPathPrompt(null);
    window.removeEventListener("keydown", onShortcut);
  });

  return {
    windowTitle,
    theme,
    dialogs,
    notifications,
    workspace,
    editor,
    properties,
    blocks,
    report,
    design,
    reportShown,
    reportPanel,
    mcp,
    settingsPage,
    applySettings,
    mcpAction,
    select,
    bottomTab,
    activeTab,
    ribbonCompact,
    panels,
    workspaceSizes,
    inspectorTab,
    settingsOpen,
    version,
    components,
    openWebPage,
    pointer,
    zoom,
    schematic,
    summary,
    hasResults,
    job,
    busy,
    tabs,
    menu,
    actions,
    endActions,
    projectName,
    documentItems,
    statusItems,
    command,
    closeDocument,
    reveal,
    openRecent,
    browse,
    applyLink,
    applyRenumber,
    removeSheet,
  };
}

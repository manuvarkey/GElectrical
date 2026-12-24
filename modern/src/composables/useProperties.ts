// SPDX-License-Identifier: GPL-3.0-or-later
// Properties, settings, databases, load profiles and protection (M11): the
// dialogs' state and their backend commands. Python validates and applies
// every change (one command, one undo entry); this module only collects
// input, shows backend messages and refetches after each revision.
import { computed, ref, shallowRef, watch } from "vue";
import type { EuiFieldChange, EuiFieldValue } from "@kavilgroup/engineering-ui";
import { normalizeThemeStyle, useTheme, type EuiThemeStyle } from "@kavilgroup/engineering-ui/theme";
import { BackendError } from "../services/backend";
import { choosePath, desktopStyle, isDesktop, onDesktopFont, openPath, writeClipboard } from "../services/native";
import { menuFont, resolveDesktopFont } from "../desktopFont";
import type {
  DesktopFont,
  Coordination,
  CoordinationBase,
  Study,
  CurveField,
  ElementDetail,
  LibraryProfile,
  LoadProfiles,
  EarthLink,
  EarthLinkInput,
  EarthNetwork,
  EarthNetworkInput,
  ProgramSettings,
  ProjectSettings,
  ReportDefinition,
  ReportSettings,
  SoilCoupling,
} from "../services/types";
import type { GraphView } from "../charts";

/** Buttons of graph and data fields in the inspector. */
export type FieldActionId = "load" | "parameters" | "profiles" | "networks";
import type { CurveRequest } from "../components/CurveFieldDialog.vue";
import type { DatabaseRequest } from "../components/DatabaseDialog.vue";
import type { PageValues } from "../components/FieldPagesDialog.vue";
import type { Editor } from "./useEditor";
import type { Notice, Workspace } from "./useWorkspace";
import { initViewState, setView, viewSize } from "../viewState";

type PageErrors = Record<string, Record<string, string>>;

/** `values.<page>.<code>` or `parameters.<code>` of a VALIDATION_ERROR. */
function errorPath(error: unknown): string[] {
  return error instanceof BackendError && error.field ? error.field.split(".") : [];
}

/** Desktop font from the shell (Linux GTK settings; `desktop-font` event). */
let shellFont: DesktopFont = {};

/** Desktop interface font used while the interface font setting is empty. */
function desktopFont(settings: ProgramSettings) {
  return resolveDesktopFont(shellFont, settings.desktop_font ?? {}, isDesktop() ? menuFont() : {});
}

export function createProperties(workspace: Workspace, editor: Editor, notify: (notice: Notice) => void) {
  const client = workspace.client;
  const theme = useTheme();
  const active = workspace.active;

  function report(error: unknown, title: string) {
    notify({ tone: "danger", title, text: error instanceof Error ? error.message : String(error) });
  }

  // -- program settings (A11-A13, C08) -------------------------------------------

  const programSettings = shallowRef<ProgramSettings | null>(null);
  const settingsOpen = ref(false);
  const settingsErrors = ref<PageErrors>({});
  const settingsBusy = ref(false);
  const showGraphs = computed(() => programSettings.value?.pages.Interface?.values.show_graphs !== false);

  function applyProgramSettings(settings: ProgramSettings, startup = false) {
    programSettings.value = settings;
    const family = settings.drawing_font?.family;
    document.documentElement.style.setProperty("--gel-drawing-font", family ? `"${family}"` : "");
    // Interface font; an empty family or size takes the desktop font (A11,
    // as GEstimator); points to CSS pixels
    const ui = settings.interface_font;
    const desktop = desktopFont(settings);
    // Graph font (graph views and their PDF export)
    const graph = settings.graph_font;
    theme.setFonts({
      family: ui?.family || desktop.family,
      size: ui?.size ? Math.round((ui.size * 4) / 3) : desktop.size,
      chartFamily: graph?.family ?? "",
      chartSize: graph?.size ? Math.round((graph.size * 4) / 3) : null,
    });
    // Window view state (panel widths, dialog sizes) is read once
    if (startup) initViewState(settings.view, (values) => client.setView(values));
    // The legacy dark theme setting (A13) selects the dark theme at start-up
    if (startup && settings.pages.Interface?.values.dark_mode === true) theme.setPreference("dark");
    // Window style (Adwaita, Breeze, Fluent or the default); "desktop", the
    // default, follows the desktop the shell reports
    theme.setStyle(normalizeThemeStyle(settings.pages.Interface?.values.theme_style));
  }

  async function loadProgramSettings(startup = false) {
    try {
      // At start-up the desktop's style (from the shell) is awaited with the
      // settings, so theme and window style are both final before the window
      // shows: no first frame in a guessed style
      const [settings, style] = await Promise.all([
        client.settings(),
        startup ? desktopStyle().catch(() => null) : Promise.resolve(null),
      ]);
      if (style) theme.setDesktopStyle(style as EuiThemeStyle);
      applyProgramSettings(settings, startup);
      if (startup)
        void onDesktopFont((font) => {
          shellFont = font;
          if (programSettings.value) applyProgramSettings(programSettings.value);
        }).catch(() => undefined);
      if (startup && settings.font_warnings?.length) {
        notify({
          tone: "warning",
          title: "Fonts not installed",
          text: settings.font_warnings.map((w) => `${w.caption}: ${w.family} (using ${w.fallback})`).join("; "),
        });
      }
    } catch (error) {
      report(error, "Program settings unavailable");
    }
  }

  async function openSettings() {
    settingsErrors.value = {};
    await loadProgramSettings();
    settingsOpen.value = true;
  }

  async function saveSettings(values: PageValues) {
    const changed = Object.fromEntries(Object.entries(values).filter(([, v]) => Object.keys(v).length));
    if (!Object.keys(changed).length) {
      settingsOpen.value = false;
      return;
    }
    settingsBusy.value = true;
    try {
      applyProgramSettings(await client.setSettings(changed));
      settingsErrors.value = {};
      settingsOpen.value = false;
      if ("Interface" in changed && "advanced_mode" in changed.Interface!) {
        await editor.setAdvanced(changed.Interface!.advanced_mode === true);
      }
    } catch (error) {
      const [, page, code] = errorPath(error);
      if (error instanceof BackendError && page && code) settingsErrors.value = { [page]: { [code]: error.message } };
      else report(error, "Could not save the settings");
    } finally {
      settingsBusy.value = false;
    }
  }

  /** Path field (C10): copy the path to the clipboard and open it (legacy). */
  async function activatePath(path: string) {
    if (!path) return;
    await writeClipboard(path);
    try {
      await openPath(path);
    } catch (error) {
      report(error, "Could not open the folder");
    }
    notify({ tone: "info", title: "Path copied to the clipboard", text: path });
  }

  // -- project settings (A10) --------------------------------------------------------

  const projectSettings = shallowRef<ProjectSettings | null>(null);
  /** Report definition shown on the Reports page of the project settings (ADR 0031). */
  const projectReport = shallowRef<ReportSettings | null>(null);
  const projectErrors = ref<PageErrors>({});

  async function openProjectSettings() {
    const doc = active.value;
    if (!doc) return;
    projectErrors.value = {};
    try {
      const [settings, reportSettings] = await Promise.all([
        client.projectSettings(doc.id),
        client.reportDefinition(doc.id),
      ]);
      projectReport.value = reportSettings;
      projectSettings.value = settings;
    } catch (error) {
      report(error, "Project settings unavailable");
    }
  }

  function closeProjectSettings() {
    projectSettings.value = null;
    projectReport.value = null;
  }

  async function saveProjectSettings(values: PageValues, reportChange: ReportDefinition | null = null) {
    const changed = Object.fromEntries(Object.entries(values).filter(([, v]) => Object.keys(v).length));
    if (!Object.keys(changed).length && !reportChange) {
      closeProjectSettings();
      return;
    }
    let rejected = false;
    const result = await editor.run(
      "project.set_settings",
      reportChange ? { values: changed, report: reportChange } : { values: changed },
      "Could not change the settings",
      (error) => {
        const [, page, code] = errorPath(error);
        if (!page || !code) return false;
        projectErrors.value = { [page]: { [code]: error.message } };
        rejected = true;
        return true;
      },
    );
    if (result && !rejected) closeProjectSettings();
  }

  // -- multiple selection (C02) --------------------------------------------------------

  async function setMultipleField(uids: string[], change: EuiFieldChange) {
    await editor.setFields(uids, change);
  }

  // -- load from database (C07) ------------------------------------------------------

  const databaseRequest = ref<DatabaseRequest | null>(null);

  function openDatabase(uids: string[], name: string) {
    if (uids.length) databaseRequest.value = { uid: uids[0]!, uids, name };
  }

  const loadCatalogue = (uid: string, search: string) => client.catalogue(active.value!.id, uid, search);
  const loadItem = async (uid: string, category: string, item: string) =>
    (await client.libraryItem(active.value!.id, uid, category, item)).values;

  async function applyDatabase(category: string, item: string) {
    const request = databaseRequest.value;
    if (!request) return;
    const params: Record<string, unknown> = { uid: request.uid, category, item };
    if (request.uids.length > 1) params.uids = request.uids;
    const result = await editor.run("library.apply", params, "Could not load the database values");
    if (result) databaseRequest.value = null;
  }

  // -- graph, data and path fields of elements (C09, C10, D07) -------------------------------

  const curveRequest = ref<CurveRequest | null>(null);
  const curveDetail = shallowRef<CurveField | null>(null);
  const curveErrors = ref<Record<string, string>>({});

  async function loadCurve() {
    const doc = active.value;
    const request = curveRequest.value;
    if (!doc || !request) return;
    try {
      curveDetail.value = await client.curveField(doc.id, request.uid, request.code);
    } catch (error) {
      curveRequest.value = null;
      report(error, "Curve unavailable");
    }
  }

  function editField(element: ElementDetail, code: string) {
    const field = element.field_schema.find((f) => f.code === code);
    if (!field) return;
    if (field.type === "path") void activatePath(String(element.fields[code] ?? ""));
    else if (field.type === "data") {
      curveErrors.value = {};
      curveDetail.value = null;
      curveRequest.value = { uid: element.uid, code, name: element.name, field };
      void loadCurve();
    }
  }

  async function applyCurve(values: Record<string, EuiFieldValue>) {
    const request = curveRequest.value;
    if (!request) return;
    curveErrors.value = {};
    await editor.run(
      "protection.set_parameters",
      { uid: request.uid, curve: request.code, parameters: values, source: "properties" },
      "Could not change the curve",
      (error) => {
        const [, code] = errorPath(error);
        curveErrors.value = { [code ?? ""]: error.message };
        return true;
      },
    );
    await loadCurve();
  }

  /** Load a JSON curve file into the curve of the dialog, or of `target` (field action). */
  async function loadCurveFile(target?: { uid: string; code: string }) {
    const request = target ?? curveRequest.value;
    if (!request) return;
    const path = await choosePath({ kind: "open", title: "Open data file", extension: "json", filterName: "JSON" });
    if (!path) return;
    const result = await editor.run(
      "protection.load_curve_file",
      { uid: request.uid, curve: request.code, path },
      "Data not loaded",
    );
    if (result && curveRequest.value) await loadCurve();
  }

  /**
   * Field buttons: a curve's data file or parameters (curve dialog), or the
   * load profile editor on a load profile field's profile.
   */
  function fieldAction(element: ElementDetail, code: string, action: FieldActionId) {
    if (action === "load") void loadCurveFile({ uid: element.uid, code });
    else if (action === "profiles") void openLoadProfiles(String(element.fields[code] ?? ""));
    else if (action === "networks") void openEarthNetworks(String(element.fields[code] ?? ""));
    else editField(element, code);
  }

  /** Graph shown in the graph dialog (legacy "Display graph"). */
  const graphView = shallowRef<GraphView | null>(null);

  // -- load profiles (D01, D02) --------------------------------------------------------------

  const profiles = shallowRef<LoadProfiles | null>(null);
  const profileEditor = shallowRef<LoadProfiles | null>(null);
  /** Profile the editor opens on (a load profile field's value), or "" for the first. */
  const profileStart = ref("");
  const profileLibrary = shallowRef<LibraryProfile[]>([]);
  const profileError = ref("");

  // Profiles for the inspector previews and selection captions, per revision
  watch(
    () => [workspace.activeId.value, active.value?.state.revision] as const,
    async ([session]) => {
      if (!session) {
        profiles.value = null;
        return;
      }
      profiles.value = await client.loadProfiles(session).catch(() => null);
    },
    { immediate: true },
  );

  async function openLoadProfiles(start = "") {
    const doc = active.value;
    if (!doc) return;
    profileError.value = "";
    profileStart.value = start;
    try {
      const [current, library] = await Promise.all([
        client.loadProfiles(doc.id),
        profileLibrary.value.length ? Promise.resolve(profileLibrary.value) : client.profileLibrary(doc.id),
      ]);
      profileLibrary.value = library;
      profileEditor.value = current;
    } catch (error) {
      report(error, "Load profiles unavailable");
    }
  }

  async function applyLoadProfiles(next: LoadProfiles) {
    profileError.value = "";
    const result = await editor.run(
      "loadprofiles.set",
      { profiles: next },
      "Could not change the load profiles",
      (error) => {
        profileError.value = error.message;
        return true;
      },
    );
    if (result) profileEditor.value = null;
  }

  // -- earth networks (ADR 0047) ---------------------------------------------------------------

  const networkEditor = shallowRef<EarthNetwork[] | null>(null);
  /** Earth links between the networks (phase 3c), loaded with the networks. */
  const networkLinks = shallowRef<EarthLink[]>([]);
  /** Networks coupled through the soil, from the earthing design (read only). */
  const networkCouplings = shallowRef<SoilCoupling[]>([]);
  /** Network the editor shows first (an earth field's value), or "" for none. */
  const networkStart = ref("");
  const networkError = ref("");

  async function openEarthNetworks(start = "") {
    const doc = active.value;
    if (!doc) return;
    networkError.value = "";
    networkStart.value = start;
    try {
      const [networks, links, couplings] = await Promise.all([
        client.earthNetworks(doc.id),
        client.earthLinks(doc.id),
        client.soilCouplings(doc.id),
      ]);
      networkLinks.value = links;
      networkCouplings.value = couplings;
      networkEditor.value = networks;
    } catch (error) {
      report(error, "Earth networks unavailable");
    }
  }

  async function applyEarthNetworks(next: EarthNetworkInput[], links: EarthLinkInput[]) {
    networkError.value = "";
    const result = await editor.run(
      "earthnetworks.set",
      { networks: next, links },
      "Could not change the earth networks",
      (error) => {
        networkError.value = error.message;
        return true;
      },
    );
    if (result) networkEditor.value = null;
  }

  // -- protection coordination (D03-D06) -------------------------------------------------------

  const coordinationUids = ref<string[] | null>(null);
  const coordination = shallowRef<Coordination | null>(null);
  const coordinationErrors = ref<Record<string, string>>({});
  const parameterErrors = ref<Record<string, string>>({});

  /** Combined graph with the checks, or the separate graphs (kept while the view is open). */
  const coordinationCombined = ref(false);
  /** Voltage chosen in the view; null for the default of each mode. */
  const coordinationBase = ref<number | null>(null);
  const study = shallowRef<Study | null>(null);
  let coordinationLoad = 0;

  async function loadCoordination() {
    const doc = active.value;
    const uids = coordinationUids.value;
    if (!doc || !uids) return;
    const combined = coordinationCombined.value;
    const base: CoordinationBase = coordinationBase.value ?? (combined ? "common" : null);
    const elements = uids.filter((id) => !id.startsWith("N["));
    const load = ++coordinationLoad;
    try {
      const [graphs, checks] = await Promise.all([
        client.coordination(doc.id, uids, base),
        combined && elements.length ? client.protectionStudy(doc.id, elements) : null,
      ]);
      // A later request (another edit or voltage) replaces this one
      if (load !== coordinationLoad || !coordinationUids.value) return;
      study.value = checks;
      coordination.value = graphs;
    } catch (error) {
      if (load !== coordinationLoad) return;
      coordinationUids.value = null;
      coordination.value = null;
      report(error, "Coordination view unavailable");
    }
  }

  /** Elements and result nodes (their short circuit currents) of the selection. */
  async function openCoordination() {
    const uids = active.value?.selection ?? [];
    if (!uids.length) {
      notify({ tone: "warning", title: "Select the elements to coordinate" });
      return;
    }
    coordinationErrors.value = {};
    parameterErrors.value = {};
    coordinationUids.value = [...uids];
    coordinationBase.value = null;
    coordinationCombined.value = viewSize("coordination_combined", 0) === 1;
    await loadCoordination();
  }

  /** Selects the protection path of the selected element and opens the combined view of it. */
  async function openProtectionPath() {
    const doc = active.value;
    const uids = (doc?.selection ?? []).filter((id) => !id.startsWith("N["));
    if (!doc || uids.length !== 1) {
      notify({ tone: "warning", title: "Select one device, line, transformer or motor" });
      return;
    }
    try {
      const path = await client.protectionPath(doc.id, uids[0]!);
      workspace.select(path.uids);
    } catch (error) {
      report(error, "Protection path not found");
      return;
    }
    setView("coordination_combined", 1);
    await openCoordination();
  }

  function setCoordinationMode(combined: boolean) {
    coordinationCombined.value = combined;
    setView("coordination_combined", combined ? 1 : 0);
    void loadCoordination();
  }

  function setCoordinationBase(base: number) {
    coordinationBase.value = base;
    void loadCoordination();
  }

  function closeCoordination() {
    coordinationUids.value = null;
    coordination.value = null;
    study.value = null;
  }

  watch(
    () => active.value?.state.revision,
    () => {
      if (coordinationUids.value) void loadCoordination();
      if (curveRequest.value && curveDetail.value) void loadCurve();
    },
  );
  // Result node markers and the checks follow the analysis results
  watch(
    () => active.value?.results,
    () => {
      if (
        coordinationCombined.value ? coordinationUids.value : coordinationUids.value?.some((id) => id.startsWith("N["))
      )
        void loadCoordination();
    },
  );

  async function setCoordinationField(uid: string, change: EuiFieldChange) {
    coordinationErrors.value = {};
    await editor.run(
      "drawing.set_fields",
      { uids: [uid], values: { [change.code]: change.value } },
      "Could not change",
      (error) => {
        coordinationErrors.value = { [change.code]: error.message };
        return true;
      },
    );
  }

  async function setCoordinationParameter(uid: string, curve: string, change: EuiFieldChange) {
    parameterErrors.value = {};
    await editor.run(
      "protection.set_parameters",
      { uid, curve, parameters: { [change.code]: change.value } },
      "Could not change the parameter",
      (error) => {
        parameterErrors.value = { [change.code]: error.message };
        return true;
      },
    );
  }

  async function exportCoordination() {
    const doc = active.value;
    const uids = coordinationUids.value?.filter((id) => !id.startsWith("N["));
    if (!doc || !uids?.length) return;
    const path = await choosePath({
      kind: "save",
      title: "Save coordination settings as",
      defaultPath: "settings.xlsx",
      extension: "xlsx",
      filterName: "Spreadsheet file",
    });
    if (!path) return;
    try {
      const result = await client.exportProtectionSettings(doc.id, uids, path);
      notify(
        result.written
          ? { tone: "success", title: "File saved", text: result.path }
          : { tone: "warning", title: "File not saved, nothing to save" },
      );
    } catch (error) {
      report(error, "Settings not saved");
    }
  }

  return {
    programSettings,
    settingsOpen,
    settingsErrors,
    settingsBusy,
    showGraphs,
    loadProgramSettings,
    openSettings,
    saveSettings,
    activatePath,
    projectSettings,
    projectReport,
    closeProjectSettings,
    projectErrors,
    openProjectSettings,
    saveProjectSettings,
    setMultipleField,
    databaseRequest,
    openDatabase,
    loadCatalogue,
    loadItem,
    applyDatabase,
    curveRequest,
    curveDetail,
    curveErrors,
    editField,
    applyCurve,
    loadCurveFile,
    fieldAction,
    graphView,
    profiles,
    profileEditor,
    profileLibrary,
    profileError,
    openLoadProfiles,
    profileStart,
    applyLoadProfiles,
    networkEditor,
    networkLinks,
    networkCouplings,
    networkStart,
    networkError,
    openEarthNetworks,
    applyEarthNetworks,
    coordination,
    coordinationErrors,
    parameterErrors,
    coordinationCombined,
    study,
    openCoordination,
    openProtectionPath,
    setCoordinationMode,
    setCoordinationBase,
    closeCoordination,
    setCoordinationField,
    setCoordinationParameter,
    exportCoordination,
  };
}

export type Properties = ReturnType<typeof createProperties>;

// SPDX-License-Identifier: GPL-3.0-or-later
// Shell view state (panels, ribbon tab, theme, status bar) and the mapping of
// ribbon commands and shortcuts to workspace workflows. Engineering state
// lives in Python; documents and their caches live in useWorkspace.
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { createNotificationQueue } from "@kavilgroup/engineering-ui/workspace";
import { useTheme } from "@kavilgroup/engineering-ui/theme";
import type { EuiDocumentItem, EuiStatusItem } from "@kavilgroup/engineering-ui";
import { useBackendClient, type BackendClient } from "../services/backend";
import { onCloseRequested, onOpenFiles, openUrl, setPathPrompt, setWindowTitle } from "../services/native";
import { HELP_URL } from "../links";
import { ribbonTabs } from "../ribbon";
import { useDialogs } from "./useDialogs";
import { createWorkspace, documentTitle, fileName } from "./useWorkspace";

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
};

export interface SchematicHandle {
  fit(): void;
  zoomBy(factor: number): void;
}

export function useShell(client: BackendClient = useBackendClient()) {
  const theme = useTheme();
  const dialogs = useDialogs();
  const notifications = createNotificationQueue();
  const workspace = createWorkspace(client, (notice) => notifications.notify(notice));

  const activeTab = ref("home");
  const panels = ref({ showLeft: true, showRight: true, showBottom: true });
  const sizes = ref({ left: 200, right: 320, bottom: 150 });
  const inspectorTab = ref<"properties" | "results">("properties");
  const settingsOpen = ref(false);
  const version = ref("");
  const pointer = ref<[number, number] | null>(null);
  const zoom = ref(1);
  const schematic = ref<SchematicHandle | null>(null);

  const active = workspace.active;
  const summary = computed(() => active.value?.state.analysis ?? null);
  const hasResults = computed(() => !!summary.value && summary.value.completed && !summary.value.stale);
  const job = computed(() => active.value?.job ?? null);
  /** Progress of the running job (A19), shown with a busy indicator in the status bar. */
  const busy = computed(() => {
    const running = job.value;
    if (!running) return "";
    return `${running.label}: ${STAGES[running.stage] ?? running.stage}… ${Math.round(running.fraction * 100)} %`;
  });

  const tabs = computed(() =>
    ribbonTabs({
      ...panels.value,
      dark: theme.resolved.value === "dark",
      connected: workspace.connected.value,
      running: !!job.value,
      canUndo: !!active.value?.state.history.can_undo,
      canRedo: !!active.value?.state.history.can_redo,
      hasResults: hasResults.value,
    }),
  );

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
    items.push({ id: "selection", text: selected ? `${selected} selected` : "Nothing selected" });
    if (summary.value) {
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
    if (pointer.value) items.push({ id: "coords", text: `X ${pointer.value[0]}  Y ${pointer.value[1]}`, align: "end" });
    items.push({ id: "zoom", text: `${Math.round(zoom.value * 100)} %`, align: "end" });
    if (doc?.state.dirty) {
      items.push({ id: "dirty", text: "Unsaved changes", align: "end", tone: "warning", icon: "warning" });
    }
    return items;
  });

  // Window title (A08): project file, unsaved mark
  watch(
    () => [active.value?.state.path, active.value?.state.dirty] as const,
    ([path, dirty]) => {
      const name = fileName(path ?? null) || "Untitled";
      void setWindowTitle(`${dirty ? "*" : ""}${name} – GElectrical`);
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

  function command(id: string) {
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
        void workspace.rulesCheck();
        break;
      case "cancel":
        void workspace.cancelJob();
        break;
      case "export-drawing":
        void workspace.exportDrawing();
        break;
      case "export-report":
        void workspace.exportReport();
        break;
      case "export-network":
        void workspace.exportNetworkJson();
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
      case "zoom-in":
        schematic.value?.zoomBy(1.25);
        break;
      case "zoom-out":
        schematic.value?.zoomBy(0.8);
        break;
      case "zoom-fit":
        schematic.value?.fit();
        break;
      case "toggle-theme":
        theme.toggle();
        break;
      case "settings":
        settingsOpen.value = true;
        break;
      case "help":
        void openUrl(HELP_URL);
        break;
      case "about":
        dialogs.state.about = true;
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
    f5: "analyse",
    f1: "help",
  };

  function onShortcut(event: KeyboardEvent) {
    if (dialogs.state.unsaved || dialogs.state.path) return;
    const key = [event.ctrlKey || event.metaKey ? "ctrl" : "", event.shiftKey ? "shift" : "", event.key.toLowerCase()]
      .filter(Boolean)
      .join("+");
    const id = SHORTCUTS[key];
    if (!id) return;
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
    void (async () => {
      await workspace.init();
      version.value = (await client.info().catch(() => null))?.version ?? "";
      await onCloseRequested(
        () => workspace.confirmExit(),
        () => workspace.hasUnsaved.value,
      );
      await onOpenFiles((paths) => {
        void (async () => {
          for (const path of paths) await workspace.openPath(path);
        })();
      });
    })();
  });
  onBeforeUnmount(() => {
    setPathPrompt(null);
    window.removeEventListener("keydown", onShortcut);
  });

  return {
    theme,
    dialogs,
    notifications,
    workspace,
    activeTab,
    panels,
    sizes,
    inspectorTab,
    settingsOpen,
    version,
    pointer,
    zoom,
    schematic,
    summary,
    hasResults,
    job,
    busy,
    tabs,
    documentItems,
    statusItems,
    command,
    openRecent,
    browse,
  };
}

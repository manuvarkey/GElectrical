<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Shell composition only: ribbon, rail, panels, status bar (frontend.md §2). -->
<template>
  <div class="shell">
    <header>
      <h1 class="eui-visually-hidden">GElectrical</h1>
      <EuiHeaderBar
        name="GElectrical"
        mark="G"
        mark-suffix="Ω"
        :menu="shell.menu.value"
        :actions="shell.actions.value"
        :end-actions="shell.endActions.value"
        :title="shell.projectName.value"
        :dirty="!!doc?.state.dirty"
        :busy="!!shell.busy.value"
        :window-drag="desktop"
        @command="shell.command"
      >
        <template v-if="desktop" #end>
          <WindowControls />
        </template>
      </EuiHeaderBar>
      <EuiRibbon
        v-model="shell.activeTab.value"
        v-model:compact="shell.ribbonCompact.value"
        :tabs="shell.tabs.value"
        label="GElectrical ribbon"
        :busy="!!shell.busy.value"
        @command="shell.command"
        @select="shell.select"
      />
    </header>
    <EuiWorkspace
      v-model:sizes="shell.workspaceSizes.value"
      :show-left="reportShown ? shell.reportPanel.value : shell.panels.value.showLeft"
      :show-right="!reportShown && shell.panels.value.showRight"
      :show-bottom="shell.panels.value.showBottom"
      :left-label="reportShown ? 'Report settings panel' : 'Elements and sheets'"
      right-label="Inspector"
      bottom-label="Messages"
      :center-label="reportShown ? 'Report' : 'Drawing'"
    >
      <template #rail>
        <EuiDocumentRail
          :model-value="workspace.activeId.value"
          :items="shell.documentItems.value"
          label="Open projects"
          add-label="New project"
          :busy="!!shell.busy.value"
          @update:model-value="workspace.activate"
          @add="workspace.newDocument"
          @close="shell.closeDocument"
        />
      </template>
      <template #left>
        <ReportSettingsPanel
          v-if="reportShown"
          :key="doc?.id"
          v-model="report.draft.value"
          :settings="report.settings.value"
          :locked="report.locked.value"
          :error="report.error.value"
          @reset="report.reset"
          @replace="report.replacing.value = true"
          @discard="report.discard"
        />
        <DesignLeft v-else-if="design.active" :design="design" @networks="shell.command('earth-networks')" />
        <div v-if="!design.active" v-show="!reportShown" class="left">
          <EuiTabs v-model="leftTab" :tabs="LEFT_TABS" label="Left panel" />
          <PalettePanel
            v-show="leftTab === 'elements'"
            :catalog="editor.catalog.value"
            :icons="editor.icons.value"
            :advanced="editor.advanced.value"
            :active-code="insertCode"
            @insert="startInsert"
            @advanced="editor.setAdvanced"
          />
          <BlocksPanel
            v-show="leftTab === 'blocks'"
            :blocks="shell.blocks.blocks.value"
            :placed="shell.blocks.placed.value"
            :disabled="!doc"
            @insert="insertBlock"
            @delete="shell.blocks.remove"
          />
          <SheetList
            v-if="doc"
            v-show="leftTab === 'sheets'"
            :sheets="doc.state.sheets"
            :model-value="doc.activeSheet"
            @update:model-value="workspace.showSheet"
            @add="editor.addSheet"
            @remove="shell.removeSheet"
            @reorder="editor.reorderSheet"
          />
        </div>
      </template>
      <ReportPreview
        v-if="reportShown"
        :preview="report.preview.value"
        :results="report.results.value"
        :kept="report.kept.value"
        :previewing="report.previewing.value"
        :running="!!doc?.job"
        :error="report.previewError.value"
        @analyse="shell.command('analyse')"
      />
      <DesignCenter
        v-else-if="design.active"
        :design="design"
        :dark="shell.theme.resolved.value === 'dark'"
        :inspector="shell.panels.value.showRight"
      />
      <div v-else class="drawing">
        <EuiTabs
          v-if="doc && doc.state.sheets.length > 1"
          :model-value="doc.activeSheet"
          :tabs="sheetTabs"
          label="Sheets"
          @update:model-value="workspace.showSheet"
        />
        <SchematicView
          v-if="doc && workspace.activeScene.value"
          :ref="(instance) => (shell.schematic.value = instance as SchematicHandle | null)"
          :key="viewKey"
          :scene="workspace.activeScene.value"
          :selection="doc.selection"
          :highlight="doc.highlight"
          :tool="editor.tool.value"
          :floating="editor.floating.value"
          :initial-view="editor.viewFor(viewKey)"
          :earthing="doc.earthing?.elements ?? null"
          :networks="doc.earthNetworks"
          :earthing-focus="doc.earthingFocus"
          :earthing-scope="focusZoneElements(doc.earthing, doc.earthingFocus)"
          :results="workspace.shownQuantity.value"
          :results-font-size="doc.resultOverlay?.font_size"
          @update:selection="workspace.select"
          @update:tool="editor.setTool"
          @pointer="shell.pointer.value = $event"
          @zoom="shell.zoom.value = $event"
          @view="editor.rememberView(viewKey, $event)"
          @place="editor.place"
          @wire="editor.addWire"
          @move="editor.move"
          @delete="editor.remove"
          @rotate="editor.rotate"
        />
        <p v-else class="drawing__placeholder">
          {{ workspace.connected.value ? "Loading…" : workspace.backendError.value || "Connecting to the backend…" }}
        </p>
        <div
          v-if="doc && workspace.activeScene.value && (doc.earthing || workspace.resultsView.value)"
          class="drawing__panels"
        >
          <ResultsPanel
            v-if="workspace.resultsView.value"
            :data="doc.resultOverlay"
            :quantity="workspace.shownQuantity.value"
            :completed="!!doc.state.analysis?.completed"
            @choose="workspace.resultsQuantity.value = $event"
            @reveal="revealResult"
          />
          <EarthingPanel
            v-if="doc.earthing"
            :data="doc.earthing"
            :networks="doc.earthNetworks"
            :focus="doc.earthingFocus"
            :sheet-ids="workspace.activeScene.value.elements.map((element) => element.id)"
            @select="workspace.select"
            @focus="doc.earthingFocus = $event"
            @edit="shell.command('earth-networks')"
          />
        </div>
        <ModePanel
          class="drawing__mode"
          v-if="modePanel"
          :title="modePanel.title"
          :shortcuts="modePanel.shortcuts"
          :insert="insertProperties"
          :images="editor.images.value"
          @cancel="cancelMode"
          @insert-change="onInsertChange"
          @done="shell.schematic.value?.focus()"
        />
      </div>
      <template #right>
        <DesignInspector v-if="design.active" :design="design" />
        <InspectorPanel
          v-else
          v-model:tab="shell.inspectorTab.value"
          :title="detail.title.value"
          :element="detail.element.value"
          :values="detail.values.value"
          :errors="editor.fieldErrors.value"
          :node="detail.node.value"
          :results="detail.results.value"
          :has-results="!!doc?.results"
          :stale="!!shell.summary.value?.stale"
          :show-result-graphs="properties.showGraphs.value"
          :sheet="detail.sheet.value"
          :sheet-values="detail.sheetValues.value"
          :sheet-errors="editor.sheetErrors.value"
          :multiple="detail.multiple.value"
          :multiple-values="detail.multipleValues.value"
          :profiles="properties.profiles.value"
          :show-graphs="properties.showGraphs.value"
          :images="editor.images.value"
          :earthing="
            doc?.earthing && detail.element.value ? (doc.earthing.elements[detail.element.value.uid] ?? null) : null
          "
          @select="workspace.select"
          @change="onFieldChange"
          @multiple-change="onMultipleChange"
          @sheet-change="editor.setSheetField"
          @edit="onFieldEdit"
          @database="onDatabase"
          @field-action="onFieldAction"
          @graph="properties.graphView.value = $event"
        />
      </template>
      <template #bottom>
        <div class="bottom">
          <EuiTabs
            :model-value="shell.bottomTab.value"
            :tabs="bottomTabs"
            label="Bottom panel"
            @update:model-value="shell.bottomTab.value = $event as typeof shell.bottomTab.value"
          />
          <MessagesPanel
            v-show="shell.bottomTab.value === 'messages'"
            :results="doc?.results ?? null"
            :stale="!!shell.summary.value?.stale"
            @reveal="shell.reveal"
          />
          <AiChangesPanel
            v-show="shell.bottomTab.value === 'ai'"
            :changes="doc?.aiChanges ?? []"
            @reveal="shell.reveal"
            @review="workspace.reviewAiChanges"
          />
        </div>
      </template>
    </EuiWorkspace>
    <EuiStatusBar :items="shell.statusItems.value" :busy="shell.busy.value" />
    <EuiNotifications :items="shell.notifications.items.value" @dismiss="shell.notifications.dismiss" />
    <EuiTooltips />
    <EuiDropdowns />
    <SettingsDialog
      v-model="shell.settingsOpen.value"
      :settings="properties.programSettings.value"
      :errors="properties.settingsErrors.value"
      :busy="properties.settingsBusy.value"
      :mcp="{ status: mcp.status.value, busy: mcp.busy.value, error: mcp.error.value }"
      :page="shell.settingsPage.value"
      @apply="shell.applySettings"
      @mcp="shell.mcpAction"
      @open-library="properties.activatePath(properties.programSettings.value?.library_dir ?? '')"
    />
    <ProjectSettingsDialog
      :pages="properties.projectSettings.value?.pages ?? null"
      :report="properties.projectReport.value"
      :errors="properties.projectErrors.value"
      @close="properties.closeProjectSettings"
      @apply="properties.saveProjectSettings"
    />
    <DatabaseDialog
      :request="properties.databaseRequest.value"
      :load="properties.loadCatalogue"
      :item="properties.loadItem"
      :fields="detail.element.value?.field_schema ?? detail.multiple.value?.field_schema ?? []"
      @cancel="properties.databaseRequest.value = null"
      @apply="properties.applyDatabase"
    />
    <CurveFieldDialog
      v-if="properties.curveRequest.value"
      :request="properties.curveRequest.value"
      :detail="properties.curveDetail.value"
      :errors="properties.curveErrors.value"
      @close="properties.curveRequest.value = null"
      @apply="properties.applyCurve"
      @load-file="properties.loadCurveFile"
    />
    <GraphDialog
      v-if="properties.graphView.value"
      :graph="properties.graphView.value"
      @close="properties.graphView.value = null"
    />
    <LoadProfileDialog
      v-if="properties.profileEditor.value"
      :profiles="properties.profileEditor.value"
      :start="properties.profileStart.value"
      :library="properties.profileLibrary.value"
      :error="properties.profileError.value"
      @close="properties.profileEditor.value = null"
      @apply="properties.applyLoadProfiles"
    />
    <DesignDataDialog v-if="design.active" :design="design" />
    <MeasurementsDialog v-if="design.active" :design="design" />
    <EarthNetworkDialog
      v-if="properties.networkEditor.value"
      :networks="properties.networkEditor.value"
      :links="properties.networkLinks.value"
      :couplings="properties.networkCouplings.value"
      :start="properties.networkStart.value"
      :error="properties.networkError.value"
      @close="properties.networkEditor.value = null"
      @apply="properties.applyEarthNetworks"
    />
    <CoordinationDialog
      v-if="properties.coordination.value"
      :data="properties.coordination.value"
      :combined="properties.coordinationCombined.value"
      :study="properties.study.value"
      :errors="properties.coordinationErrors.value"
      :parameter-errors="properties.parameterErrors.value"
      @close="properties.closeCoordination"
      @export="properties.exportCoordination"
      @mode="properties.setCoordinationMode"
      @base="properties.setCoordinationBase"
      @element-change="properties.setCoordinationField"
      @parameter-change="properties.setCoordinationParameter"
    />
    <AnalysisDialog
      :settings="workspace.analysisDialog.value?.settings ?? null"
      @cancel="workspace.analysisDialog.value = null"
      @run="workspace.runAnalysis"
    />
    <UnsavedDialog :names="dialogs.state.unsaved?.names ?? null" @answer="dialogs.answerUnsaved" />
    <PathDialog :request="dialogs.state.path?.request ?? null" @answer="dialogs.answerPath" />
    <RecentDialog
      v-model="dialogs.state.recent"
      :items="workspace.recent.value"
      @open="shell.openRecent"
      @remove="workspace.removeRecent"
      @browse="shell.browse"
    />
    <ConnectDialog
      v-model="dialogs.state.connect"
      :status="mcp.status.value"
      :busy="mcp.busy.value"
      @start="mcp.start"
      @settings="connectSettings"
      @copy="mcp.copyText"
    />
    <AboutDialog
      v-model="dialogs.state.about"
      :version="shell.version.value"
      :components="shell.components.value"
      @open="shell.openWebPage"
    />
    <ShortcutsDialog v-model="dialogs.state.shortcuts" />
    <RenumberDialog
      v-model="dialogs.state.renumber"
      :has-selection="editor.selectedElements.value.length > 0"
      @apply="shell.applyRenumber"
    />
    <SaveBlockDialog
      v-model="dialogs.state.saveBlock"
      :categories="shell.blocks.categories.value"
      :error="shell.blocks.error.value"
      :busy="shell.blocks.busy.value"
      @apply="shell.blocks.save"
    />
    <LinkReferencesDialog :request="dialogs.state.link" @cancel="dialogs.state.link = null" @apply="shell.applyLink" />
  </div>
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent, provide, ref, watch } from "vue";
import type { EuiFieldChange } from "@kavilgroup/engineering-ui";
import { EuiDocumentRail, EuiHeaderBar, EuiRibbon, EuiTabs } from "@kavilgroup/engineering-ui/navigation";
import { EuiNotifications, EuiStatusBar, EuiTooltips, EuiWorkspace } from "@kavilgroup/engineering-ui/workspace";
import { EuiDropdowns } from "@kavilgroup/engineering-ui/controls";
import AboutDialog from "./components/AboutDialog.vue";
import BlocksPanel from "./components/BlocksPanel.vue";
import ConnectDialog from "./components/ConnectDialog.vue";
import AiChangesPanel from "./components/AiChangesPanel.vue";
import AnalysisDialog from "./components/AnalysisDialog.vue";
import DatabaseDialog from "./components/DatabaseDialog.vue";
import ProjectSettingsDialog from "./components/ProjectSettingsDialog.vue";
import InspectorPanel from "./components/InspectorPanel.vue";
import LinkReferencesDialog from "./components/LinkReferencesDialog.vue";
import PalettePanel from "./components/PalettePanel.vue";
import RenumberDialog from "./components/RenumberDialog.vue";
import ShortcutsDialog from "./components/ShortcutsDialog.vue";
import ModePanel, { type InsertProperties } from "./components/ModePanel.vue";
import ResultsPanel from "./components/ResultsPanel.vue";
import MessagesPanel from "./components/MessagesPanel.vue";
import PathDialog from "./components/PathDialog.vue";
import RecentDialog from "./components/RecentDialog.vue";
import SchematicView from "./components/SchematicView.vue";
import EarthingPanel from "./components/EarthingPanel.vue";
import { focusZoneElements } from "./earthing";
import ReportPreview from "./components/ReportPreview.vue";
import ReportSettingsPanel from "./components/ReportSettingsPanel.vue";
import SaveBlockDialog from "./components/SaveBlockDialog.vue";
import SettingsDialog from "./components/SettingsDialog.vue";
import SheetList from "./components/SheetList.vue";
import UnsavedDialog from "./components/UnsavedDialog.vue";
import WindowControls from "./components/WindowControls.vue";
import { displayValues, useSelectionDetail } from "./composables/useSelectionDetail";
import { useShell, type SchematicHandle } from "./composables/useShell";
import type { FieldActionId } from "./composables/useProperties";
import type { BackendClient } from "./services/backend";
import { CHART_EXPORT } from "./chartExport";
import { modeShortcuts } from "./shortcuts";
import type { PlacedBlock } from "./schematic/tools";
import type { ResultValue } from "./services/types";
import { isDesktop } from "./services/native";

// Chart dialogs load with ECharts on first use (mounted only while open, so
// ECharts is not loaded at start-up)
const CoordinationDialog = defineAsyncComponent(() => import("./components/CoordinationDialog.vue"));
const CurveFieldDialog = defineAsyncComponent(() => import("./components/CurveFieldDialog.vue"));
const LoadProfileDialog = defineAsyncComponent(() => import("./components/LoadProfileDialog.vue"));
const EarthNetworkDialog = defineAsyncComponent(() => import("./components/EarthNetworkDialog.vue"));
const GraphDialog = defineAsyncComponent(() => import("./components/GraphDialog.vue"));
// Earthing design workbench (ADR 0080), loaded when the Design tab opens
const DesignCenter = defineAsyncComponent(() => import("./earthing-design/DesignCenter.vue"));
const DesignLeft = defineAsyncComponent(() => import("./earthing-design/DesignLeft.vue"));
const DesignInspector = defineAsyncComponent(() => import("./earthing-design/DesignInspector.vue"));
const MeasurementsDialog = defineAsyncComponent(() => import("./earthing-design/MeasurementsDialog.vue"));
const DesignDataDialog = defineAsyncComponent(() => import("./earthing-design/DesignDataDialog.vue"));

const props = defineProps<{ client?: BackendClient }>();
const shell = useShell(props.client);
const workspace = shell.workspace;
const dialogs = shell.dialogs;
const detail = useSelectionDetail(workspace);
const editor = shell.editor;
const properties = shell.properties;
const design = shell.design;
const mcp = shell.mcp;
const report = shell.report;
const reportShown = shell.reportShown;
const doc = computed(() => workspace.active.value);
// PDF export of the graph views (export.chart_pdf)
provide(CHART_EXPORT, (svg, name) => void workspace.exportChartPdf(svg, name));
/** Desktop shell: client-side title bar in the header bar. */
const desktop = isDesktop();
const LEFT_TABS = [
  { id: "elements", label: "Elements" },
  { id: "blocks", label: "Blocks" },
  { id: "sheets", label: "Sheets" },
];
const leftTab = ref("elements");
// Read again each time, as the files may have changed
watch(leftTab, (tab) => {
  if (tab === "blocks") void shell.blocks.load();
});
const sheetTabs = computed(() =>
  (doc.value?.state.sheets ?? []).map((sheet, index) => ({ id: sheet.uid, label: sheet.name || `Sheet ${index + 1}` })),
);
const aiTabLabel = computed(() => {
  const count = doc.value?.aiChanges.length ?? 0;
  return count ? `AI changes (${count})` : "AI changes";
});
const bottomTabs = computed(() => [
  { id: "messages", label: "Messages" },
  { id: "ai", label: aiTabLabel.value, testid: "ai-tab" },
]);
const viewKey = computed(() => (doc.value ? `${doc.value.id}:${doc.value.activeSheet}` : ""));

const insertCode = computed(() => {
  const t = editor.tool.value;
  return t.mode === "place" && t.source.kind === "element" ? t.source.code : null;
});

/** Insert-time properties (B03): the fields marked `floating` of the element being placed. */
const insertProperties = computed<InsertProperties | null>(() => {
  if (shell.blocks.options.value) return shell.blocks.options.value;
  const type = editor.insertType.value;
  if (!type) return null;
  const floating = editor.floating.value;
  const fields = (floating?.field_schema ?? type.fields).filter((f) => f.floating);
  return {
    name: type.name,
    fields,
    values: floating?.values ? displayValues(fields, floating.values) : {},
    errors: editor.insertErrors.value,
  };
});

/** Mouse and keys of the current mode, shown over the drawing (ADR 0067). */
const modePanel = computed(() => {
  const t = editor.tool.value;
  if (t.mode === "move") {
    const code = workspace.activeScene.value?.elements.find((item) => item.id === t.id)?.code;
    const type = editor.catalog.value?.types.find((item) => item.code === code);
    return { title: `Move ${type?.name ?? "element"}`, shortcuts: modeShortcuts("move") };
  }
  if (t.mode !== "place") return null;
  const floating = editor.floating.value;
  const options = { rotatable: floating?.rotatable, ports: floating?.port_count ?? 0 };
  return t.source.kind === "element"
    ? { title: `Insert ${editor.insertType.value?.name ?? ""}`, shortcuts: modeShortcuts("insert", options) }
    : {
        title: t.source.block ? `Insert ${t.source.block.item.name}` : "Paste",
        shortcuts: modeShortcuts("paste", options),
      };
});

function cancelMode() {
  editor.cancel();
  shell.schematic.value?.focus();
}

/** A value of the results panel: select its element or node, on its sheet. */
async function revealResult(value: ResultValue) {
  const node = value.at.length > 0;
  await workspace.reveal(node ? [] : [value.key], node ? [value.key] : []);
  // Selected to be found, not because of an error
  if (doc.value) doc.value.highlight = false;
}

// Selection list images of the shown fields (C01)
watch(
  () => [detail.element.value?.field_schema, detail.multiple.value?.field_schema, insertProperties.value?.fields],
  (schemas) => schemas.forEach((fields) => void editor.ensureImages(fields)),
  { immediate: true },
);

function startInsert(code: string) {
  editor.startInsert(code);
  shell.schematic.value?.focus();
}

/** Options of a block select another variant; other insert fields belong to the element. */
function onInsertChange(change: EuiFieldChange) {
  if (shell.blocks.options.value) void shell.blocks.setOption(change);
  else editor.setInsertField(change);
}

async function insertBlock(block: PlacedBlock) {
  await shell.blocks.insert(block);
  shell.schematic.value?.focus();
}

function onFieldChange(change: EuiFieldChange) {
  const element = detail.element.value;
  if (element) void editor.setFields([element.uid], change);
}

function onMultipleChange(change: EuiFieldChange) {
  const multiple = detail.multiple.value;
  if (multiple) void properties.setMultipleField(multiple.uids, change);
}

function onFieldEdit(uid: string, code: string) {
  const element = detail.element.value;
  if (element?.uid === uid) properties.editField(element, code);
}

function onFieldAction(uid: string, code: string, action: FieldActionId) {
  const element = detail.element.value;
  if (element?.uid === uid) properties.fieldAction(element, code, action);
}

/** Connect dialog › MCP settings: the MCP page of the program settings. */
function connectSettings() {
  dialogs.state.connect = false;
  shell.command("mcp-settings");
}

function onDatabase(uids: string[]) {
  const name = detail.element.value?.name ?? detail.multiple.value?.name ?? "";
  properties.openDatabase(uids, name);
}
</script>

<style scoped>
.shell {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--eui-frame);
  color: var(--eui-text);
}
.drawing__panels {
  position: absolute;
  top: var(--eui-space-3);
  right: var(--eui-space-3);
  z-index: 2;
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  max-height: calc(100% - 2 * var(--eui-space-3));
  overflow: auto;
  /* Room for the scroll bar from the start, so the panel never changes width */
  scrollbar-gutter: stable;
}
/* Over the title block, where it hides the least of the drawing */
.drawing__mode {
  position: absolute;
  right: var(--eui-space-3);
  bottom: var(--eui-space-3);
  z-index: 3;
  max-height: calc(100% - 2 * var(--eui-space-3));
  overflow: auto;
}
.drawing {
  position: relative;
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}
.left {
  display: flex;
  flex-direction: column;
  min-height: 100%;
}
.bottom {
  display: flex;
  flex-direction: column;
  min-height: 100%;
}
.drawing__placeholder {
  margin: auto;
  color: var(--eui-text-muted);
}
</style>

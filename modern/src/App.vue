<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Shell composition only: ribbon, rail, panels, status bar (frontend.md §2). -->
<template>
  <div class="shell">
    <header>
      <h1 class="eui-visually-hidden">GElectrical</h1>
      <EuiRibbon
        v-model="shell.activeTab.value"
        :tabs="shell.tabs.value"
        label="GElectrical ribbon"
        :busy="!!shell.busy.value"
        @command="shell.command"
      />
    </header>
    <EuiWorkspace
      v-model:sizes="shell.sizes.value"
      :show-left="shell.panels.value.showLeft"
      :show-right="shell.panels.value.showRight"
      :show-bottom="shell.panels.value.showBottom"
      left-label="Elements and sheets"
      right-label="Inspector"
      bottom-label="Messages"
      center-label="Drawing"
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
          @close="workspace.close"
        />
      </template>
      <template #left>
        <div class="left">
          <QTabs v-model="leftTab" dense align="left" no-caps class="left__tabs" aria-label="Left panel">
            <QTab name="elements" label="Elements" />
            <QTab name="sheets" label="Sheets" />
          </QTabs>
          <PalettePanel
            v-show="leftTab === 'elements'"
            :catalog="editor.catalog.value"
            :icons="editor.icons.value"
            :advanced="editor.advanced.value"
            :active-code="insertCode"
            @insert="startInsert"
            @advanced="editor.setAdvanced"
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
      <div class="drawing">
        <QTabs
          v-if="doc && doc.state.sheets.length > 1"
          :model-value="doc.activeSheet"
          dense
          align="left"
          no-caps
          outside-arrows
          class="drawing__tabs"
          aria-label="Sheets"
          @update:model-value="workspace.showSheet"
        >
          <QTab
            v-for="(sheet, index) in doc.state.sheets"
            :key="sheet.uid"
            :name="sheet.uid"
            :label="sheet.name || `Sheet ${index + 1}`"
          />
        </QTabs>
        <SchematicView
          v-if="doc && workspace.activeScene.value"
          :ref="(instance) => (shell.schematic.value = instance as SchematicHandle | null)"
          :key="viewKey"
          :scene="workspace.activeScene.value"
          :selection="doc.selection"
          :tool="editor.tool.value"
          :floating="editor.floating.value"
          :initial-view="editor.viewFor(viewKey)"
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
      </div>
      <template #right>
        <InspectorPanel
          v-model:tab="shell.inspectorTab.value"
          :title="detail.title.value"
          :element="detail.element.value"
          :values="detail.values.value"
          :errors="editor.fieldErrors.value"
          :node="detail.node.value"
          :results="detail.results.value"
          :has-results="!!doc?.results"
          :stale="!!shell.summary.value?.stale"
          :insert="insertProperties"
          :sheet="detail.sheet.value"
          :sheet-values="detail.sheetValues.value"
          :sheet-errors="editor.sheetErrors.value"
          @change="onFieldChange"
          @insert-change="editor.setInsertField"
          @sheet-change="editor.setSheetField"
        />
      </template>
      <template #bottom>
        <MessagesPanel
          :results="doc?.results ?? null"
          :stale="!!shell.summary.value?.stale"
          @reveal="workspace.reveal"
        />
      </template>
    </EuiWorkspace>
    <EuiStatusBar :items="shell.statusItems.value" :busy="shell.busy.value" />
    <EuiNotifications :items="shell.notifications.items.value" @dismiss="shell.notifications.dismiss" />
    <SettingsDialog v-model="shell.settingsOpen.value" />
    <UnsavedDialog :names="dialogs.state.unsaved?.names ?? null" @answer="dialogs.answerUnsaved" />
    <PathDialog :request="dialogs.state.path?.request ?? null" @answer="dialogs.answerPath" />
    <RecentDialog
      v-model="dialogs.state.recent"
      :items="workspace.recent.value"
      @open="shell.openRecent"
      @remove="workspace.removeRecent"
      @browse="shell.browse"
    />
    <AboutDialog v-model="dialogs.state.about" :version="shell.version.value" @open="openUrl" />
    <ShortcutsDialog v-model="dialogs.state.shortcuts" />
    <RenumberDialog
      v-model="dialogs.state.renumber"
      :has-selection="editor.selectedElements.value.length > 0"
      @apply="shell.applyRenumber"
    />
    <LinkReferencesDialog :request="dialogs.state.link" @cancel="dialogs.state.link = null" @apply="shell.applyLink" />
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import type { EuiFieldChange } from "@kavilgroup/engineering-ui";
import { QTab, QTabs } from "quasar";
import { EuiDocumentRail, EuiRibbon } from "@kavilgroup/engineering-ui/navigation";
import { EuiNotifications, EuiStatusBar, EuiWorkspace } from "@kavilgroup/engineering-ui/workspace";
import AboutDialog from "./components/AboutDialog.vue";
import InspectorPanel, { type InsertProperties } from "./components/InspectorPanel.vue";
import LinkReferencesDialog from "./components/LinkReferencesDialog.vue";
import PalettePanel from "./components/PalettePanel.vue";
import RenumberDialog from "./components/RenumberDialog.vue";
import ShortcutsDialog from "./components/ShortcutsDialog.vue";
import MessagesPanel from "./components/MessagesPanel.vue";
import PathDialog from "./components/PathDialog.vue";
import RecentDialog from "./components/RecentDialog.vue";
import SchematicView from "./components/SchematicView.vue";
import SettingsDialog from "./components/SettingsDialog.vue";
import SheetList from "./components/SheetList.vue";
import UnsavedDialog from "./components/UnsavedDialog.vue";
import { displayValues, useSelectionDetail } from "./composables/useSelectionDetail";
import { useShell, type SchematicHandle } from "./composables/useShell";
import type { BackendClient } from "./services/backend";
import { openUrl } from "./services/native";

const props = defineProps<{ client?: BackendClient }>();
const shell = useShell(props.client);
const workspace = shell.workspace;
const dialogs = shell.dialogs;
const detail = useSelectionDetail(workspace);
const editor = shell.editor;
const doc = computed(() => workspace.active.value);
const leftTab = ref<"elements" | "sheets">("elements");
const viewKey = computed(() => (doc.value ? `${doc.value.id}:${doc.value.activeSheet}` : ""));

const insertCode = computed(() => {
  const t = editor.tool.value;
  return t.mode === "place" && t.source.kind === "element" ? t.source.code : null;
});

/** Insert-time properties (B03): the fields marked `floating` of the element being placed. */
const insertProperties = computed<InsertProperties | null>(() => {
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

function startInsert(code: string) {
  editor.startInsert(code);
  shell.schematic.value?.focus();
}

function onFieldChange(change: EuiFieldChange) {
  const element = detail.element.value;
  if (element) void editor.setFields([element.uid], change);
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
.drawing {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}
.drawing__tabs {
  flex: none;
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
  background: var(--eui-panel);
}
.left {
  display: flex;
  flex-direction: column;
  min-height: 100%;
}
.left__tabs {
  flex: none;
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
}
.drawing__placeholder {
  margin: auto;
  color: var(--eui-text-muted);
}
</style>

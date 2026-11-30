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
      left-label="Sheets"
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
        <SheetList
          v-if="doc"
          :sheets="doc.state.sheets"
          :model-value="doc.activeSheet"
          @update:model-value="workspace.showSheet"
        />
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
          :key="`${doc.id}:${doc.activeSheet}`"
          :scene="workspace.activeScene.value"
          :selection="doc.selection"
          @update:selection="workspace.select"
          @pointer="shell.pointer.value = $event"
          @zoom="shell.zoom.value = $event"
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
          :node="detail.node.value"
          :results="detail.results.value"
          :has-results="!!doc?.results"
          :stale="!!shell.summary.value?.stale"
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
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { QTab, QTabs } from "quasar";
import { EuiDocumentRail, EuiRibbon } from "@kavilgroup/engineering-ui/navigation";
import { EuiNotifications, EuiStatusBar, EuiWorkspace } from "@kavilgroup/engineering-ui/workspace";
import AboutDialog from "./components/AboutDialog.vue";
import InspectorPanel from "./components/InspectorPanel.vue";
import MessagesPanel from "./components/MessagesPanel.vue";
import PathDialog from "./components/PathDialog.vue";
import RecentDialog from "./components/RecentDialog.vue";
import SchematicView from "./components/SchematicView.vue";
import SettingsDialog from "./components/SettingsDialog.vue";
import SheetList from "./components/SheetList.vue";
import UnsavedDialog from "./components/UnsavedDialog.vue";
import { useSelectionDetail } from "./composables/useSelectionDetail";
import { useShell, type SchematicHandle } from "./composables/useShell";
import type { BackendClient } from "./services/backend";
import { openUrl } from "./services/native";

const props = defineProps<{ client?: BackendClient }>();
const shell = useShell(props.client);
const workspace = shell.workspace;
const dialogs = shell.dialogs;
const detail = useSelectionDetail(workspace);
const doc = computed(() => workspace.active.value);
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
.drawing__placeholder {
  margin: auto;
  color: var(--eui-text-muted);
}
</style>

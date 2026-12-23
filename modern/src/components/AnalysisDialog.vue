<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Analysis settings (E01), as the legacy dialog (gelectrical/gtk/view/analysis.py):
     diagnostics, power flow (method, asymmetric), short circuit (symmetric,
     line to ground) and the export of results to a folder (F06). Run stores
     the values in the project and starts the analysis. The notes come from
     Python. -->
<template>
  <EuiDialog
    :model-value="!!settings"
    title="Analysis settings"
    :width="480"
    @update:model-value="(open) => !open && emit('cancel')"
  >
    <form v-if="settings" class="analysis" data-testid="analysis-settings" @submit.prevent="run">
      <fieldset class="eui-fieldset eui-fieldset--plain">
        <legend class="eui-section-title">Diagnostics</legend>
        <QToggle v-model="values.diagnostics" label="Run diagnostics" data-testid="analysis-diagnostics" />
      </fieldset>
      <fieldset class="eui-fieldset eui-fieldset--plain">
        <legend class="eui-section-title">Power flow</legend>
        <QToggle v-model="values.powerflow" label="Run power flow" data-testid="analysis-powerflow" />
        <div data-testid="analysis-pf-method">
          <QSelect
            v-model="values.pf_method"
            :options="settings.pf_methods"
            :disable="!values.powerflow"
            label="Method"
            dense
            outlined
            options-dense
          />
        </div>
        <QToggle
          v-model="values.three_phase"
          label="Asymmetric (three-phase) power flow"
          data-testid="analysis-three-phase"
        />
      </fieldset>
      <fieldset class="eui-fieldset eui-fieldset--plain">
        <legend class="eui-section-title">Short circuit</legend>
        <QToggle v-model="values.sc_sym" label="Symmetric short circuit" data-testid="analysis-sc-sym" />
        <QToggle v-model="values.sc_gf" label="Line-to-ground short circuit" data-testid="analysis-sc-gf" />
      </fieldset>
      <fieldset class="eui-fieldset eui-fieldset--plain">
        <legend class="eui-section-title">Export</legend>
        <QToggle v-model="values.export" label="Export results to a folder" data-testid="analysis-export" />
        <div class="analysis__folder">
          <div class="analysis__folder-input" data-testid="analysis-folder">
            <QInput
              v-model="folder"
              :disable="!values.export"
              label="Folder"
              dense
              outlined
              :error="!!folderError"
              :error-message="folderError"
            />
          </div>
          <QBtn flat no-caps label="Browse…" :disable="!values.export" @click="browse" />
        </div>
      </fieldset>
      <section
        v-if="notes.length"
        class="analysis__notes"
        role="note"
        aria-label="Limits of the chosen analysis"
        data-testid="analysis-notes"
      >
        <div v-for="note in notes" :key="note.title" class="analysis__note">
          <EuiIcon name="warning" :size="16" />
          <div class="analysis__note-body">
            <strong v-if="note.title">{{ note.title }}</strong>
            <p v-for="line in note.text" :key="line">{{ line }}</p>
            <ul v-if="note.items.length">
              <li v-for="item in note.items" :key="item">{{ item }}</li>
            </ul>
          </div>
        </div>
      </section>
      <button type="submit" hidden />
    </form>
    <template #actions>
      <QBtn flat no-caps label="Cancel" @click="emit('cancel')" />
      <QBtn unelevated no-caps color="primary" label="Run" data-testid="analysis-run" @click="run" />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";
import { QBtn, QInput, QSelect, QToggle } from "quasar";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import { parseNote } from "../format";
import type { AnalysisDialogSettings, AnalysisDialogValues } from "../services/types";

const props = defineProps<{
  settings: AnalysisDialogSettings | null;
  choose: () => Promise<string | null>;
}>();
const emit = defineEmits<{ cancel: []; run: [values: AnalysisDialogValues, folder: string | null] }>();

const values = reactive<AnalysisDialogValues>({
  diagnostics: true,
  powerflow: true,
  pf_method: "Power flow",
  three_phase: false,
  sc_sym: true,
  sc_gf: true,
  export: false,
});
const folder = ref("");
const folderError = ref("");

watch(
  () => props.settings,
  (settings) => {
    if (!settings) return;
    Object.assign(values, settings.values);
    folder.value = settings.folder ?? "";
    folderError.value = "";
  },
  { immediate: true },
);

/** Legacy notes: asymmetric power flow, then the power flow method. */
const notes = computed(() => {
  const all = props.settings?.notes ?? {};
  const out: string[] = [];
  if (values.three_phase && all.three_phase) out.push(all.three_phase);
  if (values.powerflow && all[values.pf_method]) out.push(all[values.pf_method]!);
  return out.map(parseNote);
});

async function browse() {
  const chosen = await props.choose();
  if (chosen) folder.value = chosen;
}

function run() {
  if (values.export && !folder.value.trim()) {
    folderError.value = "Choose a folder for the results";
    return;
  }
  emit("run", { ...values }, values.export ? folder.value.trim() : null);
}
</script>

<style scoped>
.analysis {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-3);
}
.analysis__folder {
  display: flex;
  align-items: flex-start;
  gap: var(--eui-space-2);
}
.analysis__folder-input {
  flex: 1;
}
.analysis__notes {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-3);
}
/* One box for each warning: the colour is on the icon, title and border; the
   text keeps the normal colour, as in the messages panel. */
.analysis__note {
  display: flex;
  align-items: flex-start;
  gap: var(--eui-space-4);
  padding: var(--eui-space-4);
  border: var(--eui-border-width) solid var(--eui-warning);
  border-radius: var(--eui-radius);
  background: var(--eui-warning-soft);
  color: var(--eui-text);
}
.analysis__note > .eui-icon {
  flex: none;
  color: var(--eui-warning);
}
.analysis__note-body {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  min-width: 0;
}
.analysis__note-body strong {
  color: var(--eui-warning);
}
.analysis__note-body :is(p, ul) {
  margin: 0;
}
.analysis__note-body ul {
  padding-left: var(--eui-space-6);
}
.analysis__note-body li + li {
  margin-top: var(--eui-space-1);
}
</style>

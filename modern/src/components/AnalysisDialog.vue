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
      <fieldset class="analysis__group">
        <legend>Diagnostics</legend>
        <QToggle v-model="values.diagnostics" label="Run diagnostics" data-testid="analysis-diagnostics" />
      </fieldset>
      <fieldset class="analysis__group">
        <legend>Power flow</legend>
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
      <fieldset class="analysis__group">
        <legend>Short circuit</legend>
        <QToggle v-model="values.sc_sym" label="Symmetric short circuit" data-testid="analysis-sc-sym" />
        <QToggle v-model="values.sc_gf" label="Line-to-ground short circuit" data-testid="analysis-sc-gf" />
      </fieldset>
      <fieldset class="analysis__group">
        <legend>Export</legend>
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
      <p v-if="notes.length" class="analysis__notes" role="note" data-testid="analysis-notes">
        <strong>Notes:</strong>
        <span v-for="note in notes" :key="note" class="analysis__note">{{ note }}</span>
      </p>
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
  return out;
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
.analysis__group {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  margin: 0;
  padding: 0;
  border: 0;
}
.analysis__group legend {
  margin-bottom: var(--eui-space-1);
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
  font-weight: 600;
  text-transform: uppercase;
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
  gap: var(--eui-space-1);
  margin: 0;
  color: var(--eui-warning);
  white-space: pre-line;
}
</style>

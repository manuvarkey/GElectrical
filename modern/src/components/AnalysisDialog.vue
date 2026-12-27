<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Analysis settings (E01), as the legacy dialog (gelectrical/gtk/view/analysis.py):
     diagnostics, power flow (method, asymmetric) and short circuit
     (symmetric, line to ground). Run stores the values in the project and
     starts the analysis; the outputs are on the Report tab (ADR 0083). The
     notes come from Python. -->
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
        <p class="analysis__hint">
          Also used without this option when a circuit has one or two phases, where that is possible.
        </p>
      </fieldset>
      <fieldset class="eui-fieldset eui-fieldset--plain">
        <legend class="eui-section-title">Short circuit</legend>
        <QToggle v-model="values.sc_sym" label="Symmetric short circuit" data-testid="analysis-sc-sym" />
        <QToggle v-model="values.sc_gf" label="Line-to-ground short circuit" data-testid="analysis-sc-gf" />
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
import { computed, reactive, watch } from "vue";
import { QBtn, QSelect, QToggle } from "quasar";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import { parseNote } from "../format";
import type { AnalysisDialogSettings, AnalysisDialogValues } from "../services/types";

const props = defineProps<{ settings: AnalysisDialogSettings | null }>();
const emit = defineEmits<{ cancel: []; run: [values: AnalysisDialogValues] }>();

const values = reactive<AnalysisDialogValues>({
  diagnostics: true,
  powerflow: true,
  pf_method: "Power flow",
  three_phase: false,
  sc_sym: true,
  sc_gf: true,
});

watch(
  () => props.settings,
  (settings) => {
    if (settings) Object.assign(values, settings.values);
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

function run() {
  emit("run", { ...values });
}
</script>

<style scoped>
.analysis {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-3);
}
.analysis__hint {
  margin: 0;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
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

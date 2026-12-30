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
      <button type="submit" hidden />
    </form>
    <template #actions>
      <QBtn flat no-caps label="Cancel" @click="emit('cancel')" />
      <QBtn unelevated no-caps color="primary" label="Run" data-testid="analysis-run" @click="run" />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { reactive, watch } from "vue";
import { QBtn, QSelect, QToggle } from "quasar";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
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
</style>

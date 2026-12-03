<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Protection or damage curve field (D07, C09): the curve as a log-log plot,
     its parameters (legacy "Edit parameters", applied together as one undo
     entry) and "Load from file" (a JSON curve file checked by Python). -->
<template>
  <EuiDialog
    :model-value="!!request"
    :title="`${detail?.caption ?? 'Curve'} – ${request?.name ?? ''}`"
    :width="900"
    @update:model-value="(open) => !open && emit('close')"
  >
    <div class="curve">
      <div class="curve__plot">
        <EuiLogLogPlot
          v-if="plot"
          :data="plot"
          :label="plot.title || 'Curve'"
          renderer="svg"
          :exportable="!!exportPdf"
          export-label="Export PDF"
          @export="exportPdf?.($event, plot.title || request?.name || 'Curve')"
        />
        <p v-else class="curve__empty">No curve data.</p>
      </div>
      <div class="curve__side">
        <EuiPropertyInspector
          v-if="detail && detail.parameters.fields.length"
          :fields="detail.parameters.fields"
          :values="values"
          :errors="errors"
          label="Curve parameters"
          data-testid="curve-parameters"
          @change="change"
        />
        <p v-else class="curve__empty">This curve has no parameters.</p>
      </div>
    </div>
    <template #actions>
      <QBtn
        flat
        no-caps
        label="Load from file…"
        :disable="!detail?.loadable"
        data-testid="curve-load-file"
        @click="emit('load-file')"
      />
      <span class="curve__spacer" />
      <QBtn flat no-caps label="Close" @click="emit('close')" />
      <QBtn
        unelevated
        no-caps
        color="primary"
        label="Apply"
        :disable="!Object.keys(pending).length"
        data-testid="curve-apply"
        @click="emit('apply', { ...pending })"
      />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { QBtn } from "quasar";
import type { EuiFieldChange, EuiFieldValue } from "@kavilgroup/engineering-ui";
import { EuiLogLogPlot } from "@kavilgroup/engineering-ui/charts";
import { useChartExport } from "../chartExport";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiPropertyInspector } from "@kavilgroup/engineering-ui/inspectors";
import { curveFieldData } from "../charts";
import type { CurveField, FieldSchema } from "../services/types";

export interface CurveRequest {
  uid: string;
  code: string;
  name: string;
  field: FieldSchema;
}

const props = defineProps<{
  request: CurveRequest | null;
  detail: CurveField | null;
  errors?: Record<string, string>;
}>();
const emit = defineEmits<{
  close: [];
  apply: [values: Record<string, EuiFieldValue>];
  "load-file": [];
}>();
const exportPdf = useChartExport();

const pending = ref<Record<string, EuiFieldValue>>({});
watch(
  () => props.detail,
  () => {
    pending.value = {};
  },
);

const values = computed<Record<string, EuiFieldValue>>(() => ({
  ...(props.detail?.parameters.values ?? {}),
  ...pending.value,
}));
const errors = computed(() => props.errors ?? {});
const plot = computed(() => curveFieldData(props.detail?.value ?? null, props.request?.field.graph_options));

function change(event: EuiFieldChange) {
  pending.value = { ...pending.value, [event.code]: event.value };
}
</script>

<style scoped>
.curve {
  display: grid;
  grid-template-columns: minmax(0, 3fr) minmax(240px, 2fr);
  gap: var(--eui-space-4);
  height: min(60vh, 520px);
}
.curve__plot {
  min-height: 0;
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
  overflow: hidden;
}
.curve__side {
  min-height: 0;
  overflow: auto;
}
.curve__empty {
  margin: var(--eui-space-4);
  color: var(--eui-text-muted);
}
.curve__spacer {
  flex: 1;
}
</style>

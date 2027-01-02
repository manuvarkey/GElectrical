<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Protection or damage curve field (D07, C09): the curve as a log-log plot,
     its parameters (legacy "Edit parameters", applied together as one undo
     entry) and "Load from file" (a JSON curve file checked by Python). A line
     protection curve with short-circuit data (ADR 0059) also shows that data
     and its let-through I²t and cut-off peak graphs, all from Python. -->
<template>
  <EuiDialog
    :model-value="!!request"
    :title="`${detail?.caption ?? 'Curve'} – ${request?.name ?? ''}`"
    :width="900"
    @update:model-value="(open) => !open && emit('close')"
  >
    <div class="curve">
      <div class="curve__main">
        <span v-if="views.length > 1" class="curve__views" role="radiogroup" aria-label="Graph">
          <label v-for="view in views" :key="view.id" class="eui-check">
            <input v-model="viewId" type="radio" name="curve-view" :value="view.id" />{{ view.label }}
          </label>
        </span>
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
      </div>
      <div class="curve__side">
        <section v-if="letThrough" class="curve__data" data-testid="curve-let-through">
          <h3 class="curve__heading">Short-circuit data</h3>
          <dl class="curve__facts">
            <div v-for="row in letThrough.rows" :key="row.label">
              <dt :data-tooltip="row.tooltip">{{ row.label }}</dt>
              <dd>{{ row.value }}</dd>
            </div>
          </dl>
        </section>
        <EuiPropertyInspector
          v-if="fields.length"
          :fields="fields"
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
        :disable="!Object.keys(edited).length"
        data-testid="curve-apply"
        @click="emit('apply', edited)"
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
import { coordinationData, curveFieldData } from "../charts";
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
/** Parameters that the choices made in the dialog hide, from the backend. */
const hidden = computed(() => {
  const choices = props.detail?.parameters.hidden ?? [];
  return new Set(choices.filter(({ code, value }) => values.value[code] === value).flatMap(({ fields }) => fields));
});
const fields = computed(() => (props.detail?.parameters.fields ?? []).filter(({ code }) => !hidden.value.has(code)));
/** The edits to apply. An edit of a hidden parameter stays in `pending`, for when its choice is made again. */
const edited = computed(() =>
  Object.fromEntries(Object.entries(pending.value).filter(([code]) => !hidden.value.has(code))),
);
const errors = computed(() => props.errors ?? {});
const letThrough = computed(() => props.detail?.let_through ?? null);

/** Trip curve, and the let-through graphs where the data has them. */
type ViewId = "curve" | "energy" | "peak";
const viewId = ref<ViewId>("curve");
const views = computed(() => {
  const graphs = letThrough.value?.graphs ?? {};
  return [
    { id: "curve" as const, label: "Trip curve" },
    ...(graphs.energy ? [{ id: "energy" as const, label: "Let-through I²t" }] : []),
    ...(graphs.peak ? [{ id: "peak" as const, label: "Cut-off peak" }] : []),
  ];
});
watch(views, (list) => {
  if (!list.some((view) => view.id === viewId.value)) viewId.value = "curve";
});

const plot = computed(() => {
  const graph = viewId.value === "curve" ? null : letThrough.value?.graphs[viewId.value];
  if (graph) return coordinationData(graph);
  return curveFieldData(props.detail?.value ?? null, props.request?.field.graph_options);
});

function change(event: EuiFieldChange) {
  // The inspector shows a number again only from a number, not from its text
  pending.value = { ...pending.value, [event.code]: event.number ?? event.value };
}
</script>

<style scoped>
.curve {
  display: grid;
  grid-template-columns: minmax(0, 3fr) minmax(240px, 2fr);
  gap: var(--eui-space-4);
  height: min(60vh, 520px);
}
.curve__main {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  min-height: 0;
}
.curve__views {
  display: flex;
  flex-wrap: wrap;
  gap: var(--eui-space-4);
}
.curve__plot {
  flex: 1;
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
.curve__data {
  margin: 0 var(--eui-space-6) var(--eui-space-4);
  padding-bottom: var(--eui-space-3);
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
}
.curve__heading {
  margin: 0 0 var(--eui-space-2);
  font-size: inherit;
  font-weight: 600;
}
.curve__facts {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  margin: 0;
}
.curve__facts > div {
  display: grid;
  grid-template-columns: 8rem minmax(0, 1fr);
  gap: var(--eui-space-3);
}
.curve__facts dt {
  color: var(--eui-text-muted);
}
.curve__facts dd {
  margin: 0;
  overflow-wrap: anywhere;
}
.curve__spacer {
  flex: 1;
}
</style>

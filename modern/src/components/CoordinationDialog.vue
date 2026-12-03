<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Protection coordination view (D03-D06): the time-current plot of the
     selected protection devices, damage curves and nodes (line or ground
     protection), and per curve the element fields and curve parameters. Each
     change is one backend command; the plot is redrawn from Python's
     protection.coordination after it. -->
<template>
  <EuiDialog
    :model-value="!!data"
    title="Coordination view"
    :width="1100"
    @update:model-value="(open) => !open && emit('close')"
  >
    <SplitPane v-if="data" class="coordination" :fraction="2 / 3" label="Resize the graph" :min-end="240">
      <template #start>
        <div class="coordination__main">
          <div class="coordination__modes" role="radiogroup" aria-label="Protection">
            <label v-for="mode in modes" :key="mode.id" class="eui-check">
              <input v-model="graphId" type="radio" name="coordination-mode" :value="mode.id" />{{ mode.label }}
            </label>
          </div>
          <div class="coordination__plot" data-testid="coordination-plot">
            <EuiLogLogPlot
              v-if="plot"
              :data="plot"
              :label="plot.title || 'Coordination'"
              renderer="svg"
              :exportable="!!exportPdf"
              export-label="Export PDF"
              @export="exportPdf?.($event, plot.title || 'Coordination')"
            />
            <p v-else class="eui-empty coordination__empty">
              Select protection devices, cables, transformers, motors or result nodes to coordinate.
            </p>
          </div>
        </div>
      </template>
      <template #end>
        <div class="coordination__side">
          <label class="eui-hint" :for="`${uid}-tab`">Curve</label>
          <select
            :id="`${uid}-tab`"
            v-model="tabIndex"
            class="eui-input"
            :disabled="!data.tabs.length"
            data-testid="coordination-tab"
          >
            <option v-for="(item, index) in data.tabs" :key="`${item.uid}.${item.curve}`" :value="index">
              {{ item.title }}
            </option>
          </select>
          <template v-if="tab">
            <EuiPropertyInspector
              v-if="tab.element.fields.length"
              :fields="tab.element.fields"
              :values="tab.element.values"
              :errors="errors"
              :label="`Fields of ${tab.title}`"
              data-testid="coordination-fields"
              @change="emit('element-change', tab.uid, $event)"
            />
            <EuiPropertyInspector
              :fields="tab.parameters.fields"
              :values="tab.parameters.values"
              :errors="parameterErrors"
              :label="`Parameters of ${tab.title}`"
              empty-label="No parameters"
              data-testid="coordination-parameters"
              @change="emit('parameter-change', tab.uid, tab.curve, $event)"
            />
          </template>
        </div>
      </template>
    </SplitPane>
    <template #actions>
      <QBtn
        flat
        no-caps
        label="Export settings…"
        :disable="!data?.tabs.length"
        data-testid="coordination-export"
        @click="emit('export')"
      />
      <span class="coordination__spacer" />
      <QBtn unelevated no-caps color="primary" label="Close" @click="emit('close')" />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, ref, useId, watch } from "vue";
import { QBtn } from "quasar";
import type { EuiFieldChange } from "@kavilgroup/engineering-ui";
import { EuiLogLogPlot } from "@kavilgroup/engineering-ui/charts";
import { useChartExport } from "../chartExport";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiPropertyInspector } from "@kavilgroup/engineering-ui/inspectors";
import { coordinationData } from "../charts";
import type { Coordination } from "../services/types";
import SplitPane from "./SplitPane.vue";

const props = withDefaults(
  defineProps<{
    data: Coordination | null;
    errors?: Record<string, string>;
    parameterErrors?: Record<string, string>;
  }>(),
  { errors: () => ({}), parameterErrors: () => ({}) },
);
const emit = defineEmits<{
  close: [];
  export: [];
  "element-change": [uid: string, change: EuiFieldChange];
  "parameter-change": [uid: string, curve: string, change: EuiFieldChange];
}>();
const exportPdf = useChartExport();

const uid = useId();
const graphId = ref<"line" | "ground">("line");
const tabIndex = ref(0);

const modes = computed(() => {
  const graphs = props.data?.graphs ?? {};
  return [
    ...(graphs.line ? [{ id: "line" as const, label: "Line protection" }] : []),
    ...(graphs.ground ? [{ id: "ground" as const, label: "Ground protection" }] : []),
  ];
});

watch(
  () => props.data,
  (data, previous) => {
    if (!data) return;
    if (!data.graphs[graphId.value]) graphId.value = data.graphs.line ? "line" : "ground";
    if (!previous || tabIndex.value >= data.tabs.length) tabIndex.value = 0;
  },
  { immediate: true },
);

const plot = computed(() => {
  const graph = props.data?.graphs[graphId.value];
  return graph ? coordinationData(graph) : null;
});
const tab = computed(() => props.data?.tabs[tabIndex.value] ?? null);
</script>

<style scoped>
.coordination {
  height: min(70vh, 620px);
}
.coordination__main,
.coordination__side {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: var(--eui-space-2);
  min-width: 0;
  min-height: 0;
}
.coordination__side {
  overflow: auto;
}
.coordination__modes {
  display: flex;
  gap: var(--eui-space-4);
}
.coordination__plot {
  flex: 1;
  min-height: 0;
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
  overflow: hidden;
}
.coordination__empty {
  margin: var(--eui-space-4);
}
.coordination__spacer {
  flex: 1;
}
</style>

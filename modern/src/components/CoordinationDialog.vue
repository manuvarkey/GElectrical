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
    :width="size[0]"
    :height="size[1]"
    resizable
    @resize="(w, h) => setView('coordination_dialog', [w, h])"
    @update:model-value="(open) => !open && emit('close')"
  >
    <SplitPane
      v-if="data"
      class="coordination"
      :fraction="2 / 3"
      label="Resize the graph"
      :min-end="240"
      :collapsed="sideHidden"
    >
      <template #start>
        <div class="coordination__main">
          <div class="coordination__modes">
            <span class="coordination__radios" role="radiogroup" aria-label="Protection">
              <label v-for="mode in modes" :key="mode.id" class="eui-check">
                <input v-model="graphId" type="radio" name="coordination-mode" :value="mode.id" />{{ mode.label }}
              </label>
            </span>
            <button
              type="button"
              class="eui-plain-button coordination__side-toggle"
              :aria-pressed="!sideHidden"
              :aria-label="sideHidden ? 'Show curve details' : 'Hide curve details'"
              :data-tooltip="
                sideHidden ? 'Show the curve fields and parameters' : 'Hide the curve fields and parameters'
              "
              data-testid="coordination-side-toggle"
              @click="toggleSide"
            >
              <EuiIcon name="chevron" :size="16" :class="{ 'coordination__side-icon--hidden': sideHidden }" />
              {{ sideHidden ? "Show details" : "Hide details" }}
            </button>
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
import { setView, viewBox, viewSize } from "../viewState";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";

const props = withDefaults(
  defineProps<{
    data: Coordination | null;
    errors?: Record<string, string>;
    parameterErrors?: Record<string, string>;
  }>(),
  { errors: () => ({}), parameterErrors: () => ({}) },
);
/** Curve details pane hidden (kept with the view state). */
const sideHidden = ref(viewSize("coordination_side_hidden", 0) === 1);
function toggleSide() {
  sideHidden.value = !sideHidden.value;
  setView("coordination_side_hidden", sideHidden.value ? 1 : 0);
}

/** Saved dialog size (read when the dialog opens). */
const size = computed<[number, number]>(() => (props.data ? viewBox("coordination_dialog", [1100, 720]) : [1100, 720]));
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
/* Fills the dialog, which the user can resize */
.coordination {
  height: 100%;
  min-height: 320px;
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
  align-items: center;
  gap: var(--eui-space-4);
}
.coordination__radios {
  display: flex;
  gap: var(--eui-space-4);
}
.coordination__side-toggle {
  display: inline-flex;
  align-items: center;
  gap: var(--eui-space-1);
  margin-left: auto;
  padding: var(--eui-space-1) var(--eui-space-2);
  border-radius: var(--eui-radius);
  color: var(--eui-text-muted);
}
.coordination__side-toggle:hover {
  background: var(--eui-hover);
  color: var(--eui-text);
}
.coordination__side-icon--hidden {
  transform: rotate(180deg);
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

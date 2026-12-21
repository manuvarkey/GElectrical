<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Inspector: properties of the selected element (C01, C03), the common
     properties of several elements of one type (C02), the insert-time
     properties of the element being placed (B03), the sheet and title block
     when nothing is selected (B19), and results (C05). Graph and data fields
     show an inline graph (C09) and open their editor; elements with an
     equipment database offer "Load from database" (C07). -->
<template>
  <div class="inspector">
    <EuiTabs
      :model-value="tab"
      :tabs="[
        { id: 'properties', label: 'Properties' },
        { id: 'results', label: resultsLabel },
      ]"
      label="Inspector"
      @update:model-value="tab = $event as typeof tab"
    />
    <div v-show="tab === 'properties'" class="inspector__body">
      <template v-if="insert">
        <h2 class="inspector__title">Insert {{ insert.name }}</h2>
        <p class="inspector__hint">
          Click on the drawing to place it; Shift+click places another. R rotates, C changes the attachment port, Escape
          cancels.
        </p>
        <EuiPropertyInspector
          :images="images"
          v-if="insert.fields.length"
          :fields="insert.fields"
          :values="insert.values"
          :errors="insert.errors"
          :label="`Insert properties of ${insert.name}`"
          data-testid="insert-properties"
          @change="emit('insert-change', $event)"
        />
      </template>
      <template v-else-if="element">
        <div class="inspector__head">
          <h2 class="inspector__title">{{ title }}</h2>
          <QBtn
            v-if="element.database"
            class="eui-compact inspector__database"
            flat
            no-caps
            color="accent"
            label="Load from database…"
            data-testid="load-database"
            @click="emit('database', [element.uid])"
          />
        </div>
        <p v-if="earthing" class="inspector__earthing" data-testid="earthing-row">
          <span>Earthing system: {{ earthing.label }}</span>
          <QBtn
            v-if="earthing.origin && earthing.origin !== element.uid"
            class="eui-compact"
            flat
            no-caps
            color="accent"
            label="Select origin"
            :aria-label="`Select the element that sets the earthing system (${earthing.label})`"
            @click="emit('select', [earthing.origin])"
          />
        </p>
        <EuiPropertyInspector
          :images="images"
          :fields="element.field_schema"
          :values="values"
          :errors="errors"
          :label="`Properties of ${title}`"
          filterable
          :field-actions="fieldActions"
          data-testid="element-properties"
          @change="emit('change', $event)"
          @edit="emit('edit', element.uid, $event)"
          @action="onFieldAction"
        >
          <template v-if="showGraphs" #field-after="{ field }">
            <FieldPreview
              v-if="previewable(field)"
              :field="field"
              :value="element.fields[field.code]"
              :profiles="profiles"
            />
          </template>
        </EuiPropertyInspector>
      </template>
      <template v-else-if="multiple">
        <div class="inspector__head">
          <h2 class="inspector__title">{{ title }}</h2>
          <QBtn
            v-if="multiple.database"
            class="eui-compact inspector__database"
            flat
            no-caps
            color="accent"
            label="Load from database…"
            data-testid="load-database"
            @click="emit('database', multiple.uids)"
          />
        </div>
        <EuiPropertyInspector
          :images="images"
          :fields="multipleFields"
          :values="multipleValues"
          :errors="errors"
          :mixed="multiple.mixed"
          :label="`Properties of ${title}`"
          filterable
          data-testid="multiple-properties"
          @change="emit('multiple-change', $event)"
        />
      </template>
      <template v-else-if="title">
        <h2 class="inspector__title">{{ title }}</h2>
        <p class="inspector__empty">{{ node ? "Nodes have no properties." : "Select a single element." }}</p>
      </template>
      <template v-else-if="sheet">
        <h2 class="inspector__title">Sheet properties – {{ sheet.name }}</h2>
        <EuiPropertyInspector
          :images="images"
          :fields="sheet.field_schema"
          :values="sheetValues"
          :errors="sheetErrors"
          :label="`Properties of sheet ${sheet.name}`"
          data-testid="sheet-properties"
          @change="emit('sheet-change', $event)"
        />
      </template>
      <p v-else class="inspector__empty">Select an element or a result node on the drawing.</p>
    </div>
    <div v-show="tab === 'results'" class="inspector__body">
      <h2 v-if="title" class="inspector__title">{{ title }}</h2>
      <p v-if="stale && results.length" class="inspector__stale" role="note">
        Results are out of date; run the analysis again.
      </p>
      <table v-if="results.length" class="inspector__results" :aria-label="`Results of ${title}`" data-testid="results">
        <!-- Fixed column widths: a long text value wraps instead of squeezing the captions -->
        <colgroup>
          <col class="inspector__caption-col" />
          <col />
        </colgroup>
        <tbody>
          <template v-for="(field, index) in results" :key="field.code">
            <!-- Category heading, where the category changes (the backend sends them in order) -->
            <tr v-if="field.category && field.category !== results[index - 1]?.category" class="inspector__category">
              <th colspan="2" scope="colgroup">{{ field.category }}</th>
            </tr>
            <tr :data-result="field.code">
              <th
                scope="row"
                :data-tooltip-heading="field.tooltip ? field.caption || field.code : undefined"
                :data-tooltip="field.tooltip || undefined"
              >
                {{ field.caption || field.code }}
              </th>
              <td>
                <span class="inspector__result">
                  <!-- Time series: minimum, mean and maximum (one row per series) -->
                  <span
                    v-if="resultSummary(field)"
                    class="inspector__summary"
                    :class="{ 'inspector__summary--labelled': resultSummary(field)!.some((row) => row.label) }"
                    :aria-label="summaryText(field)"
                    role="img"
                  >
                    <span v-if="resultSummary(field)!.some((row) => row.label)" />
                    <span class="inspector__summary-head">min</span>
                    <span class="inspector__summary-head">mean</span>
                    <span class="inspector__summary-head">max</span>
                    <template v-for="(row, index) in resultSummary(field)!" :key="index">
                      <span v-if="resultSummary(field)!.some((item) => item.label)" class="inspector__summary-label">
                        {{ row.label }}
                      </span>
                      <span>{{ row.min }}</span>
                      <span>{{ row.mean }}</span>
                      <span>{{ row.max }}</span>
                    </template>
                  </span>
                  <span v-if="resultSummary(field) && field.unit" class="inspector__summary-unit">{{
                    field.unit
                  }}</span>
                  <template v-else-if="!resultSummary(field)">{{ formatResult(field) }}</template>
                  <button
                    v-if="isResultGraph(field)"
                    type="button"
                    class="eui-plain-button inspector__graph-button"
                    :aria-label="`Display graph – ${field.caption || field.code}`"
                    data-tooltip-heading="Display graph"
                    data-tooltip="Show the graph in a larger window"
                    @click="emit('graph', resultGraph(field))"
                  >
                    <EuiIcon name="chart" :size="16" />
                  </button>
                </span>
              </td>
            </tr>
            <tr v-if="showResultGraphs && isResultGraph(field)" class="inspector__graph-row">
              <td colspan="2"><ResultGraph :field="field" /></td>
            </tr>
          </template>
        </tbody>
      </table>
      <p v-else class="inspector__empty">
        {{
          !title
            ? "Select an element or a result node on the drawing."
            : hasResults
              ? "No results for this selection."
              : "No analysis results."
        }}
      </p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent } from "vue";
import { QBtn } from "quasar";
import { EuiTabs } from "@kavilgroup/engineering-ui/navigation";
import { EuiPropertyInspector } from "@kavilgroup/engineering-ui/inspectors";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import { fieldGraph, isResultGraph, resultGraph, type GraphView } from "../charts";
import { formatResult, resultSummary } from "../format";
import type { FieldActionId } from "../composables/useProperties";
import type { EuiFieldAction, EuiFieldChange, EuiFieldSchema, EuiFieldValue } from "@kavilgroup/engineering-ui";
import type {
  EarthingElement,
  CurveData,
  ElementDetail,
  FieldSchema,
  LoadProfiles,
  NodeResult,
  ResultField,
  SelectionDetail,
  SheetDetail,
} from "../services/types";

// Charts load with the first preview (ECharts stays out of the start bundle)
const FieldPreview = defineAsyncComponent(() => import("./FieldPreview.vue"));
const ResultGraph = defineAsyncComponent(() => import("./ResultGraph.vue"));

export interface InsertProperties {
  name: string;
  fields: EuiFieldSchema[];
  values: Record<string, EuiFieldValue>;
  errors: Record<string, string>;
}

const props = withDefaults(
  defineProps<{
    title: string;
    element: ElementDetail | null;
    values: Record<string, EuiFieldValue>;
    errors?: Record<string, string>;
    node: NodeResult | null;
    results: ResultField[];
    hasResults: boolean;
    stale: boolean;
    insert?: InsertProperties | null;
    sheet?: SheetDetail | null;
    sheetValues?: Record<string, EuiFieldValue>;
    sheetErrors?: Record<string, string>;
    multiple?: SelectionDetail | null;
    multipleValues?: Record<string, EuiFieldValue>;
    profiles?: LoadProfiles | null;
    showGraphs?: boolean;
    /** Program setting "Show graphs in field view" for result graphs (C05). */
    showResultGraphs?: boolean;
    /** Selection list images (C01): data URLs by image name. */
    images?: Record<string, string>;
    /** Earthing system of the element while the earthing view is on (ADR 0037). */
    earthing?: EarthingElement | null;
  }>(),
  {
    earthing: null,
    errors: () => ({}),
    insert: null,
    sheet: null,
    sheetValues: () => ({}),
    sheetErrors: () => ({}),
    multiple: null,
    multipleValues: () => ({}),
    profiles: null,
    showGraphs: true,
    showResultGraphs: true,
  },
);
const emit = defineEmits<{
  change: [EuiFieldChange];
  "multiple-change": [EuiFieldChange];
  "insert-change": [EuiFieldChange];
  "sheet-change": [EuiFieldChange];
  /** A graph, data or path field's editor (element uid, field code). */
  edit: [uid: string, code: string];
  /** Load from database for these elements. */
  database: [uids: string[]];
  /** Field actions: load a curve data file, edit curve parameters, or edit the field's load profile. */
  "field-action": [uid: string, code: string, action: FieldActionId];
  /** Show a graph in the graph dialog. */
  graph: [graph: GraphView];
  /** Select elements (the origin of the earthing system). */
  select: [uids: string[]];
}>();

/**
 * Buttons of graph and data fields (legacy field view). Curves: load a data
 * file (editable curves only), edit the parameters (curves with parameters)
 * and display the graph in a larger window. Load profiles (graph fields):
 * open the load profile editor on the field's profile; the inline preview
 * shows the graph. Earth network fields: open the earth network editor.
 */
const fieldActions = computed<Record<string, EuiFieldAction[]>>(() => {
  const element = props.element;
  if (!element) return {};
  const out: Record<string, EuiFieldAction[]> = {};
  for (const field of element.field_schema) {
    const value = element.fields[field.code];
    const graph: EuiFieldAction = {
      id: "graph",
      label: "Display graph",
      icon: "chart",
      tooltip: "Show the graph in a larger window",
      disabled: !fieldGraph(field, value, props.profiles),
    };
    if (field.type === "data") {
      const parameters = (value as CurveData | null)?.parameters;
      out[field.code] = [
        {
          id: "load",
          label: "Load data from file",
          icon: "import",
          tooltip: "Replace the curve with a JSON data file",
          disabled: field.editable === false,
        },
        {
          id: "parameters",
          label: "Edit parameters",
          icon: "settings",
          tooltip: "Edit the parameters of the curve",
          disabled: !parameters || !Object.keys(parameters).length,
        },
        graph,
      ];
    } else if (field.type === "graph")
      out[field.code] = [
        {
          id: "profiles",
          label: "Edit load profile",
          icon: "edit",
          tooltip: "Open the load profile editor on this profile",
        },
      ];
    else if (field.project_list === "earth_networks")
      out[field.code] = [
        {
          id: "networks",
          label: "Edit earth networks",
          icon: "edit",
          tooltip: "Add earth networks or change their resistance",
        },
      ];
  }
  return out;
});

function onFieldAction(code: string, id: string) {
  const element = props.element;
  if (!element) return;
  if (id === "graph") {
    const field = element.field_schema.find((f) => f.code === code);
    const graph = field && fieldGraph(field, element.fields[code], props.profiles);
    if (graph) emit("graph", graph);
  } else if (id === "load" || id === "parameters" || id === "profiles" || id === "networks")
    emit("field-action", element.uid, code, id);
}

/** Spoken form of a time-series summary. */
function summaryText(field: ResultField): string {
  const unit = field.unit ? ` ${field.unit}` : "";
  return (resultSummary(field) ?? [])
    .map((row) => `${row.label ? `${row.label}: ` : ""}min ${row.min}, mean ${row.mean}, max ${row.max}${unit}`)
    .join("; ");
}

function previewable(field: FieldSchema): boolean {
  return field.type === "graph" || field.type === "data";
}

/** Several elements: curve and path fields are edited one element at a time (legacy). */
const multipleFields = computed(() =>
  (props.multiple?.field_schema ?? []).filter((field) => !["data", "path"].includes(field.type)),
);

const tab = defineModel<"properties" | "results">("tab", { default: "properties" });
const resultsLabel = computed(() => (props.results.length ? `Results (${props.results.length})` : "Results"));
</script>

<style scoped>
.inspector {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}
.inspector__earthing {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--eui-space-2);
  margin: 0 0 var(--eui-space-2);
  font-size: var(--eui-font-size-small);
}
.inspector__head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  column-gap: var(--eui-space-2);
  padding-right: var(--eui-space-2);
}
.inspector__database {
  flex: none;
  margin-left: var(--eui-space-2);
  white-space: nowrap;
}
/* Quasar's typography gives h2 a 60 px line height: reset it with the size */
.inspector__title {
  margin: var(--eui-space-3) var(--eui-space-6) var(--eui-space-2);
  font-size: var(--eui-font-size);
  font-weight: 600;
  line-height: var(--eui-line-height);
}
.inspector__body {
  flex: 1;
  min-height: 0;
  overflow: auto;
}
.inspector__empty,
.inspector__stale,
.inspector__hint {
  margin: var(--eui-space-3) var(--eui-space-4);
  color: var(--eui-text-muted);
}
.inspector__hint {
  margin-top: 0;
  font-size: var(--eui-font-size-small);
}
.inspector__stale {
  color: var(--eui-warning);
}
.inspector__results {
  width: 100%;
  border-collapse: collapse;
  /* Column widths come from the colgroup, not from the longest value, so
     a long text result cannot squeeze the captions (as in the property
     inspector, whose captions also keep a fixed share) */
  table-layout: fixed;
  font-variant-numeric: tabular-nums;
}
.inspector__caption-col {
  width: 42%;
}
.inspector__results th,
.inspector__results td {
  padding: var(--eui-space-1) var(--eui-space-6);
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
  text-align: left;
  font-weight: normal;
}
.inspector__results th {
  color: var(--eui-text-muted);
}
.inspector__results td {
  text-align: right;
}
/* Long captions and text values wrap within their column */
.inspector__results th,
.inspector__results td {
  overflow-wrap: anywhere;
}
/* Result category headings: the look of the property headings */
.inspector__results .inspector__category th {
  padding-top: var(--eui-space-3);
  padding-bottom: var(--eui-space-1);
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
  font-size: var(--eui-font-size-small);
  font-weight: 600;
  text-align: left;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}
.inspector__result {
  display: inline-flex;
  max-width: 100%;
  align-items: center;
  gap: var(--eui-space-2);
}
.inspector__summary {
  display: inline-grid;
  grid-template-columns: repeat(3, auto);
  column-gap: var(--eui-space-4);
  row-gap: 0;
  text-align: right;
}
.inspector__summary--labelled {
  grid-template-columns: auto repeat(3, auto);
}
.inspector__summary-head {
  color: var(--eui-text-hint);
  font-size: var(--eui-font-size-caption);
  text-transform: uppercase;
}
.inspector__summary-label {
  color: var(--eui-text-muted);
  text-align: left;
}
.inspector__summary-unit {
  align-self: flex-end;
  color: var(--eui-text-muted);
}
.inspector__graph-button {
  display: inline-flex;
  padding: 2px;
  border-radius: var(--eui-radius);
  color: var(--eui-icon);
}
.inspector__graph-button:hover {
  background: var(--eui-hover);
}
.inspector__results .inspector__graph-row td {
  padding: 0;
}
</style>

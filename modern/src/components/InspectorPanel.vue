<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Inspector: properties of the selected element (editable since M10), the
     insert-time properties of the element being placed (B03), the sheet and
     title block when nothing is selected (B19), and results (C05). Graph and
     table editors, database values and multi-selection editing are M11. -->
<template>
  <div class="inspector">
    <QTabs v-model="tab" dense align="left" no-caps class="inspector__tabs" aria-label="Inspector">
      <QTab name="properties" label="Properties" />
      <QTab name="results" :label="resultsLabel" />
    </QTabs>
    <div v-show="tab === 'properties'" class="inspector__body">
      <template v-if="insert">
        <h2 class="inspector__title">Insert {{ insert.name }}</h2>
        <p class="inspector__hint">
          Click on the drawing to place it; Shift+click places another. R rotates, C changes the attachment port, Escape
          cancels.
        </p>
        <EuiPropertyInspector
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
        <h2 class="inspector__title">{{ title }}</h2>
        <EuiPropertyInspector
          :fields="element.field_schema"
          :values="values"
          :errors="errors"
          :label="`Properties of ${title}`"
          filterable
          data-testid="element-properties"
          @change="emit('change', $event)"
        />
      </template>
      <template v-else-if="title">
        <h2 class="inspector__title">{{ title }}</h2>
        <p class="inspector__empty">{{ node ? "Nodes have no properties." : "Select a single element." }}</p>
      </template>
      <template v-else-if="sheet">
        <h2 class="inspector__title">Sheet properties – {{ sheet.name }}</h2>
        <EuiPropertyInspector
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
        <tbody>
          <tr v-for="field in results" :key="field.code" :data-result="field.code">
            <th scope="row">{{ field.caption || field.code }}</th>
            <td>{{ formatResult(field) }}</td>
          </tr>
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
import { computed } from "vue";
import { QTab, QTabs } from "quasar";
import { EuiPropertyInspector } from "@kavilgroup/engineering-ui/inspectors";
import { formatResult } from "../format";
import type { EuiFieldChange, EuiFieldSchema, EuiFieldValue } from "@kavilgroup/engineering-ui";
import type { ElementDetail, NodeResult, ResultField, SheetDetail } from "../services/types";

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
  }>(),
  { errors: () => ({}), insert: null, sheet: null, sheetValues: () => ({}), sheetErrors: () => ({}) },
);
const emit = defineEmits<{
  change: [EuiFieldChange];
  "insert-change": [EuiFieldChange];
  "sheet-change": [EuiFieldChange];
}>();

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
.inspector__tabs {
  flex: none;
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
}
.inspector__title {
  margin: var(--eui-space-3) var(--eui-space-4) var(--eui-space-2);
  font-size: var(--eui-font-size);
  font-weight: 600;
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
  font-variant-numeric: tabular-nums;
}
.inspector__results th,
.inspector__results td {
  padding: var(--eui-space-1) var(--eui-space-4);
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
</style>

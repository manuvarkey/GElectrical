<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Inspector of the selection: read-only properties and results (M9; C05).
     Editing arrives with M11. -->
<template>
  <div class="inspector">
    <QTabs v-model="tab" dense align="left" no-caps class="inspector__tabs" aria-label="Inspector">
      <QTab name="properties" label="Properties" />
      <QTab name="results" :label="resultsLabel" />
    </QTabs>
    <p v-if="!title" class="inspector__empty">Select an element or a result node on the drawing.</p>
    <template v-else>
      <h2 class="inspector__title">{{ title }}</h2>
      <div v-show="tab === 'properties'" class="inspector__body">
        <EuiPropertyInspector
          v-if="element"
          :fields="element.field_schema"
          :values="values"
          :label="`Properties of ${title}`"
          readonly
          filterable
        />
        <p v-else class="inspector__empty">{{ node ? "Nodes have no properties." : "Select a single element." }}</p>
      </div>
      <div v-show="tab === 'results'" class="inspector__body">
        <p v-if="stale && results.length" class="inspector__stale" role="note">
          Results are out of date; run the analysis again.
        </p>
        <table
          v-if="results.length"
          class="inspector__results"
          :aria-label="`Results of ${title}`"
          data-testid="results"
        >
          <tbody>
            <tr v-for="field in results" :key="field.code" :data-result="field.code">
              <th scope="row">{{ field.caption || field.code }}</th>
              <td>{{ formatResult(field) }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="inspector__empty">
          {{ hasResults ? "No results for this selection." : "No analysis results." }}
        </p>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { QTab, QTabs } from "quasar";
import { EuiPropertyInspector } from "@kavilgroup/engineering-ui/inspectors";
import { formatResult } from "../format";
import type { EuiFieldValue } from "@kavilgroup/engineering-ui";
import type { ElementDetail, NodeResult, ResultField } from "../services/types";

const props = defineProps<{
  title: string;
  element: ElementDetail | null;
  values: Record<string, EuiFieldValue>;
  node: NodeResult | null;
  results: ResultField[];
  hasResults: boolean;
  stale: boolean;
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
.inspector__stale {
  margin: var(--eui-space-3) var(--eui-space-4);
  color: var(--eui-text-muted);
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

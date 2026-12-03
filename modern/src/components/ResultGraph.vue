<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Result graph of a time-series result field (C05): the legacy results pane
     drew graph results with the field view's graph. Compact and read only;
     every point, limit and label comes from Python. -->
<template>
  <div class="result-graph" :data-result-graph="field.code">
    <div class="result-graph__chart"><GraphChart :graph="graph" compact /></div>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import GraphChart from "./GraphChart.vue";
import { resultGraph } from "../charts";
import type { ResultField } from "../services/types";

const props = defineProps<{ field: ResultField }>();

const graph = computed(() => resultGraph(props.field));
</script>

<style scoped>
.result-graph {
  /* Shrinks with the panel: the chart is out of the flow, so its last pixel
     width never holds the panel (or the results table) wide */
  position: relative;
  min-width: 0;
  height: 180px;
  margin: var(--eui-space-1) var(--eui-space-6) var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
  overflow: hidden;
}
.result-graph__chart {
  position: absolute;
  inset: 0;
}
</style>

<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Result graph of a time-series result field (C05): the legacy results pane
     drew graph results with the field view's graph. Read only; every point,
     limit and label comes from Python. -->
<template>
  <div class="result-graph" :data-result-graph="field.code">
    <EuiSeriesChart
      :series="series"
      :x="axes.x"
      :y="axes.y"
      :label="`${field.caption}: ${title}`"
      :exportable="false"
      step
    />
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { EuiSeriesChart } from "@kavilgroup/engineering-ui/charts";
import { resultGraphAxes, modelPoints } from "../charts";
import type { GraphModel, ResultField } from "../services/types";

const props = defineProps<{ field: ResultField }>();

const graph = computed(() => props.field.value as [string, GraphModel[]]);
const title = computed(() => graph.value[0]);
const axes = computed(() => resultGraphAxes(props.field.graph_options));
const series = computed(() =>
  graph.value[1].map((model, index) => ({
    id: `${index}`,
    label: model.title || props.field.caption,
    points: modelPoints(model),
  })),
);
</script>

<style scoped>
.result-graph {
  height: 200px;
  margin: var(--eui-space-1) var(--eui-space-4) var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
  overflow: hidden;
}
</style>

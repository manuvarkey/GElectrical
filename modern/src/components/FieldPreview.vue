<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Inline graph of a graph field (load profile) or data field (protection or
     damage curve) in the properties pane (C09, program setting "Show graphs
     in field view"). Compact and read only; the field's "Display graph"
     action opens it in the graph dialog. -->
<template>
  <div v-if="graph" class="preview" :class="{ 'preview--curve': graph.kind === 'loglog' }" :data-preview="field.code">
    <div class="preview__chart"><GraphChart :graph="graph" compact /></div>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import GraphChart from "./GraphChart.vue";
import { fieldGraph } from "../charts";
import type { FieldSchema, LoadProfiles } from "../services/types";

const props = defineProps<{ field: FieldSchema; value: unknown; profiles: LoadProfiles | null }>();

const graph = computed(() => fieldGraph(props.field, props.value, props.profiles));
</script>

<style scoped>
.preview {
  /* Shrinks with the panel: the chart is out of the flow, so its last pixel
     width never holds the panel (or the results table) wide */
  position: relative;
  min-width: 0;
  height: 180px;
  margin: 0 var(--eui-space-2) var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
  overflow: hidden;
}
.preview--curve {
  height: 220px;
}
.preview__chart {
  position: absolute;
  inset: 0;
}
</style>

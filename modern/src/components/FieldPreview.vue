<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Inline graph of a graph field (load profile) or data field (protection or
     damage curve) in the properties pane (C09, program setting "Show graphs
     in field view"). Read only; the curve dialog and the load profile editor
     edit them. -->
<template>
  <div v-if="profile" class="preview" :data-preview="field.code">
    <EuiSeriesChart
      :series="profile.series"
      :x="profile.axes.x"
      :y="profile.axes.y"
      :label="`${field.caption}: ${profile.title}`"
      :exportable="false"
      step
    />
  </div>
  <div v-else-if="curve" class="preview preview--curve" :data-preview="field.code">
    <EuiLogLogPlot :data="curve" :label="`${field.caption}: ${curve.title}`" :legend="false" :exportable="false" />
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { EuiLogLogPlot, EuiSeriesChart } from "@kavilgroup/engineering-ui/charts";
import { curveFieldData, modelPoints, profileAxes } from "../charts";
import type { CurveData, FieldSchema, LoadProfiles } from "../services/types";

const props = defineProps<{ field: FieldSchema; value: unknown; profiles: LoadProfiles | null }>();

const profile = computed(() => {
  if (props.field.type !== "graph" || typeof props.value !== "string") return null;
  const entry = props.profiles?.[props.value];
  if (!entry) return null;
  const [title, models] = entry;
  return {
    title,
    axes: profileAxes(props.field.graph_options),
    series: models.map((model, index) => ({ id: `${index}`, label: model.title || title, points: modelPoints(model) })),
  };
});

const curve = computed(() =>
  props.field.type === "data" ? curveFieldData(props.value as CurveData | null, props.field.graph_options) : null,
);
</script>

<style scoped>
.preview {
  height: 200px;
  margin: 0 0 var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
  overflow: hidden;
}
.preview--curve {
  height: 220px;
}
</style>

<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Largest number of colour steps of a result, a value of the layout. -->
<template>
  <label :data-tooltip="tooltip">
    Steps
    <input
      class="eui-input steps"
      type="number"
      min="2"
      max="30"
      :data-testid="testId"
      :value="layout.values[code]"
      :disabled="!design.editable"
      @change="onChange"
    />
  </label>
</template>

<script setup lang="ts">
import type { LayoutDetail } from "../types";
import type { EarthingDesign } from "../useEarthingDesign";

const props = defineProps<{
  design: EarthingDesign;
  layout: LayoutDetail;
  code: "map_steps" | "density_steps";
  tooltip: string;
  testId: string;
}>();

function onChange(event: Event) {
  const input = event.target as HTMLInputElement;
  const value = input.valueAsNumber;
  if (Number.isInteger(value) && value >= 2 && value <= 30) void props.design.setLayoutValue(props.code, value);
  else input.value = String(props.layout.values[props.code]);
}
</script>

<style scoped>
.steps {
  width: 56px;
  margin-left: var(--eui-space-1);
}
</style>

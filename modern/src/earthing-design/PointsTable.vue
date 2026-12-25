<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Coordinates of a strip or an outline, typed exactly (the grid only
     limits what is drawn with the pointer). -->
<template>
  <table class="eui-table points" aria-label="Points">
    <thead>
      <tr>
        <th scope="col" class="points__number">Point</th>
        <th scope="col">X (m)</th>
        <th scope="col">Y (m)</th>
        <th scope="col"><span class="eui-visually-hidden">Remove</span></th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="(point, index) in points" :key="index">
        <td>{{ index + 1 }}</td>
        <td v-for="axis in [0, 1]" :key="axis">
          <input
            class="eui-input eui-input--block"
            type="number"
            step="any"
            :value="point[axis]"
            :aria-label="`${axis ? 'Y' : 'X'} of point ${index + 1} in metres`"
            @change="change(index, axis, $event)"
          />
        </td>
        <td>
          <button
            type="button"
            class="points__remove"
            :aria-label="`Remove point ${index + 1}`"
            :disabled="points.length <= least"
            @click="
              emit(
                'change',
                points.filter((_, i) => i !== index),
              )
            "
          >
            <EuiIcon name="trash" :size="14" />
          </button>
        </td>
      </tr>
    </tbody>
  </table>
</template>

<script setup lang="ts">
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import type { PlanPoint } from "./types";

const props = defineProps<{ points: PlanPoint[]; least: number }>();
const emit = defineEmits<{ change: [points: PlanPoint[]] }>();

function change(index: number, axis: number, event: Event) {
  const input = event.target as HTMLInputElement;
  const value = input.valueAsNumber;
  if (Number.isNaN(value)) {
    input.value = String(props.points[index]![axis]);
    return;
  }
  const points = props.points.map((point): PlanPoint => [...point]);
  points[index]![axis] = value;
  emit("change", points);
}
</script>

<style scoped>
.points {
  width: calc(100% - 2 * var(--eui-space-4));
  margin: var(--eui-space-2) var(--eui-space-4);
  font-variant-numeric: tabular-nums;
}
.points__remove {
  display: inline-flex;
  padding: var(--eui-space-1);
  border: 0;
  border-radius: var(--eui-radius);
  background: transparent;
  color: var(--eui-icon);
  cursor: pointer;
}
.points__remove:hover:not(:disabled) {
  background: var(--eui-hover);
}
.points__remove:disabled {
  opacity: 0.38;
  cursor: default;
}
.points__remove:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.points__number {
  white-space: nowrap;
}
</style>

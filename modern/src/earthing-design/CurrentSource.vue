<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Where the earth currents of a layout come from: typed values, or one
     earth fault of the last analysis. -->
<template>
  <div class="source">
    <select
      class="eui-input eui-input--block"
      aria-label="Earth currents from"
      data-testid="current-source"
      :value="layout.fault?.node ?? ''"
      :disabled="!design.editable"
      @change="design.setCurrentSource(($event.target as HTMLSelectElement).value)"
    >
      <option value="">{{ entered }}</option>
      <!-- The fault that was chosen, also when the present results do not have it -->
      <option v-if="layout.fault && !listed" :value="layout.fault.node">Fault at {{ layout.fault.name }}</option>
      <option v-for="item in design.faults?.faults ?? []" :key="item.node" :value="item.node">
        Fault at {{ item.name }} ({{ short(highest(item)) }} {{ item.voltages ? "V" : "A" }}, {{ item.duration }})
      </option>
    </select>
    <p v-if="layout.fault && layout.fault.current !== true" class="source__note" role="note">
      {{
        layout.fault.current === null
          ? "From an earlier analysis. Run the analysis to check these currents."
          : "The present analysis has other currents or another duration for this fault."
      }}
      <button
        v-if="layout.fault.current === false && listed"
        type="button"
        class="source__link"
        :disabled="!design.editable"
        @click="design.setCurrentSource(layout.fault.node)"
      >
        Use them
      </button>
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { short } from "./plan";
import type { EarthFault, LayoutDetail } from "./types";
import type { EarthingDesign } from "./useEarthingDesign";

const props = defineProps<{
  design: EarthingDesign;
  layout: LayoutDetail;
  /** The table of the values is right below. */
  below?: boolean;
}>();
const listed = computed(() => props.design.faults?.faults.some((item) => item.node === props.layout.fault?.node));
const entered = computed(() => {
  const text = props.below ? "Typed values" : "Values typed in Properties";
  return props.design.faults?.faults.length ? text : `${text} (for faults, run the analysis)`;
});

/** Shown beside each fault: the highest earth potential rise, or the highest current before the calculation. */
function highest(fault: EarthFault): number {
  return Math.max(...Object.values(fault.voltages ?? fault.currents).map(Math.abs));
}
</script>

<style scoped>
.source__note {
  margin: var(--eui-space-1) 0 0;
  color: var(--eui-warning);
}
.source__link {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--eui-accent);
  font: inherit;
  text-decoration: underline;
  cursor: pointer;
}
</style>

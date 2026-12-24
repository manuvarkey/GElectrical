<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Earth currents of a layout: typed by the user, or those of one earth
     fault of the last analysis. -->
<template>
  <div class="currents" data-testid="earth-currents">
    <select
      v-if="design.faults?.faults.length || layout.fault"
      class="eui-input eui-input--block"
      aria-label="Earth currents from"
      data-testid="current-source"
      :value="layout.fault?.node ?? ''"
      :disabled="!design.editable"
      @change="design.setCurrentSource(($event.target as HTMLSelectElement).value)"
    >
      <option value="">Entered here</option>
      <!-- The fault that was chosen, also when the present results do not have it -->
      <option v-if="layout.fault && !listed" :value="layout.fault.node">Fault at {{ layout.fault.name }}</option>
      <option v-for="item in design.faults?.faults ?? []" :key="item.node" :value="item.node">
        Fault at {{ item.name }} ({{ short(highest(item)) }} {{ item.voltages ? "V" : "A" }})
      </option>
    </select>
    <p v-if="layout.fault && layout.fault.current !== true" class="currents__note" role="note">
      {{
        layout.fault.current === null
          ? "These currents are from an earlier analysis. Run the analysis to check them."
          : "The present analysis results have other currents for this fault. Choose the fault again to use them."
      }}
    </p>
    <table class="eui-table currents__table" aria-label="Earth currents">
      <thead>
        <tr>
          <th scope="col">Earth network</th>
          <th
            scope="col"
            data-tooltip="Current that flows from the earth network into the soil. A negative value flows back into it."
          >
            Current into the soil (A)
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="item in layout.networks" :key="item.uid">
          <th scope="row">{{ item.name }}</th>
          <td v-if="layout.fault" class="eui-numeric">{{ short(layout.currents[item.uid] ?? 0) }}</td>
          <td v-else>
            <input
              class="eui-input eui-input--block"
              type="number"
              step="any"
              :value="layout.currents[item.uid] ?? 0"
              :aria-label="`Earth current of ${item.name} in ampere`"
              @change="change(item.uid, $event)"
            />
          </td>
        </tr>
        <tr v-if="!layout.networks.length">
          <td colspan="2" class="eui-hint">No earth network in this layout</td>
        </tr>
      </tbody>
    </table>
    <p v-if="layout.fault" class="eui-hint">
      Earth fault at {{ layout.fault.name }}, {{ short(layout.fault.i_k1_ka) }} kA. The currents are magnitudes; the
      calculation uses their angles too.
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { short } from "./plan";
import type { EarthFault, LayoutDetail } from "./types";
import type { EarthingDesign } from "./useEarthingDesign";

const props = defineProps<{ design: EarthingDesign; layout: LayoutDetail }>();
const listed = computed(() => props.design.faults?.faults.some((item) => item.node === props.layout.fault?.node));

/** Shown beside each fault: the highest earth potential rise, or the highest current before the calculation. */
function highest(fault: EarthFault): number {
  return Math.max(...Object.values(fault.voltages ?? fault.currents));
}

function change(uid: string, event: Event) {
  const input = event.target as HTMLInputElement;
  if (Number.isNaN(input.valueAsNumber)) input.value = String(props.layout.currents[uid] ?? 0);
  else void props.design.setCurrent(uid, input.valueAsNumber);
}
</script>

<style scoped>
.currents p {
  margin: var(--eui-space-2) 0 0;
}
.currents__note {
  color: var(--eui-warning);
}
.currents__table {
  width: 100%;
  margin-top: var(--eui-space-1);
}
.currents__table th[scope="row"] {
  font-weight: 400;
  text-align: left;
}
.currents__table td,
.currents__table th {
  vertical-align: middle;
}
.currents__table input {
  text-align: right;
}
</style>

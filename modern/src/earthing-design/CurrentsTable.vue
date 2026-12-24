<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Earth currents of a layout: typed by the user, or those of one earth
     fault of the last analysis. -->
<template>
  <div class="currents" data-testid="earth-currents">
    <CurrentSource :design="design" :layout="layout" below />
    <table class="eui-table currents__table" aria-label="Earth currents">
      <thead>
        <tr>
          <th scope="col">Earth network</th>
          <th
            scope="col"
            data-tooltip="Current that flows from the earth network into the soil. A negative value flows back into it. The calculation uses the angles of the currents too."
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
      Earth fault at {{ layout.fault.name }}, {{ short(layout.fault.i_k1_ka) }} kA
    </p>
    <p class="eui-hint" data-testid="fault-duration">
      Fault duration for the limits: {{ layout.duration.text }}
      <template v-if="layout.fault"><br />{{ layout.duration.basis }}</template>
    </p>
  </div>
</template>

<script setup lang="ts">
import CurrentSource from "./CurrentSource.vue";
import { short } from "./plan";
import type { LayoutDetail } from "./types";
import type { EarthingDesign } from "./useEarthingDesign";

const props = defineProps<{ design: EarthingDesign; layout: LayoutDetail }>();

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

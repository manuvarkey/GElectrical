<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- The earth networks of a layout with their resistance, current and voltage. -->
<template>
  <table class="eui-table networks" data-testid="design-resistances">
    <thead>
      <tr>
        <th scope="col">Network</th>
        <th scope="col" class="eui-numeric" data-tooltip="Resistance of the earth network to remote earth.">RE (Ω)</th>
        <th
          scope="col"
          class="eui-numeric"
          data-tooltip="Current from the earth network into the soil. A negative value flows back into it."
        >
          IE (A)
        </th>
        <th
          scope="col"
          class="eui-numeric"
          data-tooltip="Size of the voltage of the earth network to remote earth with these earth currents, without a sign."
        >
          UE (V)
        </th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="(uid, index) in result.networks" :key="uid">
        <th scope="row">
          <span class="networks__dot" :style="{ background: networkColor(layout, uid) }" />{{ name(uid) }}
        </th>
        <td class="eui-numeric">{{ short(result.r[index]![index]) }}</td>
        <td class="eui-numeric">{{ short(layout.currents[uid] ?? 0) }}</td>
        <td class="eui-numeric">{{ short(result.voltages?.[uid]) }}</td>
      </tr>
    </tbody>
  </table>
</template>

<script setup lang="ts">
import { networkColor, short } from "../plan";
import type { LayoutDetail, LayoutResult } from "../types";

const props = defineProps<{ layout: LayoutDetail; result: LayoutResult }>();

function name(uid: string): string {
  return props.layout.networks.find((item) => item.uid === uid)?.name ?? "";
}
</script>

<style scoped>
.networks {
  width: 100%;
  font-variant-numeric: tabular-nums;
}
.networks th[scope="row"] {
  font-weight: 400;
  text-align: left;
}
.networks__dot {
  display: inline-block;
  width: 10px;
  height: 10px;
  margin-right: var(--eui-space-1);
  border-radius: 50%;
}
</style>

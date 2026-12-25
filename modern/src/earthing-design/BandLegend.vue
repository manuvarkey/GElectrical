<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Colours of the values that are shown, the highest first. -->
<template>
  <ul class="legend" :aria-label="label">
    <li v-for="band in [...bands].reverse()" :key="band.from">
      <span class="legend__swatch" :style="{ background: band.color }" />
      {{ rounded(band.from) }} – {{ rounded(band.to) }} {{ unit }}
    </li>
  </ul>
</template>

<script setup lang="ts">
import type { ColoredBand } from "./mapPicture";
import { rounded } from "./plan";

defineProps<{ bands: readonly ColoredBand[]; unit: string; label: string }>();
</script>

<style scoped>
.legend {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 var(--eui-space-2);
  margin: var(--eui-space-2) 0 0;
  padding: 0;
  list-style: none;
}
.legend li {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  white-space: nowrap;
}
.legend__swatch {
  flex: none;
  width: 18px;
  height: 12px;
  border: var(--eui-border-width) solid var(--eui-border);
}
</style>

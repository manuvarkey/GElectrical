<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Badges over the plan and the 3D view: symbols of the outlines, names, the
     highest voltage and the values of the contour lines, in the drawing font. -->
<template>
  <div class="badges" aria-hidden="true">
    <span
      v-for="item in items"
      :key="item.key"
      class="badge"
      :class="[`badge--${item.look ?? 'name'}`, { 'badge--centre': item.centre }]"
      :style="{ left: `${item.x}px`, top: `${item.y}px`, '--badge-color': item.color }"
      :data-badge="item.key"
    >
      <OutlineSymbol v-if="item.symbol" :symbol="item.symbol" :size="15" />
      <span v-if="item.text">{{ item.text }}</span>
    </span>
  </div>
</template>

<script setup lang="ts">
import OutlineSymbol from "./OutlineSymbol.vue";
import type { ViewBadge } from "./badges";

defineProps<{ items: ViewBadge[] }>();
</script>

<style scoped>
.badges {
  position: absolute;
  inset: 0;
  overflow: hidden;
  pointer-events: none;
}
.badge {
  position: absolute;
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 1px 4px;
  border: 1px solid var(--badge-color, var(--eui-text));
  border-radius: 3px;
  background: var(--eui-schematic-background);
  color: var(--eui-text);
  font-family: var(--gel-drawing-font, osifont), osifont, var(--eui-font-sans, sans-serif);
  font-size: 12px;
  line-height: 15px;
  white-space: nowrap;
}
.badge--symbol {
  padding: 1px;
}
.badge--symbol svg {
  color: var(--badge-color);
}
.badge--network {
  font-weight: 700;
  /* The name stands above its electrode */
  transform: translateY(-100%);
}
.badge--highest {
  border-width: 2px;
  font-weight: 700;
  transform: translate(8px, calc(-100% - 6px));
}
.badge--value {
  padding: 0 2px;
  border: 0;
  background: color-mix(in srgb, var(--eui-schematic-background) 82%, transparent);
  font-size: 11px;
  line-height: 12px;
}
.badge--centre {
  transform: translate(-50%, -50%);
}
</style>

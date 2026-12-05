<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- A sheet of paper in its proportions (report settings: paper size and
     page orientation), with a heading and text lines. -->
<template>
  <svg class="paper" viewBox="0 0 120 52" role="presentation">
    <g :transform="`translate(${(120 - size.w) / 2} ${(52 - size.h) / 2})`">
      <rect :width="size.w" :height="size.h" rx="1.5" class="paper__sheet" />
      <rect x="3" y="3" :width="size.w * 0.55" height="2.4" rx="1" class="paper__accent" />
      <rect
        v-for="line in lines"
        :key="line"
        x="3"
        :y="8 + line * 4"
        :width="size.w - 6"
        height="1.4"
        rx="0.7"
        class="paper__line"
      />
    </g>
  </svg>
</template>

<script setup lang="ts">
import { computed } from "vue";

const props = withDefaults(defineProps<{ paper?: string; landscape?: boolean; small?: boolean }>(), {
  paper: "A4",
  landscape: false,
  small: false,
});

/** Width / height of the portrait sheet. */
const RATIOS: Record<string, number> = { A4: 210 / 297, A3: 297 / 420, Letter: 8.5 / 11 };

const size = computed(() => {
  const ratio = RATIOS[props.paper] ?? RATIOS.A4!;
  // A3 drawn larger than A4 and Letter, at the same proportions
  const height = props.small ? 40 : props.paper === "A3" ? 46 : 38;
  const portrait = { w: height * ratio, h: height };
  return props.landscape ? { w: portrait.h * 1.15, h: portrait.w * 1.15 } : portrait;
});
const lines = computed(() => Array.from({ length: Math.max(1, Math.floor((size.value.h - 10) / 4)) }, (_, i) => i));
</script>

<style scoped>
.paper {
  display: block;
  width: 100%;
  height: 100%;
}
.paper__sheet {
  fill: var(--eui-raised);
  stroke: var(--eui-border);
  stroke-width: 0.8;
}
.paper__accent {
  fill: var(--eui-accent);
}
.paper__line {
  fill: var(--eui-border);
}
</style>

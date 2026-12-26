<!-- SPDX-License-Identifier: MIT -->
<!-- Internal: point picker read-out next to the pointer (usePicker). The
     markup comes from seriesReadout / logLogReadout, which escape all text.
     Pointer-only (the axis labels of the crosshair show the same position). -->
<template>
  <!-- eslint-disable-next-line vue/no-v-html -->
  <div v-if="state" class="eui-chart-readout" :style="style" aria-hidden="true" v-html="state.html"></div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import type { EuiPickState } from "./usePicker";

const props = defineProps<{ state: EuiPickState | null }>();

const OFFSET = 14;
const style = computed(() => {
  const s = props.state;
  if (!s) return {};
  return {
    left: `${s.x + (s.flipX ? -OFFSET : OFFSET)}px`,
    top: `${s.y + (s.flipY ? -OFFSET : OFFSET)}px`,
    transform: `translate(${s.flipX ? "-100%" : "0"}, ${s.flipY ? "-100%" : "0"})`,
  };
});
</script>

<style>
.eui-chart-readout {
  position: absolute;
  z-index: 2;
  /* As wide as its text, not as the room beside the pointer; longer text wraps */
  inline-size: max-content;
  max-inline-size: min(360px, 80%);
  padding: var(--eui-space-2) var(--eui-space-3);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-raised);
  box-shadow: var(--eui-shadow);
  color: var(--eui-text);
  font-size: var(--eui-font-size-small);
  line-height: 1.45;
  pointer-events: none;
  overflow-wrap: break-word;
}
.eui-chart-readout__head {
  margin-bottom: var(--eui-space-1);
  color: var(--eui-text-muted);
}
.eui-chart-readout__head strong {
  color: var(--eui-text);
  font-weight: 600;
}
.eui-chart-readout__line {
  display: flex;
  align-items: baseline;
  gap: var(--eui-space-2);
}
.eui-chart-readout__mark {
  flex-shrink: 0;
  width: 8px;
  height: 8px;
  border-radius: 50%;
}
/* The name keeps its width, so that a long value cannot push it out. */
.eui-chart-readout__name {
  flex-shrink: 0;
  max-inline-size: 60%;
}
.eui-chart-readout__value {
  min-inline-size: 0;
  margin-inline-start: auto;
  padding-inline-start: var(--eui-space-4);
  text-align: end;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
</style>

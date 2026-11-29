<!-- SPDX-License-Identifier: MIT -->
<!-- Internal: zoom and export buttons shared by the chart components. -->
<template>
  <div class="eui-chart-toolbar" role="toolbar" :aria-label="label">
    <button
      type="button"
      class="eui-chart-toolbar__button"
      aria-label="Zoom in"
      title="Zoom in (+)"
      @click="emit('zoom', 0.8)"
    >
      <EuiIcon name="zoom-in" :size="16" />
    </button>
    <button
      type="button"
      class="eui-chart-toolbar__button"
      aria-label="Zoom out"
      title="Zoom out (−)"
      @click="emit('zoom', 1.25)"
    >
      <EuiIcon name="zoom-out" :size="16" />
    </button>
    <button
      type="button"
      class="eui-chart-toolbar__button"
      aria-label="Reset zoom"
      title="Reset zoom (0)"
      @click="emit('reset')"
    >
      <EuiIcon name="refresh" :size="16" />
    </button>
    <button
      v-if="exportable"
      type="button"
      class="eui-chart-toolbar__button"
      aria-label="Export SVG"
      title="Export SVG"
      @click="emit('export')"
    >
      <EuiIcon name="export" :size="16" />
    </button>
    <slot />
  </div>
</template>

<script setup lang="ts">
import EuiIcon from "../icons/EuiIcon.vue";

defineProps<{ label: string; exportable?: boolean }>();
const emit = defineEmits<{ zoom: [factor: number]; reset: []; export: [] }>();
</script>

<style scoped>
.eui-chart-toolbar {
  display: flex;
  gap: var(--eui-space-1);
  align-items: center;
}

.eui-chart-toolbar__button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: var(--eui-control-height);
  height: var(--eui-control-height);
  padding: 0;
  border: var(--eui-border-width) solid transparent;
  border-radius: var(--eui-radius);
  background: transparent;
  color: var(--eui-icon);
  cursor: pointer;
}

.eui-chart-toolbar__button:hover {
  background: var(--eui-hover);
  border-color: var(--eui-border-soft);
}

.eui-chart-toolbar__button:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: 1px;
}
</style>

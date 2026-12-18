<!-- SPDX-License-Identifier: MIT -->
<!-- Internal: zoom, legend and export buttons shared by the chart components. -->
<template>
  <div class="eui-chart-toolbar" role="toolbar" :aria-label="label">
    <button
      type="button"
      class="eui-chart-toolbar__button"
      aria-label="Zoom in"
      data-tooltip="Zoom in (+, Ctrl with the mouse wheel)"
      @click="emit('zoom', 0.8)"
    >
      <EuiIcon name="zoom-in" :size="16" />
    </button>
    <button
      type="button"
      class="eui-chart-toolbar__button"
      aria-label="Zoom out"
      data-tooltip="Zoom out (−, Ctrl with the mouse wheel)"
      @click="emit('zoom', 1.25)"
    >
      <EuiIcon name="zoom-out" :size="16" />
    </button>
    <button
      v-if="boxZoom !== undefined"
      type="button"
      class="eui-chart-toolbar__button"
      aria-label="Box zoom"
      :aria-pressed="boxZoom"
      data-tooltip="Box zoom: drag a rectangle to zoom to it (or Shift and drag)"
      @click="emit('box-zoom', !boxZoom)"
    >
      <EuiIcon name="zoom-box" :size="16" />
    </button>
    <button
      type="button"
      class="eui-chart-toolbar__button"
      aria-label="Reset zoom"
      data-tooltip="Reset zoom (0)"
      @click="emit('reset')"
    >
      <EuiIcon name="refresh" :size="16" />
    </button>
    <button
      v-if="legend !== undefined"
      type="button"
      class="eui-chart-toolbar__button"
      aria-label="Legend"
      :aria-pressed="legend"
      data-tooltip="Show or hide the legend"
      @click="emit('legend', !legend)"
    >
      <EuiIcon name="rows" :size="16" />
    </button>
    <button
      v-if="exportable"
      type="button"
      class="eui-chart-toolbar__button"
      :aria-label="exportLabel"
      :data-tooltip="exportLabel"
      data-chart-export
      @click="emit('export')"
    >
      <EuiIcon name="export" :size="16" />
    </button>
    <slot />
  </div>
</template>

<script setup lang="ts">
import EuiIcon from "../icons/EuiIcon.vue";

withDefaults(
  defineProps<{
    label: string;
    exportable?: boolean;
    exportLabel?: string;
    /** Legend toggle state; no toggle when undefined. */
    legend?: boolean;
    /** Box zoom tool state; no button when undefined. */
    boxZoom?: boolean;
  }>(),
  { exportable: false, exportLabel: "Export SVG", legend: undefined, boxZoom: undefined },
);
const emit = defineEmits<{
  zoom: [factor: number];
  reset: [];
  export: [];
  legend: [show: boolean];
  "box-zoom": [on: boolean];
}>();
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

.eui-chart-toolbar__button[aria-pressed="true"] {
  background: var(--eui-pressed-fill);
  color: var(--eui-pressed-text);
}

.eui-chart-toolbar__button:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: 1px;
}
</style>

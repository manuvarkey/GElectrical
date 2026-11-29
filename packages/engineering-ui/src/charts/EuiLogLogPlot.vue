<!-- SPDX-License-Identifier: MIT -->
<!-- Log-log plot (time-current coordination): hatched bands, curves, markers. -->
<template>
  <div ref="root" class="eui-loglog">
    <div class="eui-loglog__bar">
      <span class="eui-loglog__status" aria-hidden="true">{{ statusText }}</span>
      <ChartToolbar
        :label="`${chartLabel} tools`"
        :exportable="exportable"
        @zoom="zoom"
        @reset="reset"
        @export="exportSvg"
      />
    </div>
    <div
      class="eui-loglog__plot"
      tabindex="0"
      role="group"
      :aria-label="chartLabel"
      :aria-describedby="hintId"
      @keydown="onKeydown"
    >
      <EuiChart
        ref="chartRef"
        :option="option"
        :label="chartLabel"
        :renderer="renderer"
        @ready="onReady"
        @click="onClick"
      />
    </div>
    <p :id="hintId" class="eui-visually-hidden">
      Plus and minus zoom, arrow keys pan, 0 resets the zoom. Right and left square brackets select the next or previous
      band or curve; Escape clears the selection.
    </p>
    <p class="eui-visually-hidden" aria-live="polite">{{ statusText }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef, useId } from "vue";
import ChartToolbar from "./ChartToolbar.vue";
import EuiChart from "./EuiChart.vue";
import type { ECharts, EuiChartRenderer } from "./echarts";
import type { EuiChartClick } from "./EuiChart.vue";
import { buildLogLogOption } from "./logLogOption";
import { useChartTheme } from "./useChartTheme";
import { handleZoomKey, resetZoom, zoomBy } from "./zoom";
import type { EuiLogLogData } from "./types";

export interface EuiLogLogPlotProps {
  data: EuiLogLogData;
  /** Id of the selected band or curve (v-model:selected). */
  selected?: string | null;
  /** Accessible name; defaults to the title. */
  label?: string;
  renderer?: EuiChartRenderer;
  minorGrid?: boolean;
  hatch?: boolean;
  legend?: boolean;
  exportable?: boolean;
}

const props = withDefaults(defineProps<EuiLogLogPlotProps>(), {
  selected: null,
  label: "",
  renderer: "canvas",
  minorGrid: true,
  hatch: true,
  legend: true,
  exportable: true,
});
const emit = defineEmits<{
  "update:selected": [id: string | null];
  select: [id: string | null];
  /** SVG document of the plot (the host saves it). */
  export: [svg: string];
}>();

const root = ref<HTMLElement | null>(null);
const chartRef = ref<InstanceType<typeof EuiChart> | null>(null);
const chart = shallowRef<ECharts | null>(null);
const theme = useChartTheme(root);
const hintId = `eui-loglog-hint-${useId()}`;

const chartLabel = computed(() => props.label || props.data.title || "Log-log plot");
const selectable = computed(() => [...props.data.bands, ...props.data.series]);
const option = computed(() =>
  buildLogLogOption(props.data, theme.value, {
    selected: props.selected,
    minorGrid: props.minorGrid,
    hatch: props.hatch,
    legend: props.legend,
  }),
);
const statusText = computed(() => {
  const item = selectable.value.find((entry) => entry.id === props.selected);
  return item ? `Selected: ${item.label}` : "";
});

function select(id: string | null) {
  emit("update:selected", id);
  emit("select", id);
}

function onReady(instance: ECharts) {
  chart.value = instance;
}

function onClick(event: EuiChartClick) {
  if (event.componentType !== "series" || !event.seriesId) return;
  if (selectable.value.some((item) => item.id === event.seriesId)) select(event.seriesId);
}

function cycle(direction: 1 | -1) {
  const items = selectable.value;
  if (!items.length) return;
  const index = items.findIndex((item) => item.id === props.selected);
  const next = index < 0 ? (direction > 0 ? 0 : items.length - 1) : (index + direction + items.length) % items.length;
  select(items[next]!.id);
}

function onKeydown(event: KeyboardEvent) {
  let used = false;
  if (event.key === "]") {
    cycle(1);
    used = true;
  } else if (event.key === "[") {
    cycle(-1);
    used = true;
  } else if (event.key === "Escape" && props.selected) {
    select(null);
    used = true;
  } else if (chart.value) {
    used = handleZoomKey(chart.value, event);
  }
  if (used) event.preventDefault();
}

function zoom(factor: number) {
  if (chart.value) zoomBy(chart.value, factor);
}

function reset() {
  if (chart.value) resetZoom(chart.value);
}

function exportSvg() {
  const svg = chartRef.value?.exportSvg();
  if (svg) emit("export", svg);
}

defineExpose({ chart, exportSvg: () => chartRef.value?.exportSvg() ?? "" });
</script>

<style scoped>
.eui-loglog {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  min-height: 240px;
  color: var(--eui-text);
  background: var(--eui-workspace);
}

.eui-loglog__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--eui-space-4);
  padding: var(--eui-space-1) var(--eui-space-2);
  min-height: var(--eui-control-height);
}

.eui-loglog__status {
  overflow: hidden;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
  white-space: nowrap;
  text-overflow: ellipsis;
}

.eui-loglog__plot {
  flex: 1;
  min-height: 0;
  border-radius: var(--eui-radius);
}

.eui-loglog__plot:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: -2px;
}
</style>

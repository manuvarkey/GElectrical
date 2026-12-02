<!-- SPDX-License-Identifier: MIT -->
<!-- Result time series (line or step), with sampling for large series. -->
<template>
  <div ref="root" class="eui-series-chart" :class="{ 'eui-series-chart--compact': compact }">
    <div v-if="!compact" class="eui-series-chart__bar">
      <ChartToolbar
        :label="`${chartLabel} tools`"
        :exportable="exportable"
        @zoom="zoom"
        @reset="reset"
        @export="exportSvg"
      />
    </div>
    <div
      class="eui-series-chart__plot"
      tabindex="0"
      role="group"
      :aria-label="chartLabel"
      :aria-describedby="compact ? undefined : hintId"
      @keydown="onKeydown"
      @wheel="onWheel"
    >
      <EuiChart ref="chartRef" :option="option" :label="chartLabel" :renderer="renderer" @ready="onReady" />
    </div>
    <p v-if="!compact" :id="hintId" class="eui-visually-hidden">
      Ctrl with the mouse wheel zooms, Shift with the wheel scrolls. Plus and minus zoom, left and right arrows pan, 0
      resets the zoom.
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef, useId } from "vue";
import ChartToolbar from "./ChartToolbar.vue";
import EuiChart from "./EuiChart.vue";
import type { ECharts, EuiChartRenderer } from "./echarts";
import { buildSeriesOption } from "./linearOption";
import { useChartTheme } from "./useChartTheme";
import { handleZoomKey, resetZoom, wheelNavigate, zoomBy } from "./zoom";
import type { EuiAxisSpec, EuiSeries } from "./types";

export interface EuiSeriesChartProps {
  series: EuiSeries[];
  x: EuiAxisSpec;
  y: EuiAxisSpec;
  title?: string;
  label?: string;
  step?: boolean;
  renderer?: EuiChartRenderer;
  exportable?: boolean;
  /** Small inline chart without toolbar, title, legend or zoom; the host offers a larger view. */
  compact?: boolean;
  /** Points per series above which LTTB sampling and progressive rendering start. */
  largeThreshold?: number;
}

const props = withDefaults(defineProps<EuiSeriesChartProps>(), {
  title: "",
  label: "",
  step: false,
  renderer: "canvas",
  exportable: true,
  compact: false,
  largeThreshold: 2000,
});
const emit = defineEmits<{ export: [svg: string] }>();

const root = ref<HTMLElement | null>(null);
const chartRef = ref<InstanceType<typeof EuiChart> | null>(null);
const chart = shallowRef<ECharts | null>(null);
const theme = useChartTheme(root);
const hintId = `eui-series-hint-${useId()}`;
const chartLabel = computed(() => props.label || props.title || "Series chart");
const option = computed(() =>
  buildSeriesOption(props.series, theme.value, {
    title: props.title || undefined,
    x: props.x,
    y: props.y,
    step: props.step,
    zoom: !props.compact,
    compact: props.compact,
    largeThreshold: props.largeThreshold,
  }),
);

function onReady(instance: ECharts) {
  chart.value = instance;
}

function onKeydown(event: KeyboardEvent) {
  if (chart.value && !props.compact && handleZoomKey(chart.value, event, ["x"])) event.preventDefault();
}

function onWheel(event: WheelEvent) {
  if (!chart.value || props.compact) return;
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
  if (wheelNavigate(chart.value, event, event.clientX - box.left, event.clientY - box.top, ["x"]))
    event.preventDefault();
}

function zoom(factor: number) {
  if (chart.value) zoomBy(chart.value, factor, ["x"]);
}

function reset() {
  if (chart.value) resetZoom(chart.value);
}

function exportSvg() {
  const svg = chartRef.value?.exportSvg();
  if (svg) emit("export", svg);
}

defineExpose({ chart });
</script>

<style scoped>
.eui-series-chart {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  min-height: 200px;
  color: var(--eui-text);
  background: var(--eui-workspace);
}

.eui-series-chart--compact {
  min-height: 0;
}

.eui-series-chart__bar {
  display: flex;
  justify-content: flex-end;
  padding: var(--eui-space-1) var(--eui-space-2);
}

.eui-series-chart__plot {
  flex: 1;
  min-height: 0;
  border-radius: var(--eui-radius);
}

.eui-series-chart__plot:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: -2px;
}
</style>

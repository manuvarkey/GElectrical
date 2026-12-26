<!-- SPDX-License-Identifier: MIT -->
<!-- Result time series (line or step), with sampling for large series. -->
<template>
  <div ref="root" class="eui-series-chart" :class="{ 'eui-series-chart--compact': compact }">
    <div v-if="!compact" class="eui-series-chart__bar">
      <ChartToolbar
        :label="`${chartLabel} tools`"
        :exportable="exportable"
        :export-label="exportLabel"
        :legend="series.length ? showLegend : undefined"
        :box-zoom="boxZoom.active.value"
        @zoom="zoom"
        @box-zoom="boxZoom.toggle"
        @reset="reset"
        @legend="setLegend"
        @export="exportSvg"
      />
    </div>
    <div
      class="eui-series-chart__plot"
      tabindex="0"
      role="group"
      :aria-label="chartLabel"
      :aria-describedby="hintId"
      :class="{ 'eui-series-chart__plot--box': boxZoom.active.value }"
      @keydown="onKeydown"
      @wheel.capture="onWheel"
      @pointerdown.capture="boxZoom.onPointerDown"
      @mousedown.capture="boxZoom.onMouseDown"
    >
      <EuiChart ref="chartRef" :option="option" :label="chartLabel" :renderer="renderer" @ready="onReady" />
      <ChartReadout :state="picker ? pick : null" />
      <div
        v-if="boxZoom.box.value"
        class="eui-series-chart__box"
        aria-hidden="true"
        :style="{
          left: `${boxZoom.box.value.left}px`,
          top: `${boxZoom.box.value.top}px`,
          width: `${boxZoom.box.value.width}px`,
          height: `${boxZoom.box.value.height}px`,
        }"
      />
    </div>
    <p :id="hintId" class="eui-visually-hidden">
      {{
        compact
          ? "Ctrl with the mouse wheel zooms, dragging pans."
          : "Ctrl with the mouse wheel zooms, Shift with the wheel scrolls, dragging pans, Shift and drag (or the box zoom tool) zooms to a rectangle. Plus and minus zoom, left and right arrows pan, 0 resets the zoom."
      }}
      Drag the legend to move it. The pointer shows its position on both axes and the value of each series.
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef, useId } from "vue";
import ChartReadout from "./ChartReadout.vue";
import ChartToolbar from "./ChartToolbar.vue";
import EuiChart from "./EuiChart.vue";
import { renderSvg, type ECharts, type EuiChartRenderer } from "./echarts";
import { buildSeriesOption, seriesReadout } from "./linearOption";
import { exportChartTheme } from "./theme";
import { useChartTheme } from "./useChartTheme";
import { useLegendDrag } from "./useLegendDrag";
import { useBoxZoom } from "./useBoxZoom";
import { onLegendToggle, withHidden } from "./useLegendToggle";
import { usePicker } from "./usePicker";
import { handleZoomKey, resetZoom, wheelNavigate, zoomBy } from "./zoom";
import type { EuiAxisSpec, EuiSeries, EuiXMark, EuiXSpan } from "./types";

export interface EuiSeriesChartProps {
  series: EuiSeries[];
  x: EuiAxisSpec;
  y: EuiAxisSpec;
  /** Title of the chart (also of the exported document). */
  title?: string;
  /** Draws the title above the plot; off when the host shows it already. */
  showTitle?: boolean;
  label?: string;
  step?: boolean;
  renderer?: EuiChartRenderer;
  exportable?: boolean;
  /** Name of the export button. */
  exportLabel?: string;
  /** Legend inside the plot (initial state of the legend toggle). */
  legend?: boolean;
  /** Crosshair with the pointer position and the series values at the pointer. */
  picker?: boolean;
  /** Small inline chart without toolbar, title or legend; Ctrl with the wheel zooms. The host offers a larger view. */
  compact?: boolean;
  /** Points per series above which LTTB sampling and progressive rendering start. */
  largeThreshold?: number;
  /** Markers at the data points of short series. */
  symbols?: boolean;
  /** Vertical lines at places of x, named in the read-out. */
  marks?: EuiXMark[];
  /** Shaded ranges of x with their names. */
  spans?: EuiXSpan[];
}

const props = withDefaults(defineProps<EuiSeriesChartProps>(), {
  title: "",
  showTitle: true,
  label: "",
  step: false,
  renderer: "canvas",
  exportable: true,
  exportLabel: "Export SVG",
  legend: true,
  picker: true,
  compact: false,
  largeThreshold: 2000,
  symbols: true,
  marks: () => [],
  spans: () => [],
});
/** Ids of series that are not drawn (v-model:hidden); a click on a legend entry changes it. */
const hidden = defineModel<string[]>("hidden", { default: () => [] });
const emit = defineEmits<{
  /** SVG document of the chart in the light theme with title and legend (the host saves it). */
  export: [svg: string];
}>();

const root = ref<HTMLElement | null>(null);
const chartRef = ref<InstanceType<typeof EuiChart> | null>(null);
const chart = shallowRef<ECharts | null>(null);
const theme = useChartTheme(root);
const hintId = `eui-series-hint-${useId()}`;
const showLegend = ref(props.legend);
const legendDrag = useLegendDrag();
const boxZoom = useBoxZoom(chart, ["x"]);
/** Hiding the legend returns it to the top right when shown again. */
function setLegend(show: boolean) {
  showLegend.value = show;
  if (!show) legendDrag.reset();
}
const chartLabel = computed(() => props.label || props.title || "Series chart");
const option = computed(() =>
  buildSeriesOption(props.series, theme.value, {
    title: props.showTitle ? props.title || undefined : undefined,
    x: props.x,
    y: props.y,
    step: props.step,
    zoom: true,
    compact: props.compact,
    legend: !props.compact && showLegend.value,
    legendPosition: legendDrag.position.value,
    picker: props.picker,
    hidden: hidden.value,
    largeThreshold: props.largeThreshold,
    symbols: props.symbols,
    marks: props.marks,
    spans: props.spans,
  }),
);

const { pick, attach } = usePicker(
  (x) =>
    seriesReadout(
      props.series,
      theme.value,
      { x: props.x, y: props.y, step: props.step, hidden: hidden.value, marks: props.marks, spans: props.spans },
      x,
    ),
  () => props.picker,
);

function onReady(instance: ECharts) {
  chart.value = instance;
  attach(instance);
  legendDrag.attach(instance);
  onLegendToggle(instance, (name, shown) => {
    const ids = props.series.filter((item) => item.label === name).map((item) => item.id);
    hidden.value = withHidden(hidden.value, ids, shown);
  });
}

function onKeydown(event: KeyboardEvent) {
  if (chart.value && !props.compact && handleZoomKey(chart.value, event, ["x"])) event.preventDefault();
}

/**
 * Wheel events are taken in the capture phase: the chart's renderer handles
 * Ctrl with the wheel as a trackpad pinch and stops the event, so it would
 * never reach a bubbling listener.
 */
function onWheel(event: WheelEvent) {
  if (!chart.value) return;
  // Compact charts only zoom (Ctrl with the wheel); the wheel scrolls the panel
  if (props.compact && !(event.ctrlKey || event.metaKey)) return;
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
  if (wheelNavigate(chart.value, event, event.clientX - box.left, event.clientY - box.top, ["x"])) {
    event.preventDefault();
    event.stopPropagation();
  }
}

function zoom(factor: number) {
  if (chart.value) zoomBy(chart.value, factor, ["x"]);
}

function reset() {
  if (chart.value) resetZoom(chart.value);
}

/** SVG document for export: light theme, title, legend as shown, full range. */
function exportDocument(width?: number, height?: number): string {
  const exportTheme = exportChartTheme(theme.value);
  const box = root.value?.getBoundingClientRect();
  const w = width ?? Math.max(640, Math.round(box?.width ?? 0));
  const h = height ?? Math.max(400, Math.round((box?.height ?? 0) - 36));
  const exported = buildSeriesOption(props.series, exportTheme, {
    width: w,
    title: props.title || undefined,
    x: props.x,
    y: props.y,
    step: props.step,
    zoom: false,
    legend: showLegend.value,
    legendPosition: legendDrag.position.value,
    picker: false,
    hidden: hidden.value,
    largeThreshold: props.largeThreshold,
    symbols: props.symbols,
    marks: props.marks,
    spans: props.spans,
  });
  return renderSvg({ ...exported, backgroundColor: exportTheme.background }, w, h);
}

function exportSvg() {
  emit("export", exportDocument());
}

defineExpose({ chart, exportDocument });
</script>

<style scoped>
.eui-series-chart {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  min-width: 0;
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

.eui-series-chart__plot--box {
  cursor: crosshair;
}
.eui-series-chart__box {
  position: absolute;
  border: var(--eui-border-width) dashed var(--eui-accent);
  background: color-mix(in srgb, var(--eui-accent) 12%, transparent);
  pointer-events: none;
}
.eui-series-chart__plot {
  position: relative;
  flex: 1;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  border-radius: var(--eui-radius);
}

.eui-series-chart__plot:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: -2px;
}
</style>

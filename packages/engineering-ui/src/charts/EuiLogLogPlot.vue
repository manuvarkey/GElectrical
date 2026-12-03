<!-- SPDX-License-Identifier: MIT -->
<!-- Log-log plot (time-current coordination): hatched bands, curves, markers. -->
<template>
  <div ref="root" class="eui-loglog" :class="{ 'eui-loglog--compact': compact }">
    <div v-if="!compact" class="eui-loglog__bar">
      <span class="eui-loglog__status" aria-hidden="true">{{ statusText }}</span>
      <ChartToolbar
        :label="`${chartLabel} tools`"
        :exportable="exportable"
        :export-label="exportLabel"
        :legend="legendCount ? showLegend : undefined"
        @zoom="zoom"
        @reset="reset"
        @legend="showLegend = $event"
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
      @wheel="onWheel"
    >
      <EuiChart
        ref="chartRef"
        :option="option"
        :label="chartLabel"
        :renderer="renderer"
        @ready="onReady"
        @click="onClick"
      />
      <ChartReadout :state="picker ? pick : null" />
    </div>
    <p :id="hintId" class="eui-visually-hidden">
      <template v-if="compact">Ctrl with the mouse wheel zooms, dragging pans.</template>
      <template v-else>
        Ctrl with the mouse wheel zooms, the wheel and Shift with the wheel scroll, dragging pans. Plus and minus zoom,
        arrow keys pan, 0 resets the zoom. Right and left square brackets select the next or previous band or curve;
        Escape clears the selection.
      </template>
      The pointer shows its position on both axes and the value of each curve and band at the pointer.
    </p>
    <p class="eui-visually-hidden" aria-live="polite">{{ statusText }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef, useId } from "vue";
import ChartReadout from "./ChartReadout.vue";
import ChartToolbar from "./ChartToolbar.vue";
import EuiChart from "./EuiChart.vue";
import { renderSvg, type ECharts, type EuiChartRenderer } from "./echarts";
import type { EuiChartClick } from "./EuiChart.vue";
import { buildLogLogOption, logLogReadout } from "./logLogOption";
import { exportChartTheme } from "./theme";
import { useChartTheme } from "./useChartTheme";
import { usePicker } from "./usePicker";
import { handleZoomKey, resetZoom, wheelNavigate, zoomBy } from "./zoom";
import type { EuiLogLogData } from "./types";

export interface EuiLogLogPlotProps {
  data: EuiLogLogData;
  /** Id of the selected band or curve (v-model:selected). */
  selected?: string | null;
  /** Accessible name; defaults to the title. */
  label?: string;
  /** Draws the data title above the plot; off when the host shows it already (export keeps it). */
  showTitle?: boolean;
  renderer?: EuiChartRenderer;
  minorGrid?: boolean;
  hatch?: boolean;
  /** Legend inside the plot (initial state of the legend toggle). */
  legend?: boolean;
  exportable?: boolean;
  /** Name of the export button. */
  exportLabel?: string;
  /** Crosshair with the pointer position and each curve's value at the pointer. */
  picker?: boolean;
  /**
   * Small inline plot without toolbar, title or legend; Ctrl with the wheel
   * zooms, the wheel scrolls the page. The host offers a larger view.
   */
  compact?: boolean;
}

const props = withDefaults(defineProps<EuiLogLogPlotProps>(), {
  selected: null,
  label: "",
  showTitle: true,
  renderer: "canvas",
  minorGrid: true,
  hatch: true,
  legend: true,
  exportable: true,
  exportLabel: "Export SVG",
  picker: true,
  compact: false,
});
const emit = defineEmits<{
  "update:selected": [id: string | null];
  select: [id: string | null];
  /** SVG document of the plot in the light theme with title and legend (the host saves it). */
  export: [svg: string];
}>();

const root = ref<HTMLElement | null>(null);
const chartRef = ref<InstanceType<typeof EuiChart> | null>(null);
const chart = shallowRef<ECharts | null>(null);
const theme = useChartTheme(root);
const hintId = `eui-loglog-hint-${useId()}`;

const showLegend = ref(props.legend);
const chartLabel = computed(() => props.label || props.data.title || "Log-log plot");
const selectable = computed(() => [...props.data.bands, ...props.data.series]);
const legendCount = computed(() => selectable.value.length + props.data.markers.length);
const option = computed(() =>
  buildLogLogOption(props.showTitle ? props.data : { ...props.data, title: undefined }, theme.value, {
    selected: props.selected,
    minorGrid: props.minorGrid,
    hatch: props.hatch,
    legend: showLegend.value && !props.compact,
    zoom: true,
    compact: props.compact,
    picker: props.picker,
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

const { pick, attach } = usePicker(
  (lx) => logLogReadout(props.data, theme.value, lx),
  () => props.picker,
);

function onReady(instance: ECharts) {
  chart.value = instance;
  attach(instance);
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
  } else if (chart.value && !props.compact) {
    used = handleZoomKey(chart.value, event);
  }
  if (used) event.preventDefault();
}

function onWheel(event: WheelEvent) {
  if (!chart.value) return;
  // Compact plots only zoom (Ctrl with the wheel); the wheel scrolls the panel
  if (props.compact && !(event.ctrlKey || event.metaKey)) return;
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
  if (wheelNavigate(chart.value, event, event.clientX - box.left, event.clientY - box.top)) event.preventDefault();
}

function zoom(factor: number) {
  if (chart.value) zoomBy(chart.value, factor);
}

function reset() {
  if (chart.value) resetZoom(chart.value);
}

/** SVG document for export: light theme, title, legend as shown, full range. */
function exportDocument(width?: number, height?: number): string {
  const exportTheme = exportChartTheme(theme.value);
  const box = root.value?.getBoundingClientRect();
  const w = width ?? Math.max(640, Math.round(box?.width ?? 0));
  const h = height ?? Math.max(480, Math.round((box?.height ?? 0) - 36));
  const exported = buildLogLogOption(props.data, exportTheme, {
    width: w,
    selected: null,
    minorGrid: props.minorGrid,
    hatch: props.hatch,
    legend: showLegend.value,
    zoom: false,
    picker: false,
  });
  return renderSvg({ ...exported, backgroundColor: exportTheme.background }, w, h);
}

function exportSvg() {
  emit("export", exportDocument());
}

defineExpose({ chart, exportDocument, exportSvg: () => exportDocument() });
</script>

<style scoped>
.eui-loglog {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 240px;
  color: var(--eui-text);
  background: var(--eui-workspace);
}

.eui-loglog--compact {
  min-height: 0;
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
  position: relative;
  flex: 1;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  border-radius: var(--eui-radius);
}

.eui-loglog__plot:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: -2px;
}
</style>

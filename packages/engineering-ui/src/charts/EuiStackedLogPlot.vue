<!-- SPDX-License-Identifier: MIT -->
<!-- Log-log panels above each other on one x axis, with one legend, zoom and
     crosshair, and rows of labelled intervals under them. -->
<template>
  <div ref="root" class="eui-stacked">
    <div class="eui-stacked__bar">
      <span class="eui-stacked__status" aria-hidden="true">{{ statusText }}</span>
      <ChartToolbar
        :label="`${chartLabel} tools`"
        :exportable="exportable"
        :export-label="exportLabel"
        :legend="data.groups.length ? showLegend : undefined"
        :box-zoom="boxZoom.active.value"
        @zoom="zoom"
        @box-zoom="boxZoom.toggle"
        @reset="reset"
        @legend="setLegend"
        @export="exportSvg"
      />
    </div>
    <div ref="scroller" class="eui-stacked__scroll">
      <div
        class="eui-stacked__plot"
        tabindex="0"
        role="group"
        :aria-label="chartLabel"
        :aria-describedby="hintId"
        :class="{ 'eui-stacked__plot--box': boxZoom.active.value }"
        :style="{ height: `${height}px` }"
        @keydown="onKeydown"
        @wheel.capture="onWheel"
        @pointerdown.capture="boxZoom.onPointerDown"
        @mousedown.capture="boxZoom.onMouseDown"
      >
        <EuiChart
          :option="option"
          :label="chartLabel"
          :renderer="renderer"
          :replace="REPLACED"
          @ready="onReady"
          @click="onClick"
        />
        <ChartReadout :state="picker ? pick : null" />
        <div
          v-if="boxZoom.box.value"
          class="eui-stacked__box"
          aria-hidden="true"
          :style="{
            left: `${boxZoom.box.value.left}px`,
            top: `${boxZoom.box.value.top}px`,
            width: `${boxZoom.box.value.width}px`,
            height: `${boxZoom.box.value.height}px`,
          }"
        />
      </div>
    </div>
    <p :id="hintId" class="eui-visually-hidden">
      Ctrl with the mouse wheel zooms the common axis of all panels, Shift with the wheel and dragging pan it, Shift and
      drag (or the box zoom tool) zooms to a range. Plus and minus zoom, the left and right arrow keys pan, 0 resets the
      zoom. Right and left square brackets select the next or previous row; Escape clears the selection.
    </p>
    <p class="eui-visually-hidden" aria-live="polite">{{ statusText }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, useId } from "vue";
import ChartReadout from "./ChartReadout.vue";
import ChartToolbar from "./ChartToolbar.vue";
import EuiChart from "./EuiChart.vue";
import type { EuiChartClick } from "./EuiChart.vue";
import { renderSvg, type ECharts, type EuiChartRenderer } from "./echarts";
import {
  buildStackedOption,
  rowAt,
  rowReadout,
  ROWS_ID,
  rowText,
  stackedMinHeight,
  stackedReadout,
} from "./stackedOption";
import { exportChartTheme } from "./theme";
import type { EuiReadoutLine, EuiStackedLogData } from "./types";
import { useBoxZoom } from "./useBoxZoom";
import { onLegendToggle, withHidden } from "./useLegendToggle";
import { useChartTheme } from "./useChartTheme";
import { useLegendDrag } from "./useLegendDrag";
import { usePicker } from "./usePicker";
import { handleZoomKey, resetZoom, wheelNavigate, zoomBy, type EuiZoomAxis } from "./zoom";

export interface EuiStackedLogPlotProps {
  data: EuiStackedLogData;
  /** Id of the selected row (v-model:selected). */
  selected?: string | null;
  /** Groups drawn normally while the others are dimmed; null dims none. */
  highlight?: string[] | null;
  /** Accessible name; defaults to the title. */
  label?: string;
  /** Draws the data title above the plot; off when the host shows it already (export keeps it). */
  showTitle?: boolean;
  renderer?: EuiChartRenderer;
  legend?: boolean;
  exportable?: boolean;
  exportLabel?: string;
  picker?: boolean;
  /** More lines of the read-out at an x value, from the host. */
  readout?: ((x: number) => EuiReadoutLine[]) | null;
}

const props = withDefaults(defineProps<EuiStackedLogPlotProps>(), {
  selected: null,
  highlight: null,
  label: "",
  showTitle: true,
  renderer: "canvas",
  legend: true,
  exportable: true,
  exportLabel: "Export SVG",
  picker: true,
  readout: null,
});
/** Groups that are not drawn (v-model:hidden); a click on a legend entry changes it. */
const hidden = defineModel<string[]>("hidden", { default: () => [] });
const emit = defineEmits<{
  "update:selected": [id: string | null];
  /** SVG document of the plot in the light theme with title and legend (the host saves it). */
  export: [svg: string];
}>();

/** The number of panels can change, so grids and axes are replaced with the series. */
const REPLACED = ["series", "grid", "xAxis", "yAxis"];
/** All panels keep their whole y range; only the common axis zooms. */
const AXES: EuiZoomAxis[] = ["x"];

const root = ref<HTMLElement | null>(null);
const scroller = ref<HTMLElement | null>(null);
const chart = shallowRef<ECharts | null>(null);
const theme = useChartTheme(root);
const hintId = `eui-stacked-hint-${useId()}`;
const showLegend = ref(props.legend);
const legendDrag = useLegendDrag();
const boxZoom = useBoxZoom(chart, AXES);

function setLegend(show: boolean) {
  showLegend.value = show;
  if (!show) legendDrag.reset();
}

// The plot fills the space there is, and scrolls when that is too low for its rows
const space = ref(0);
let observer: ResizeObserver | undefined;
onMounted(() => {
  if (!scroller.value || typeof ResizeObserver !== "function") return;
  observer = new ResizeObserver((entries) => {
    space.value = Math.floor(entries[0]!.contentRect.height);
  });
  observer.observe(scroller.value);
});
onBeforeUnmount(() => observer?.disconnect());
const height = computed(() => Math.max(space.value, stackedMinHeight(props.data)));

const chartLabel = computed(() => props.label || props.data.title || "Stacked log-log plot");
/** Rows to step through; rows that share an id are one selection. */
const rows = computed(() =>
  props.data.rows.filter((row, index, all) => row.selectable && all.findIndex((r) => r.id === row.id) === index),
);
const statusText = computed(() => {
  const row = rows.value.find((item) => item.id === props.selected);
  return row ? rowText(row) : "";
});
const option = computed(() =>
  buildStackedOption(props.showTitle ? props.data : { ...props.data, title: undefined }, theme.value, {
    height: height.value,
    highlight: props.highlight,
    hidden: hidden.value,
    selected: props.selected,
    legend: showLegend.value,
    legendPosition: legendDrag.position.value,
    picker: props.picker,
  }),
);

const { pick, attach } = usePicker(
  (lx) =>
    stackedReadout(props.data, theme.value, lx, {
      highlight: props.highlight,
      hidden: hidden.value,
      extra: props.readout?.(10 ** lx) ?? [],
    }),
  () => props.picker,
  {
    grids: () => props.data.panels.length,
    outside: (lx, y) => {
      const row = rowAt(props.data.rows, height.value, y);
      return row ? rowReadout(row, props.data, theme.value, lx) : null;
    },
  },
);

function onReady(instance: ECharts) {
  chart.value = instance;
  attach(instance);
  legendDrag.attach(instance);
  onLegendToggle(instance, (name, shown) => {
    const ids = props.data.groups.filter((group) => group.label === name).map((group) => group.id);
    hidden.value = withHidden(hidden.value, ids, shown);
  });
}

/** Selecting the selected row again clears the selection. */
function select(id: string | null) {
  emit("update:selected", id === props.selected ? null : id);
}

function onClick(event: EuiChartClick) {
  if (event.seriesId !== ROWS_ID) return;
  const row = props.data.rows[event.dataIndex];
  if (row?.selectable) select(row.id);
}

function cycle(direction: 1 | -1) {
  const items = rows.value;
  if (!items.length) return;
  const index = items.findIndex((item) => item.id === props.selected);
  const next = index < 0 ? (direction > 0 ? 0 : items.length - 1) : (index + direction + items.length) % items.length;
  emit("update:selected", items[next]!.id);
}

function onKeydown(event: KeyboardEvent) {
  let used = false;
  if (event.key === "]" || event.key === "[") {
    cycle(event.key === "]" ? 1 : -1);
    used = true;
  } else if (event.key === "Escape" && props.selected) {
    emit("update:selected", null);
    event.stopPropagation();
    used = true;
  } else if (chart.value) {
    used = handleZoomKey(chart.value, event, AXES);
  }
  if (used) event.preventDefault();
}

/** Ctrl with the wheel zooms, Shift with the wheel pans; the plain wheel scrolls the panels and rows. */
function onWheel(event: WheelEvent) {
  if (!chart.value) return;
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
  if (wheelNavigate(chart.value, event, event.clientX - box.left, event.clientY - box.top, AXES)) {
    event.preventDefault();
    event.stopPropagation();
  }
}

function zoom(factor: number) {
  if (chart.value) zoomBy(chart.value, factor, AXES);
}

function reset() {
  if (chart.value) resetZoom(chart.value);
}

/** SVG document for export: light theme, title, legend as shown, whole range. */
function exportDocument(width?: number, exportHeight?: number): string {
  const exportTheme = exportChartTheme(theme.value);
  const w = width ?? Math.max(640, Math.round(root.value?.getBoundingClientRect().width ?? 0));
  const h = Math.max(exportHeight ?? 0, height.value, 480);
  const exported = buildStackedOption(props.data, exportTheme, {
    width: w,
    height: h,
    highlight: props.highlight,
    hidden: hidden.value,
    legend: showLegend.value,
    legendPosition: legendDrag.position.value,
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
.eui-stacked {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 240px;
  color: var(--eui-text);
  background: var(--eui-workspace);
}
.eui-stacked__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--eui-space-4);
  padding: var(--eui-space-1) var(--eui-space-2);
  min-height: var(--eui-control-height);
}
.eui-stacked__status {
  overflow: hidden;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
  white-space: nowrap;
  text-overflow: ellipsis;
}
.eui-stacked__scroll {
  flex: 1;
  min-height: 0;
  overflow: hidden auto;
}
.eui-stacked__plot {
  position: relative;
  min-width: 0;
  overflow: hidden;
}
.eui-stacked__plot--box {
  cursor: crosshair;
}
.eui-stacked__plot:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: -2px;
}
.eui-stacked__box {
  position: absolute;
  border: var(--eui-border-width) dashed var(--eui-accent);
  background: color-mix(in srgb, var(--eui-accent) 12%, transparent);
  pointer-events: none;
}
</style>

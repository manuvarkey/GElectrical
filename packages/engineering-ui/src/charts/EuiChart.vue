<!-- SPDX-License-Identifier: MIT -->
<!-- Thin ECharts adapter: init, option updates, resize, dispose, SVG export. -->
<template>
  <div ref="host" class="eui-chart" :aria-label="label" role="img"></div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue";
import { init, renderSvg, type ECharts, type EuiChartOption, type EuiChartRenderer } from "./echarts";

export interface EuiChartClick {
  seriesId: string | undefined;
  dataIndex: number;
  value: unknown;
  componentType: string;
}

export interface EuiChartProps {
  option: EuiChartOption;
  /** Accessible name of the chart. */
  label: string;
  renderer?: EuiChartRenderer;
  /** Replace the whole option on change (resets zoom); default merges and replaces series. */
  notMerge?: boolean;
  /** Parts of the option replaced on a change; add grids and axes when their number changes. */
  replace?: string[];
}

const props = withDefaults(defineProps<EuiChartProps>(), {
  renderer: "canvas",
  notMerge: false,
  replace: () => ["series"],
});
const emit = defineEmits<{
  ready: [chart: ECharts];
  click: [event: EuiChartClick];
}>();

const host = ref<HTMLDivElement | null>(null);
const chart = shallowRef<ECharts | null>(null);
let observer: ResizeObserver | undefined;

function apply(option: EuiChartOption) {
  chart.value?.setOption(option, props.notMerge ? { notMerge: true } : { replaceMerge: props.replace });
}

onMounted(() => {
  if (!host.value) return;
  const instance = init(host.value, undefined, { renderer: props.renderer });
  chart.value = instance;
  apply(props.option);
  instance.on("click", (params) => {
    const p = params as { seriesId?: string; dataIndex?: number; value?: unknown; componentType?: string };
    emit("click", {
      seriesId: p.seriesId,
      dataIndex: p.dataIndex ?? -1,
      value: p.value,
      componentType: p.componentType ?? "series",
    });
  });
  if (typeof ResizeObserver === "function") {
    observer = new ResizeObserver(() => instance.resize());
    observer.observe(host.value);
  }
  emit("ready", instance);
});

watch(() => props.option, apply);

onBeforeUnmount(() => {
  observer?.disconnect();
  chart.value?.dispose();
  chart.value = null;
});

/** SVG document of the current option at the given size (default: the chart size). */
function exportSvg(width?: number, height?: number): string {
  const w = width ?? (host.value?.clientWidth || 800);
  const h = height ?? (host.value?.clientHeight || 600);
  return renderSvg(props.option, w, h);
}

defineExpose({ chart, exportSvg });
</script>

<style scoped>
.eui-chart {
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}
</style>

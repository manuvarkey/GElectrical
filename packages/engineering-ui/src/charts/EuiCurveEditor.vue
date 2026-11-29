<!-- SPDX-License-Identifier: MIT -->
<!-- Editable point curve (load profiles, custom curves): drag, click, keyboard. -->
<template>
  <div ref="root" class="eui-curve-editor" :class="{ 'eui-curve-editor--disabled': disabled }">
    <div
      class="eui-curve-editor__plot"
      :tabindex="disabled ? -1 : 0"
      role="group"
      :aria-label="label"
      :aria-describedby="`${hintId}${error ? ` ${errorId}` : ''}`"
      :aria-invalid="error ? 'true' : undefined"
      :aria-disabled="disabled ? 'true' : undefined"
      @keydown="onKeydown"
    >
      <EuiChart :option="option" :label="label" :renderer="renderer" @ready="onReady" />
    </div>
    <p class="eui-curve-editor__status" aria-live="polite">{{ statusText }}</p>
    <p v-if="error" :id="errorId" class="eui-curve-editor__error">{{ error }}</p>
    <p :id="hintId" class="eui-visually-hidden">{{ hint }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, useId, watch } from "vue";
import EuiChart from "./EuiChart.vue";
import type { ECharts, EuiChartRenderer } from "./echarts";
import { insertPoint, movePoint, nextFreeX, removePoint, type EuiCurveMode, type EuiEditConstraints } from "./editing";
import { formatEngineering } from "./format";
import { EDITED_SERIES_ID, buildCurveEditorOption } from "./linearOption";
import { useChartTheme } from "./useChartTheme";
import type { EuiAxisSpec, EuiPoint, EuiSeries } from "./types";

export interface EuiCurveEditorProps {
  points: EuiPoint[];
  /** Accessible name and series name. */
  label: string;
  x: EuiAxisSpec;
  y: EuiAxisSpec;
  xStep?: number;
  yStep?: number;
  mode?: EuiCurveMode;
  minPoints?: number;
  maxPoints?: number;
  /** Curves drawn behind the edited one (not editable). */
  references?: EuiSeries[];
  readonly?: boolean;
  disabled?: boolean;
  /** Validation message supplied by the host. */
  error?: string;
  renderer?: EuiChartRenderer;
}

const props = withDefaults(defineProps<EuiCurveEditorProps>(), {
  xStep: 0,
  yStep: 0,
  mode: "profile",
  minPoints: 1,
  maxPoints: undefined,
  references: () => [],
  readonly: false,
  disabled: false,
  error: "",
  renderer: "canvas",
});
const emit = defineEmits<{
  /** Committed edit (drag end, click, key); the host validates and stores it. */
  change: [points: EuiPoint[]];
  /** Points while dragging (not committed). */
  preview: [points: EuiPoint[]];
}>();

const root = ref<HTMLElement | null>(null);
const chart = shallowRef<ECharts | null>(null);
const theme = useChartTheme(root);
const uid = useId();
const hintId = `eui-curve-hint-${uid}`;
const errorId = `eui-curve-error-${uid}`;
const draft = ref<EuiPoint[]>(props.points.map((p) => [p[0], p[1]]));
const selected = ref(-1);
let dragging = false; // handles are not rebuilt under the pointer
const editable = computed(() => !props.readonly && !props.disabled);

watch(
  () => props.points,
  (points) => {
    draft.value = points.map((p) => [p[0], p[1]]);
    if (selected.value >= points.length) selected.value = points.length - 1;
  },
  { deep: true },
);

const constraints = computed<EuiEditConstraints>(() => ({
  x: props.x.range,
  y: props.y.range,
  xStep: props.xStep,
  yStep: props.yStep,
  mode: props.mode,
  minPoints: props.minPoints,
  maxPoints: props.maxPoints,
}));

const option = computed(() =>
  buildCurveEditorOption(draft.value, theme.value, {
    label: props.label,
    x: props.x,
    y: props.y,
    xStep: props.xStep,
    selected: selected.value,
    references: props.references,
    readonly: !editable.value,
  }),
);

const hint = computed(() =>
  editable.value
    ? "Left and right arrows select a point; up and down change its value (Shift: ten steps); Shift with left or right moves it along the axis; Insert adds a point, Delete removes the selected point. With a pointer, drag points, click an empty spot to add one, right-click a point to remove it."
    : "Left and right arrows select a point.",
);

const statusText = computed(() => {
  const point = draft.value[selected.value];
  if (!point) return `${draft.value.length} points`;
  return `Point ${selected.value + 1} of ${draft.value.length}: ${formatEngineering(point[0], props.x.unit)}, ${formatEngineering(point[1], props.y.unit)}`;
});

function commit(points: EuiPoint[]) {
  draft.value = points;
  emit(
    "change",
    points.map((p) => [p[0], p[1]]),
  );
}

// -- pointer editing: invisible draggable handles over the points -------------------

function pixel(point: EuiPoint): number[] {
  return (chart.value?.convertToPixel({ gridIndex: 0 }, point) as number[] | undefined) ?? [0, 0];
}

function value(x: number, y: number): EuiPoint {
  const v = chart.value?.convertFromPixel({ gridIndex: 0 }, [x, y]) as number[] | undefined;
  return v ? [v[0]!, v[1]!] : [0, 0];
}

function updateHandles() {
  const instance = chart.value;
  if (!instance) return;
  const handles = editable.value
    ? draft.value.map((point, index) => {
        const [x, y] = pixel(point);
        return {
          type: "circle" as const,
          id: `h${index}`,
          x,
          y,
          shape: { r: HANDLE_RADIUS },
          invisible: true,
          draggable: true,
          z: 100,
          cursor: "move",
          ondrag(this: { x: number; y: number }) {
            dragging = true;
            const moved = movePoint(draft.value, index, value(this.x, this.y), constraints.value);
            draft.value = moved;
            selected.value = index;
            emit("preview", moved);
          },
          ondragend() {
            dragging = false;
            commit(draft.value);
            updateHandles();
          },
          onclick() {
            selected.value = index;
          },
          oncontextmenu(event: { event?: { preventDefault?: () => void } }) {
            event.event?.preventDefault?.();
            const next = removePoint(draft.value, index, constraints.value);
            if (next !== draft.value) {
              selected.value = Math.min(index, next.length - 1);
              commit(next);
            }
          },
        };
      })
    : [];
  instance.setOption({ graphic: { elements: handles } }, { replaceMerge: ["graphic"] });
}

const HANDLE_RADIUS = 9;

function nearPoint(x: number, y: number): boolean {
  return draft.value.some((point) => {
    const [px, py] = pixel(point);
    return Math.hypot(px! - x, py! - y) <= HANDLE_RADIUS;
  });
}

function onZrClick(event: { offsetX: number; offsetY: number }) {
  const instance = chart.value;
  if (!instance || !editable.value || nearPoint(event.offsetX, event.offsetY)) return;
  if (!instance.containPixel({ gridIndex: 0 }, [event.offsetX, event.offsetY])) return;
  const result = insertPoint(draft.value, value(event.offsetX, event.offsetY), constraints.value);
  if (result.index >= 0) {
    selected.value = result.index;
    commit(result.points);
  }
}

function onReady(instance: ECharts) {
  chart.value = instance;
  instance.getZr().on("click", onZrClick);
  updateHandles();
  if (typeof ResizeObserver === "function" && root.value) {
    // EuiChart resizes the chart in its own observer; move the handles on the next frame
    resizeObserver = new ResizeObserver(() => requestAnimationFrame(() => !dragging && updateHandles()));
    resizeObserver.observe(root.value);
  }
}

let resizeObserver: ResizeObserver | undefined;

// EuiChart applies option changes before this post-flush watcher runs
watch(
  [option, editable],
  () => {
    if (!dragging) updateHandles();
  },
  { flush: "post" },
);

onBeforeUnmount(() => {
  resizeObserver?.disconnect();
  chart.value?.getZr().off("click", onZrClick);
});

// -- keyboard editing ------------------------------------------------------------

function onKeydown(event: KeyboardEvent) {
  if (props.disabled) return;
  const points = draft.value;
  const count = points.length;
  const index = selected.value;
  const yStep = (props.yStep || (props.y.range[1] - props.y.range[0]) / 100) * (event.shiftKey ? 10 : 1);
  const xStep = props.xStep || (props.x.range[1] - props.x.range[0]) / 100;
  let used = true;
  if (event.key === "ArrowRight" && !event.shiftKey) selected.value = count ? Math.min(count - 1, index + 1) : -1;
  else if (event.key === "ArrowLeft" && !event.shiftKey)
    selected.value = count ? Math.max(0, index < 0 ? 0 : index - 1) : -1;
  else if (event.key === "Home") selected.value = count ? 0 : -1;
  else if (event.key === "End") selected.value = count - 1;
  else if (!editable.value) used = false;
  else if ((event.key === "ArrowUp" || event.key === "ArrowDown") && index >= 0) {
    const [x, y] = points[index]!;
    commit(movePoint(points, index, [x, y + (event.key === "ArrowUp" ? yStep : -yStep)], constraints.value));
  } else if ((event.key === "ArrowLeft" || event.key === "ArrowRight") && event.shiftKey && index >= 0) {
    const [x, y] = points[index]!;
    commit(movePoint(points, index, [x + (event.key === "ArrowRight" ? xStep : -xStep), y], constraints.value));
  } else if (event.key === "Insert" || event.key === "+") {
    const x =
      props.mode === "profile"
        ? nextFreeX(points, index, constraints.value)
        : (props.x.range[0] + props.x.range[1]) / 2;
    if (x !== null) {
      const y = index >= 0 ? points[index]![1] : props.y.range[0];
      const result = insertPoint(points, [x, y], constraints.value);
      if (result.index >= 0) {
        selected.value = result.index;
        commit(result.points);
      }
    }
  } else if ((event.key === "Delete" || event.key === "Backspace") && index >= 0) {
    const next = removePoint(points, index, constraints.value);
    if (next !== points) {
      selected.value = Math.min(index, next.length - 1);
      commit(next);
    }
  } else used = false;
  if (used) event.preventDefault();
}

defineExpose({ chart, selected });
</script>

<style scoped>
.eui-curve-editor {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  min-height: 200px;
  color: var(--eui-text);
  background: var(--eui-workspace);
}

.eui-curve-editor--disabled .eui-curve-editor__plot {
  opacity: 0.55;
}

.eui-curve-editor__plot {
  flex: 1;
  min-height: 0;
  border-radius: var(--eui-radius);
}

.eui-curve-editor__plot:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: -2px;
}

.eui-curve-editor__status,
.eui-curve-editor__error {
  margin: 0;
  padding: 0 var(--eui-space-2);
  font-size: var(--eui-font-size-small);
  line-height: var(--eui-line-height);
}

.eui-curve-editor__status {
  color: var(--eui-text-muted);
}

.eui-curve-editor__error {
  color: var(--eui-danger);
}
</style>

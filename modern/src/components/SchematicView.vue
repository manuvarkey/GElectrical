<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Read-only schematic view (M9): the backend scene of one sheet with pan,
     zoom, selection and the node markers of current results. Editing arrives
     with M10 (the M7 editor in schematic/svg/ shares the scene format). -->
<template>
  <div
    ref="host"
    class="sch-host"
    :class="{ 'sch-host--panning': panning !== null }"
    :style="strokeVars"
    tabindex="0"
    role="application"
    :aria-label="`Sheet ${scene.name}, ${scene.elements.length} elements${overlayCount ? `, ${overlayCount} result nodes` : ''}`"
    aria-roledescription="schematic view"
    :aria-describedby="hintId"
    data-testid="schematic"
    @keydown="onKey"
    @wheel.prevent="onWheel"
    @pointerdown="onPointerDown"
    @pointermove="onPointerMove"
    @pointerup="onPointerUp"
    @contextmenu.prevent
  >
    <svg class="sch-svg" :width="size.width" :height="size.height">
      <defs>
        <pattern
          :id="gridId"
          :width="scene.grid"
          :height="scene.grid"
          patternUnits="userSpaceOnUse"
          :patternTransform="viewportTransform(view)"
        >
          <path :d="`M ${scene.grid} 0 H 0 V ${scene.grid}`" class="sch-grid" />
        </pattern>
      </defs>
      <rect class="sch-desk" :width="size.width" :height="size.height" />
      <g :transform="viewportTransform(view)">
        <rect class="sch-page" :width="scene.width" :height="scene.height" />
        <rect
          v-if="showGrid"
          :width="scene.width"
          :height="scene.height"
          :fill="`url(#${gridId})`"
          class="sch-page-grid"
        />
        <g class="sch-frame" aria-hidden="true">
          <g v-for="(item, i) in scene.frame" :key="i" :transform="item.transform">
            <SceneLayers :layers="item.layers" />
          </g>
        </g>
        <g class="sch-elements" role="list" aria-label="Elements">
          <g
            v-for="element in scene.elements"
            :key="element.id"
            v-memo="[element, selectedSet.has(element.id), focusId === element.id]"
            :data-id="element.id"
            :data-code="element.code"
            class="sch-element"
            :class="{ 'sch-element--selected': selectedSet.has(element.id) }"
            role="listitem"
            :aria-label="nameOf(element)"
            :aria-selected="selectedSet.has(element.id)"
            :aria-current="focusId === element.id ? 'true' : undefined"
          >
            <rect
              class="sch-hit"
              :x="element.bbox[0]"
              :y="element.bbox[1]"
              :width="Math.max(element.bbox[2], 4)"
              :height="Math.max(element.bbox[3], 4)"
            />
            <g :transform="element.transform"><SceneLayers :layers="element.layers" /></g>
          </g>
        </g>
        <g class="sch-junctions" aria-hidden="true">
          <circle v-for="([x, y], i) in scene.junctions" :key="i" :cx="x" :cy="y" r="2" />
        </g>
        <g v-if="scene.overlay" class="sch-overlay" role="list" aria-label="Result nodes">
          <g
            v-for="node in scene.overlay"
            :key="node.id"
            :data-id="node.id"
            class="sch-node"
            :class="{ 'sch-node--selected': selectedSet.has(node.id) }"
            role="listitem"
            :aria-label="`Node ${nodeLabel(node)}`"
            :aria-selected="selectedSet.has(node.id)"
          >
            <rect class="sch-hit" :x="node.x - 6" :y="node.y - 6" width="12" height="12" />
            <g :transform="node.transform"><SceneLayers :layers="node.layers" /></g>
          </g>
        </g>
        <g v-if="selectionOutline.length" class="sch-selection" aria-hidden="true">
          <rect
            v-for="[x, y, w, h, id] in selectionOutline"
            :key="id"
            :x="x - 4"
            :y="y - 4"
            :width="w + 8"
            :height="h + 8"
            rx="4"
          />
        </g>
      </g>
    </svg>
    <p :id="hintId" class="eui-visually-hidden">
      Right and left square brackets select the next or previous element, Escape clears the selection, plus and minus
      zoom, F fits the sheet, arrow keys pan.
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, useId, watch } from "vue";
import {
  fitRect,
  panBy,
  screenToWorld,
  updateSelection,
  viewportTransform,
  wheelZoomFactor,
  zoomAt,
  type EuiPoint,
  type EuiViewport,
} from "@kavilgroup/engineering-ui/drawing";
import SceneLayers from "../schematic/svg/SceneLayers.vue";
import { elementName } from "../schematic/editing";
import type { Point, SceneElement } from "../schematic/types";
import type { BackendScene } from "../services/types";

const props = withDefaults(defineProps<{ scene: BackendScene; showGrid?: boolean }>(), { showGrid: true });
const selection = defineModel<string[]>("selection", { default: () => [] });
const emit = defineEmits<{ pointer: [Point]; zoom: [number] }>();

const host = ref<HTMLDivElement | null>(null);
const size = ref({ width: 800, height: 600 });
const view = shallowRef<EuiViewport>({ scale: 1, tx: 0, ty: 0 });
const gridId = `sch-grid-${useId()}`;
const hintId = `sch-hint-${useId()}`;
const panning = ref<{ x: number; y: number; moved: boolean; hit: string | null } | null>(null);
const focusId = ref<string | null>(null);

const overlayCount = computed(() => props.scene.overlay?.length ?? 0);
const selectedSet = computed(() => new Set(selection.value));
const selectionOutline = computed(() =>
  props.scene.elements.filter((e) => selectedSet.value.has(e.id)).map((e) => [...e.bbox, e.id] as const),
);
const strokeVars = computed(() =>
  Object.fromEntries(
    Object.entries(props.scene.stroke_widths).map(([code, width]) => [`--sch-w-${code}`, String(width)]),
  ),
);

function labelsOf(element: SceneElement): string[] {
  return element.layers.flatMap((layer) => (layer.kind === "text" ? layer.lines.map((line) => line.text) : []));
}

function nameOf(element: SceneElement): string {
  return elementName(element.code, labelsOf(element));
}

function nodeLabel(node: SceneElement): string {
  return labelsOf(node).join(" ") || node.id;
}

function localPoint(event: { clientX: number; clientY: number }): EuiPoint {
  const rect = host.value?.getBoundingClientRect();
  return { x: event.clientX - (rect?.left ?? 0), y: event.clientY - (rect?.top ?? 0) };
}

function hitId(target: EventTarget | null): string | null {
  return (target as Element | null)?.closest?.("[data-id]")?.getAttribute("data-id") ?? null;
}

function setView(next: EuiViewport) {
  view.value = next;
  emit("zoom", next.scale);
}

function onPointerDown(event: PointerEvent) {
  host.value?.focus({ preventScroll: true });
  if (event.button === 0 || event.button === 1 || event.button === 2) {
    // The hit target is read here: with pointer capture, pointerup targets the host
    panning.value = { x: event.clientX, y: event.clientY, moved: false, hit: hitId(event.target) };
    host.value?.setPointerCapture?.(event.pointerId);
  }
}

function onPointerMove(event: PointerEvent) {
  const world = screenToWorld(view.value, localPoint(event));
  emit("pointer", [Math.round(world.x), Math.round(world.y)]);
  const pan = panning.value;
  if (!pan) return;
  const dx = event.clientX - pan.x;
  const dy = event.clientY - pan.y;
  if (!pan.moved && Math.hypot(dx, dy) < 4) return;
  setView(panBy(view.value, dx, dy));
  panning.value = { ...pan, x: event.clientX, y: event.clientY, moved: true };
}

function onPointerUp(event: PointerEvent) {
  host.value?.releasePointerCapture?.(event.pointerId);
  const pan = panning.value;
  panning.value = null;
  if (!pan || pan.moved || event.button !== 0) return;
  // A click without movement selects
  const id = pan.hit;
  const toggle = event.ctrlKey || event.shiftKey || event.metaKey;
  if (id) selection.value = updateSelection(selection.value, [id], toggle);
  else if (!toggle) selection.value = [];
}

function onWheel(event: WheelEvent) {
  setView(zoomAt(view.value, localPoint(event), wheelZoomFactor(event.deltaY)));
}

function zoomBy(factor: number) {
  setView(zoomAt(view.value, { x: size.value.width / 2, y: size.value.height / 2 }, factor));
}

function fit() {
  setView(
    fitRect({ x: 0, y: 0, width: props.scene.width, height: props.scene.height }, size.value.width, size.value.height),
  );
}

function focusElement(step: number) {
  const items = props.scene.elements;
  if (!items.length) return;
  const index = focusId.value ? items.findIndex((e) => e.id === focusId.value) : -1;
  const next = items[(index + step + items.length) % items.length]!;
  focusId.value = next.id;
  selection.value = [next.id];
}

function onKey(event: KeyboardEvent) {
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  const pan = 48;
  switch (event.key) {
    case "]":
      focusElement(1);
      break;
    case "[":
      focusElement(-1);
      break;
    case "Escape":
      if (!selection.value.length) return;
      selection.value = [];
      break;
    case "+":
    case "=":
      zoomBy(1.25);
      break;
    case "-":
      zoomBy(0.8);
      break;
    case "f":
    case "F":
    case "0":
      fit();
      break;
    case "ArrowLeft":
      setView(panBy(view.value, pan, 0));
      break;
    case "ArrowRight":
      setView(panBy(view.value, -pan, 0));
      break;
    case "ArrowUp":
      setView(panBy(view.value, 0, pan));
      break;
    case "ArrowDown":
      setView(panBy(view.value, 0, -pan));
      break;
    default:
      return;
  }
  event.preventDefault();
}

let observer: ResizeObserver | null = null;
onMounted(() => {
  const el = host.value;
  if (!el) return;
  const measure = () => {
    const first = size.value.width === 800 && size.value.height === 600;
    size.value = { width: el.clientWidth || 800, height: el.clientHeight || 600 };
    if (first) fit();
  };
  measure();
  fit();
  observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
  observer?.observe(el);
});
onBeforeUnmount(() => observer?.disconnect());
watch(
  () => props.scene.id,
  () => {
    focusId.value = null;
    fit();
  },
);

defineExpose({ fit, zoomBy, getView: () => view.value });
</script>

<style scoped>
.sch-host {
  position: relative;
  flex: 1;
  min-height: 0;
  overflow: hidden;
  outline: none;
  cursor: default;
  user-select: none;
  touch-action: none;
}
.sch-host:focus-visible {
  box-shadow: inset 0 0 0 2px var(--eui-focus-ring, var(--eui-accent));
}
.sch-host--panning {
  cursor: grabbing;
}
.sch-svg {
  display: block;
  font-family: osifont, var(--eui-font-sans, sans-serif);
}
.sch-desk {
  fill: var(--eui-panel);
}
.sch-page {
  fill: var(--eui-schematic-background);
}
.sch-grid {
  fill: none;
  stroke: var(--eui-schematic-grid);
  vector-effect: non-scaling-stroke;
  stroke-width: 0.5;
}
.sch-page-grid,
.sch-frame {
  pointer-events: none;
}
.sch-hit {
  fill: transparent;
}
.sch-element,
.sch-node {
  cursor: pointer;
}
:deep(.sch-stroke) {
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
}
:deep(.sch-fill) {
  fill: currentColor;
  stroke: none;
}
:deep(.sch-w-thin) {
  stroke-width: var(--sch-w-thin);
}
:deep(.sch-w-normal) {
  stroke-width: var(--sch-w-normal);
}
:deep(.sch-w-thick) {
  stroke-width: var(--sch-w-thick);
}
:deep(.sch-w-thicker) {
  stroke-width: var(--sch-w-thicker);
}
:deep(.sch-text) {
  fill: currentColor;
}
:deep(.sch-tone-normal) {
  color: var(--eui-schematic-normal);
}
:deep(.sch-tone-inactive) {
  color: var(--eui-schematic-inactive);
}
:deep(.sch-tone-warning) {
  color: var(--eui-schematic-warning);
}
:deep(.sch-tone-selected) {
  color: var(--eui-schematic-selected);
}
:deep(.sch-tone-overlay-bg) {
  color: var(--eui-schematic-overlay);
  opacity: 0.25;
}
:deep(.sch-tone-overlay-text) {
  color: var(--eui-schematic-overlay);
}
.sch-element--selected :deep(.sch-tone-normal),
.sch-node--selected :deep(*) {
  color: var(--eui-schematic-selected);
}
.sch-junctions {
  fill: var(--eui-schematic-normal);
}
.sch-selection rect {
  fill: none;
  stroke: var(--eui-schematic-selected);
  stroke-dasharray: 6 3;
  vector-effect: non-scaling-stroke;
}
</style>

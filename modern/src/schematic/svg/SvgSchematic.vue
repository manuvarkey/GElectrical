<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- M7 candidate B: custom Vue SVG editor with EngineeringUI drawing utilities. -->
<template>
  <div
    ref="host"
    class="sch-host"
    :class="{ 'sch-host--panning': panning !== null }"
    :style="strokeVars"
    tabindex="0"
    role="application"
    :aria-label="`Schematic ${sheet.name}, ${sheet.elements.length} elements`"
    aria-roledescription="schematic editor"
    @keydown="onKey"
    @wheel.prevent="onWheel"
    @pointerdown="onPointerDown"
    @pointermove="onPointerMove"
    @pointerup="onPointerUp"
    @dblclick="onDoubleClick"
    @contextmenu.prevent
  >
    <svg class="sch-svg" :width="size.width" :height="size.height">
      <defs>
        <pattern
          :id="gridId"
          :width="sheet.grid"
          :height="sheet.grid"
          patternUnits="userSpaceOnUse"
          :patternTransform="viewportTransform(view)"
        >
          <path :d="`M ${sheet.grid} 0 H 0 V ${sheet.grid}`" class="sch-grid" />
        </pattern>
      </defs>
      <rect class="sch-desk" :width="size.width" :height="size.height" />
      <g :transform="viewportTransform(view)">
        <rect class="sch-page" :width="sheet.width" :height="sheet.height" />
        <rect :width="sheet.width" :height="sheet.height" :fill="`url(#${gridId})`" class="sch-page-grid" />
        <g class="sch-frame" aria-hidden="true">
          <g v-for="item in sheet.frame" :key="item.code + item.transform" :transform="item.transform">
            <SceneLayers :layers="item.layers" />
          </g>
        </g>
        <g class="sch-elements" role="list">
          <g
            v-for="element in sheet.elements"
            :key="element.id"
            v-memo="[element, selectedSet.has(element.id), focusId === element.id]"
            :data-id="element.id"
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
          <circle v-for="([x, y], i) in sheet.junctions" :key="i" :cx="x" :cy="y" :r="junctionRadius" />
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
        <g v-if="dragOffset" class="sch-drag" :transform="`translate(${dragOffset[0]} ${dragOffset[1]})`">
          <g v-for="element in selectedElements" :key="element.id" :transform="element.transform">
            <SceneLayers :layers="element.layers" :show-text="false" />
          </g>
        </g>
        <g v-if="floating" class="sch-floating" aria-hidden="true">
          <g :transform="floating.transform"><SceneLayers :layers="floating.layers" /></g>
          <circle v-for="([x, y], i) in floating.ports" :key="i" class="sch-port" :cx="x" :cy="y" r="2" />
        </g>
        <g v-if="wirePreview" class="sch-wire-preview" aria-hidden="true">
          <polyline :points="wirePreview" />
        </g>
        <circle v-if="hoverPort" class="sch-port-hover" :cx="hoverPort[0]" :cy="hoverPort[1]" r="5" />
        <rect
          v-if="box"
          class="sch-box"
          :x="box.x"
          :y="box.y"
          :width="box.width"
          :height="box.height"
          :stroke-width="1 / view.scale"
        />
      </g>
    </svg>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue";
import {
  fitRect,
  itemsInBox,
  nearestPoint,
  panBy,
  rectFromPoints,
  screenToWorld,
  snapDelta,
  updateSelection,
  viewportTransform,
  wheelZoomFactor,
  worldToScreen,
  zoomAt,
  type EuiPoint,
  type EuiRect,
  type EuiViewport,
} from "@kavilgroup/engineering-ui/drawing";
import SceneLayers from "./SceneLayers.vue";
import { PORT_PICK, type StubBackend } from "../stubBackend";
import { elementName, keyAction, nextPort, type EditorTool } from "../editing";
import type { Point, SceneElement, SheetScene, WidthCode } from "../types";

const props = defineProps<{ backend: StubBackend; sheetId: string; strokeWidths: Record<WidthCode, number> }>();
const tool = defineModel<EditorTool>("tool", { required: true });
const selection = defineModel<string[]>("selection", { default: () => [] });
const emit = defineEmits<{ pointer: [Point] }>();

const host = ref<HTMLDivElement | null>(null);
const size = ref({ width: 800, height: 600 });
const view = shallowRef<EuiViewport>({ scale: 1, tx: 0, ty: 0 });
const gridId = `sch-grid-${Math.random().toString(36).slice(2)}`;
const junctionRadius = 2;

const sheet = computed<SheetScene>(() => {
  void props.backend.sheets.value; // re-evaluate on backend changes
  return props.backend.sheet(props.sheetId);
});
const byId = computed(() => new Map(sheet.value.elements.map((e) => [e.id, e])));
const selectedSet = computed(() => new Set(selection.value));
const selectedElements = computed(() =>
  selection.value.map((id) => byId.value.get(id)).filter((e): e is SceneElement => !!e),
);
const selectionOutline = computed(() => selectedElements.value.map((e) => [...e.bbox, e.id] as const));
const strokeVars = computed(() =>
  Object.fromEntries(Object.entries(props.strokeWidths).map(([code, width]) => [`--sch-w-${code}`, String(width)])),
);
const focusId = ref<string | null>(null);

// pointer state
const pointerWorld = ref<Point>([0, 0]);
const panning = ref<{ x: number; y: number } | null>(null);
const boxStart = ref<EuiPoint | null>(null);
const box = ref<EuiRect | null>(null);
const dragStart = ref<EuiPoint | null>(null);
const dragOffset = ref<Point | null>(null);
const spaceDown = ref(false);

function nameOf(element: SceneElement): string {
  const labels = element.layers.flatMap((l) => (l.kind === "text" ? l.lines.map((line) => line.text) : []));
  return elementName(element.code, labels);
}

function localPoint(event: { clientX: number; clientY: number }): EuiPoint {
  const rect = host.value?.getBoundingClientRect();
  return { x: event.clientX - (rect?.left ?? 0), y: event.clientY - (rect?.top ?? 0) };
}

function worldOf(event: { clientX: number; clientY: number }): EuiPoint {
  return screenToWorld(view.value, localPoint(event));
}

function allPorts(): EuiPoint[] {
  return sheet.value.elements.flatMap((e) => e.ports.map(([x, y]) => ({ x, y })));
}

/** Port under the pointer (pick box of the legacy editor) or the grid point. */
function snapped(world: EuiPoint): Point {
  return props.backend.snap(props.sheetId, world.x, world.y);
}

const hoverPort = computed<Point | null>(() => {
  if (tool.value.mode === "select") return null;
  const p = nearestPoint({ x: pointerWorld.value[0], y: pointerWorld.value[1] }, allPorts(), PORT_PICK / 2);
  return p ? [p.x, p.y] : null;
});

const floating = computed<SceneElement | null>(() => {
  const t = tool.value;
  if (t.mode !== "insert") return null;
  const at = snapped({ x: pointerWorld.value[0], y: pointerWorld.value[1] });
  return props.backend.placeSymbol(t.code, at, t.orientation, t.port, "floating");
});

const wirePreview = computed(() => {
  const t = tool.value;
  if (t.mode !== "wire" || t.points.length === 0) return null;
  const end = snapped({ x: pointerWorld.value[0], y: pointerWorld.value[1] });
  return [...t.points, end].map((p) => p.join(",")).join(" ");
});

function hitElement(target: EventTarget | null): string | null {
  const node = (target as Element | null)?.closest?.("[data-id]");
  return node?.getAttribute("data-id") ?? null;
}

function onPointerDown(event: PointerEvent): void {
  host.value?.focus({ preventScroll: true });
  const world = worldOf(event);
  if (event.button === 1 || event.button === 2 || (event.button === 0 && spaceDown.value)) {
    panning.value = { x: event.clientX, y: event.clientY };
    host.value?.setPointerCapture?.(event.pointerId);
    return;
  }
  if (event.button !== 0) return;
  const t = tool.value;
  if (t.mode === "insert") {
    const at = snapped(world);
    const id = props.backend.insert(props.sheetId, t.code, at[0], at[1], t.orientation, t.port);
    selection.value = [id];
    return;
  }
  if (t.mode === "wire") {
    const at = snapped(world);
    const onPort = nearestPoint(world, allPorts(), PORT_PICK / 2) !== null;
    const points = [...t.points, at];
    // A click on a port after the first point finishes the wire (legacy behaviour)
    if (onPort && t.points.length > 0) finishWire(points);
    else tool.value = { mode: "wire", points };
    return;
  }
  const id = hitElement(event.target);
  const toggle = event.ctrlKey || event.shiftKey || event.metaKey;
  if (id) {
    if (!selectedSet.value.has(id) || toggle) selection.value = updateSelection(selection.value, [id], toggle);
    if (selectedSet.value.has(id)) {
      dragStart.value = world;
      host.value?.setPointerCapture?.(event.pointerId);
    }
  } else {
    if (!toggle) selection.value = [];
    boxStart.value = world;
    host.value?.setPointerCapture?.(event.pointerId);
  }
}

function onPointerMove(event: PointerEvent): void {
  const world = worldOf(event);
  pointerWorld.value = [world.x, world.y];
  emit("pointer", [Math.round(world.x), Math.round(world.y)]);
  if (panning.value) {
    view.value = panBy(view.value, event.clientX - panning.value.x, event.clientY - panning.value.y);
    panning.value = { x: event.clientX, y: event.clientY };
  } else if (dragStart.value) {
    const d = snapDelta(world.x - dragStart.value.x, world.y - dragStart.value.y, sheet.value.grid);
    dragOffset.value = d.x || d.y ? [d.x, d.y] : null;
  } else if (boxStart.value) {
    box.value = rectFromPoints(boxStart.value, world);
  }
}

function onPointerUp(event: PointerEvent): void {
  host.value?.releasePointerCapture?.(event.pointerId);
  if (panning.value) {
    panning.value = null;
  } else if (dragStart.value) {
    const offset = dragOffset.value;
    dragStart.value = null;
    dragOffset.value = null;
    if (offset) props.backend.move([...selection.value], offset[0], offset[1]);
  } else if (boxStart.value) {
    const rect = box.value;
    boxStart.value = null;
    box.value = null;
    if (rect && (rect.width > 0 || rect.height > 0)) {
      const items = sheet.value.elements.map((e) => ({
        id: e.id,
        bounds: { x: e.bbox[0], y: e.bbox[1], width: e.bbox[2], height: e.bbox[3] },
      }));
      const toggle = event.ctrlKey || event.shiftKey || event.metaKey;
      selection.value = updateSelection(toggle ? selection.value : [], itemsInBox(items, rect, "touch"), toggle);
    }
  }
}

function onDoubleClick(): void {
  const t = tool.value;
  // The second click of the double click already added the last point
  if (t.mode === "wire" && t.points.length >= 2) finishWire(t.points);
}

function finishWire(points: Point[]): void {
  const unique = points.filter((p, i) => i === 0 || p[0] !== points[i - 1]?.[0] || p[1] !== points[i - 1]?.[1]);
  tool.value = { mode: "wire", points: [] };
  if (unique.length >= 2) selection.value = [props.backend.addWire(props.sheetId, unique)];
}

function onWheel(event: WheelEvent): void {
  view.value = zoomAt(view.value, localPoint(event), wheelZoomFactor(event.deltaY));
}

function zoomBy(factor: number): void {
  view.value = zoomAt(view.value, { x: size.value.width / 2, y: size.value.height / 2 }, factor);
}

function fit(): void {
  view.value = fitRect(
    { x: 0, y: 0, width: sheet.value.width, height: sheet.value.height },
    size.value.width,
    size.value.height,
  );
}

function focusElement(step: number): void {
  const elements = sheet.value.elements;
  if (elements.length === 0) return;
  const index = focusId.value ? elements.findIndex((e) => e.id === focusId.value) : -1;
  const next = elements[(index + step + elements.length) % elements.length];
  if (next) {
    focusId.value = next.id;
    selection.value = [next.id];
  }
}

function onKey(event: KeyboardEvent): void {
  if (event.key === " ") {
    spaceDown.value = event.type === "keydown";
    event.preventDefault();
    return;
  }
  const action = keyAction(event, sheet.value.grid);
  if (!action) return;
  const t = tool.value;
  event.preventDefault();
  if (typeof action === "object") {
    if (t.mode === "select") props.backend.move([...selection.value], action.move[0], action.move[1]);
    return;
  }
  switch (action) {
    case "cancel":
      if (t.mode === "wire" && t.points.length) tool.value = { mode: "wire", points: [] };
      else if (t.mode !== "select") tool.value = { mode: "select" };
      else selection.value = [];
      break;
    case "rotate":
      if (t.mode === "insert")
        tool.value = { ...t, orientation: t.orientation === "vertical" ? "horizontal" : "vertical" };
      else if (t.mode === "select" && selection.value[0]) props.backend.rotate(selection.value[0]);
      break;
    case "cycle-port":
      if (t.mode === "insert") tool.value = { ...t, port: nextPort(t.port, props.backend.symbol(t.code).ports.length) };
      break;
    case "finish-wire":
      if (t.mode === "wire") finishWire(t.points);
      break;
    case "undo-point":
      if (t.mode === "wire") tool.value = { mode: "wire", points: t.points.slice(0, -1) };
      break;
    case "delete":
      if (t.mode === "select") {
        props.backend.remove([...selection.value]);
        selection.value = [];
      }
      break;
    case "select-all":
      selection.value = sheet.value.elements.map((e) => e.id);
      break;
    case "fit":
      fit();
      break;
    case "zoom-in":
      zoomBy(1.25);
      break;
    case "zoom-out":
      zoomBy(0.8);
      break;
    case "next-element":
      focusElement(1);
      break;
    case "previous-element":
      focusElement(-1);
      break;
  }
}

function onKeyUp(event: KeyboardEvent): void {
  if (event.key === " ") spaceDown.value = false;
}

let observer: ResizeObserver | null = null;
onMounted(() => {
  const el = host.value;
  if (!el) return;
  const measure = () => {
    size.value = { width: el.clientWidth || 800, height: el.clientHeight || 600 };
  };
  measure();
  observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
  observer?.observe(el);
  el.addEventListener("keyup", onKeyUp);
  fit();
});
onBeforeUnmount(() => {
  observer?.disconnect();
  host.value?.removeEventListener("keyup", onKeyUp);
});
watch(
  () => props.sheetId,
  () => {
    selection.value = [];
    fit();
  },
);

defineExpose({
  fit,
  getView: () => view.value,
  setView: (next: EuiViewport) => {
    view.value = next;
  },
  /** Client (page) coordinates of a drawing point, for automation. */
  toClient(point: Point): EuiPoint {
    const rect = host.value?.getBoundingClientRect();
    const p = worldToScreen(view.value, { x: point[0], y: point[1] });
    return { x: p.x + (rect?.left ?? 0), y: p.y + (rect?.top ?? 0) };
  },
  /** Geometry as rendered (read back from the DOM transforms). */
  renderedGeometry(): Record<string, string> {
    const out: Record<string, string> = {};
    host.value?.querySelectorAll<SVGGElement>(".sch-elements > [data-id]").forEach((node) => {
      out[node.dataset.id ?? ""] = node.querySelector(":scope > g")?.getAttribute("transform") ?? "";
    });
    return out;
  },
});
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
  box-shadow: inset 0 0 0 2px var(--eui-accent);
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
.sch-page-grid {
  pointer-events: none;
}
.sch-frame {
  pointer-events: none;
}
.sch-hit {
  fill: transparent;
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
.sch-element--selected :deep(.sch-tone-normal) {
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
.sch-drag,
.sch-floating {
  opacity: 0.6;
  pointer-events: none;
}
.sch-drag :deep(*),
.sch-floating :deep(*) {
  color: var(--eui-schematic-selected);
}
.sch-port {
  fill: var(--eui-schematic-selected);
}
.sch-port-hover {
  fill: none;
  stroke: var(--eui-schematic-selected);
  vector-effect: non-scaling-stroke;
  stroke-width: 1.5;
  pointer-events: none;
}
.sch-wire-preview polyline {
  fill: none;
  stroke: var(--eui-schematic-selected);
  stroke-dasharray: 4 4;
  vector-effect: non-scaling-stroke;
  stroke-width: 1.5;
  pointer-events: none;
}
.sch-box {
  fill: color-mix(in srgb, var(--eui-schematic-selected) 12%, transparent);
  stroke: var(--eui-schematic-selected);
}
</style>

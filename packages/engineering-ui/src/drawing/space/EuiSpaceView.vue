<!-- SPDX-License-Identifier: MIT -->
<!-- A 3D view on a plain canvas with a parallel projection: a ground area with
     grid and axes, and layers that the host draws below the ground, above it
     and on top. The user turns it by dragging, moves it with the right or
     middle button or the wheel, zooms with Ctrl and the wheel, and fits it
     with F. A click is handed to the host, which knows what lies there.
     Everything lies in layers one above the other, so drawing them from the
     far one to the near one needs no graphics card; seen from below the
     ground the order is the other way round. -->
<template>
  <div
    ref="host"
    class="eui-space"
    tabindex="0"
    role="img"
    :aria-label="label"
    :aria-describedby="hintId"
    :style="{ cursor: drag?.moved ? 'grabbing' : (cursor ?? 'grab') }"
    :data-camera="[camera.yaw, camera.pitch, camera.scale, camera.tx, camera.ty].map((v) => v.toFixed(4)).join()"
    @keydown="onKey"
    @wheel.prevent="onWheel"
    @pointerdown="onPointerDown"
    @pointermove="onPointerMove"
    @pointerup="onPointerUp"
    @pointercancel="drag = null"
    @pointerleave="emit('pointer', null)"
    @contextmenu.prevent
  >
    <canvas ref="canvas" class="eui-space__canvas" aria-hidden="true" />
    <slot :camera="camera" :width="size.width" :height="size.height" />
    <p :id="hintId" class="eui-space__hint">{{ hint }}</p>
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, shallowRef, useId, watch } from "vue";
import type { EuiPoint } from "../viewport";
import { fitCamera, fromBelow, turnAbout, zoomCamera, type EuiCamera, type EuiPoint3 } from "./camera";
import { drawGroundAxes, drawGroundFill, drawGroundGrid, type EuiGroundArea } from "./ground";

/** What the host draws: below the ground, on or above it, or on top of everything (such as the selection). */
export interface EuiSpaceLayer {
  id: string;
  level: "below" | "above" | "top";
  draw: (context: CanvasRenderingContext2D, camera: EuiCamera) => void;
}

export interface EuiSpaceViewProps {
  /** Ground area in world units: [x0, y0, x1, y1]. */
  area: EuiGroundArea;
  layers: EuiSpaceLayer[];
  /** Lowest and highest z of the content, for fitting the view and the depth axis. */
  depth?: number;
  height?: number;
  /** Faint filling of the ground; it veils what is below it. */
  groundFill?: boolean;
  grid?: boolean;
  axes?: boolean;
  /** Unit of the axes. */
  unit?: string;
  label?: string;
  hint?: string;
  /** Cursor while nothing is dragged (the host sets "pointer" over an item). */
  cursor?: string;
  /** Pixels at the right that panels of the host cover; a fitted view stays beside them. */
  inset?: number;
  /** Zoom ratio of one step, and the limits of the scale (px per unit). */
  zoomStep?: number;
  minScale?: number;
  maxScale?: number;
  /** Changes when the colours of the theme change, so that the view is drawn again. */
  theme?: unknown;
}

const props = withDefaults(defineProps<EuiSpaceViewProps>(), {
  depth: 0,
  height: 0,
  groundFill: true,
  grid: true,
  axes: true,
  unit: "m",
  label: "3D view",
  hint: "Click to select · drag to turn · right or middle drag to move · Ctrl+wheel to zoom",
  cursor: undefined,
  inset: 0,
  zoomStep: 1.2,
  minScale: 0.01,
  maxScale: 1e5,
  theme: undefined,
});
const emit = defineEmits<{
  /** Pointer on the view (px from its upper left corner) while nothing is dragged; null when it leaves. */
  pointer: [at: EuiPoint | null];
  /** A click without a drag; `toggle`: with Ctrl, Shift or Meta. */
  select: [at: EuiPoint, toggle: boolean];
  /** A key the view does not use itself (Escape, Delete, ...). */
  key: [event: KeyboardEvent];
}>();
const camera = defineModel<EuiCamera>("camera", {
  default: () => ({ yaw: -0.5, pitch: 0.6, scale: 50, tx: 0, ty: 0 }),
});

const hintId = useId();
const host = ref<HTMLElement | null>(null);
const canvas = ref<HTMLCanvasElement | null>(null);
const size = shallowRef({ width: 800, height: 600 });
const drag = shallowRef<{ x: number; y: number; pan: boolean; button: number; moved: boolean } | null>(null);
let wheelZoom = 0;

// -- Drawing ----------------------------------------------------------------------------

let frame = 0;
function redraw() {
  if (!frame)
    frame = requestAnimationFrame(() => {
      frame = 0;
      draw();
    });
}

/** The value of a design token. */
function token(style: CSSStyleDeclaration, name: string): string {
  return style.getPropertyValue(name).trim();
}

function draw() {
  const element = canvas.value;
  const context = element?.getContext("2d");
  if (!element || !context || !host.value) return;
  const ratio = window.devicePixelRatio || 1;
  const { width, height } = size.value;
  element.width = Math.round(width * ratio);
  element.height = Math.round(height * ratio);
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  const style = getComputedStyle(host.value);
  const view = camera.value;
  const ground = {
    area: props.area,
    fill: props.groundFill,
    grid: props.grid,
    axes: props.axes,
    depth: props.depth,
    unit: props.unit,
  };
  context.fillStyle = token(style, "--eui-schematic-background");
  context.fillRect(0, 0, width, height);
  context.lineJoin = context.lineCap = "round";

  // Step 1: the grid first, so that it never covers what is drawn
  layer(context, () => {
    context.strokeStyle = token(style, "--eui-border");
    context.lineWidth = 0.6;
    drawGroundGrid(context, view, ground);
  });
  // Step 2: below the ground, the ground, above it; from below in the other order
  const below = props.layers.filter((item) => item.level === "below");
  const above = props.layers.filter((item) => item.level === "above");
  const order: (() => void)[] = [
    ...below.map((item) => () => item.draw(context, view)),
    () => {
      context.fillStyle = token(style, "--eui-schematic-grid");
      context.strokeStyle = token(style, "--eui-schematic-inactive");
      context.lineWidth = 0.7;
      drawGroundFill(context, view, ground);
    },
    ...above.map((item) => () => item.draw(context, view)),
  ];
  for (const step of fromBelow(view) ? order.reverse() : order) layer(context, step);
  // Step 3: on top of everything, and the axes
  for (const item of props.layers.filter((entry) => entry.level === "top"))
    layer(context, () => item.draw(context, view));
  layer(context, () =>
    drawGroundAxes(context, view, ground, { text: token(style, "--eui-text"), font: style.fontFamily }),
  );
}

/** Draws one layer with its own canvas state. */
function layer(context: CanvasRenderingContext2D, paint: () => void) {
  context.save();
  paint();
  context.restore();
}

watch(
  () => [
    props.layers,
    props.area,
    props.groundFill,
    props.grid,
    props.axes,
    props.depth,
    props.theme,
    camera.value,
    size.value,
  ],
  redraw,
  { flush: "post" },
);

// -- View ---------------------------------------------------------------------------------

/** The view of the last fit. */
let fitted: EuiCamera | null = null;
/** Fits the ground area and the content from `depth` to `height` into the view, beside the inset. */
function fit() {
  const [x0, y0, x1, y1] = props.area;
  const points = [props.depth, props.height].flatMap((z): EuiPoint3[] => [
    [x0, y0, z],
    [x1, y0, z],
    [x1, y1, z],
    [x0, y1, z],
  ]);
  const { width, height } = size.value;
  camera.value = fitCamera(camera.value, points, width > 2 * props.inset ? width - props.inset : width, height);
  fitted = camera.value;
}
// A panel over the view was opened or closed: content that was not moved since the last fit is fitted beside it
watch(
  () => props.inset,
  () => camera.value === fitted && fit(),
);

function zoomAt(direction: 1 | -1, at: EuiPoint) {
  const view = camera.value;
  const scale = Math.min(props.maxScale, Math.max(props.minScale, view.scale * props.zoomStep ** direction));
  camera.value = zoomCamera(view, scale / view.scale, at);
}
const zoomStepped = (direction: 1 | -1) => zoomAt(direction, { x: size.value.width / 2, y: size.value.height / 2 });

function move(dx: number, dy: number) {
  camera.value = { ...camera.value, tx: camera.value.tx + dx, ty: camera.value.ty + dy };
}

/** Turns the view about the middle of the ground area. */
function turn(yaw: number, pitch: number) {
  const [x0, y0, x1, y1] = props.area;
  camera.value = turnAbout(camera.value, [(x0 + x1) / 2, (y0 + y1) / 2, 0], yaw, pitch);
}

function local(event: { clientX: number; clientY: number }): EuiPoint {
  const rect = host.value!.getBoundingClientRect();
  return { x: event.clientX - rect.left, y: event.clientY - rect.top };
}

function onWheel(event: WheelEvent) {
  if (event.ctrlKey || event.metaKey) {
    wheelZoom += event.deltaY;
    if (Math.abs(wheelZoom) < 40) return;
    zoomAt(wheelZoom < 0 ? 1 : -1, local(event));
    wheelZoom = 0;
  } else if (event.shiftKey) move(-(event.deltaY || event.deltaX), 0);
  else move(-event.deltaX, -event.deltaY);
}

function onPointerDown(event: PointerEvent) {
  host.value?.focus({ preventScroll: true });
  host.value?.setPointerCapture?.(event.pointerId);
  const pan = event.button !== 0 || event.shiftKey;
  drag.value = { x: event.clientX, y: event.clientY, pan, button: event.button, moved: false };
}
function onPointerMove(event: PointerEvent) {
  const start = drag.value;
  if (!start) {
    emit("pointer", local(event));
    return;
  }
  const dx = event.clientX - start.x;
  const dy = event.clientY - start.y;
  // A small movement is still a click
  if (!start.moved && Math.hypot(dx, dy) < 4) return;
  emit("pointer", null);
  drag.value = { ...start, x: event.clientX, y: event.clientY, moved: true };
  if (start.pan) move(dx, dy);
  else turn(dx * 0.008, dy * 0.008);
}
function onPointerUp(event: PointerEvent) {
  host.value?.releasePointerCapture?.(event.pointerId);
  const start = drag.value;
  drag.value = null;
  emit("pointer", local(event));
  if (start && !start.moved && start.button === 0)
    emit("select", local(event), event.ctrlKey || event.metaKey || event.shiftKey);
}

const TURNS: Record<string, [number, number]> = {
  ArrowLeft: [-0.1, 0],
  ArrowRight: [0.1, 0],
  ArrowUp: [0, -0.08],
  ArrowDown: [0, 0.08],
};
function onKey(event: KeyboardEvent) {
  if (event.ctrlKey || event.metaKey || event.altKey) return emit("key", event);
  const step = TURNS[event.key];
  if (step) turn(...step);
  else if (event.key === "+" || event.key === "=") zoomStepped(1);
  else if (event.key === "-") zoomStepped(-1);
  else if (["f", "F", "0"].includes(event.key)) fit();
  else return emit("key", event);
  event.preventDefault();
}

let observer: ResizeObserver | null = null;
onMounted(() => {
  const el = host.value!;
  const measure = () => (size.value = { width: el.clientWidth || 800, height: el.clientHeight || 600 });
  measure();
  fit();
  observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
  observer?.observe(el);
  redraw();
});
onBeforeUnmount(() => {
  observer?.disconnect();
  cancelAnimationFrame(frame);
});

defineExpose({ fit, zoomStep: zoomStepped, focus: () => host.value?.focus({ preventScroll: true }) });
</script>

<style scoped>
.eui-space {
  position: relative;
  flex: 1;
  min-height: 0;
  overflow: hidden;
  outline: none;
  touch-action: none;
}
.eui-space:focus-visible {
  box-shadow: inset 0 0 0 2px var(--eui-focus-ring);
}
.eui-space__canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
.eui-space__hint {
  position: absolute;
  bottom: var(--eui-space-2);
  left: var(--eui-space-3);
  margin: 0;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
  pointer-events: none;
}
</style>

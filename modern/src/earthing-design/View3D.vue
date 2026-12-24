<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- 3D view of an earthing layout (ADR 0080): electrodes below the ground,
     outlines on it, the elements of the calculation, and a voltage map as a
     surface above it. For viewing only; the plan is where things are drawn.
     It is drawn on a plain canvas: the ground is always between the eye and
     the electrodes, so drawing from the bottom up needs no graphics card. -->
<template>
  <div
    ref="host"
    class="space"
    tabindex="0"
    role="img"
    :aria-label="`3D view of ${layout.name}`"
    :aria-describedby="hintId"
    data-testid="earthing-3d"
    :data-camera="`${camera.yaw.toFixed(3)},${camera.pitch.toFixed(3)},${camera.scale.toFixed(3)}`"
    @keydown="onKey"
    @wheel.prevent="onWheel"
    @pointerdown="onPointerDown"
    @pointermove="onPointerMove"
    @pointerup="drag = null"
    @pointercancel="drag = null"
    @contextmenu.prevent
  >
    <canvas ref="canvas" class="space__canvas" aria-hidden="true" />
    <p :id="hintId" class="space__hint">Drag to turn · right or middle drag to move · Ctrl+wheel to zoom</p>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, useId, watch } from "vue";
import type { MapPicture } from "./mapPicture";
import { FULL_SCALE, networkColor, steppedScale, ZOOM_LIMITS } from "./plan";
import { fitPoints, project, surface, turn, type Camera, type Point3 } from "./space";
import type { ElementMesh, LayoutDetail } from "./types";

const props = defineProps<{
  layout: LayoutDetail;
  picture: MapPicture | null;
  /** Elements of the calculation; null shows the electrodes alone. */
  mesh: ElementMesh | null;
  dark: boolean;
}>();
const emit = defineEmits<{ zoom: [value: number] }>();

const hintId = useId();
const host = ref<HTMLElement | null>(null);
const canvas = ref<HTMLCanvasElement | null>(null);
const size = shallowRef({ width: 800, height: 600 });
const camera = shallowRef<Camera>({ yaw: -0.5, pitch: 0.6, scale: 50, tx: 0, ty: 0 });
const drag = shallowRef<{ x: number; y: number; pan: boolean } | null>(null);
let wheelZoom = 0;

/** Area shown on the ground (m). */
const area = computed(() => {
  const map = props.picture?.map;
  if (map) return [map.x0, map.y0, map.x0 + (map.nx - 1) * map.spacing, map.y0 + (map.ny - 1) * map.spacing] as const;
  const [x0, y0, x1, y1] = props.layout.extent ?? [0, 0, 10, 6];
  return [x0 - 2, y0 - 2, x1 + 2, y1 + 2] as const;
});
const surfaceHeight = computed(() => 0.25 * Math.max(area.value[2] - area.value[0], area.value[3] - area.value[1]));

// -- Drawing --------------------------------------------------------------------------

let frame = 0;
function redraw() {
  if (!frame)
    frame = requestAnimationFrame(() => {
      frame = 0;
      draw();
    });
}

/** The value of a design token; "var(--name)" and "--name" are accepted. */
function color(style: CSSStyleDeclaration, token: string): string {
  return style.getPropertyValue(token.replace(/^var\(|\)$/g, "")).trim();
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
  const at = (point: Point3) => project(view, point);
  const line = (points: Point3[], close = false) => {
    context.beginPath();
    points.forEach((point, index) => {
      const { x, y } = at(point);
      if (index) context.lineTo(x, y);
      else context.moveTo(x, y);
    });
    if (close) context.closePath();
  };
  context.fillStyle = color(style, "--eui-schematic-background");
  context.fillRect(0, 0, width, height);
  context.lineJoin = context.lineCap = "round";

  // Step 1: electrodes, below the ground
  context.lineWidth = props.mesh ? 1.2 : 2.5;
  for (const item of props.layout.electrodes) {
    context.strokeStyle = context.fillStyle = color(style, networkColor(props.layout, item.network));
    for (const [x1, y1, z1, x2, y2, z2] of item.shape.lines) {
      line([
        [x1, y1, z1],
        [x2, y2, z2],
      ]);
      context.stroke();
    }
    for (const corners of item.shape.plates) {
      line(corners, true);
      context.globalAlpha = 0.35;
      context.fill();
      context.globalAlpha = 1;
      context.stroke();
    }
  }

  // Step 2: elements, darker where more current flows into the soil
  if (props.mesh) {
    const { loc, current, network } = props.mesh;
    const highest = current ? Math.max(...current) : 0;
    const hue = color(style, "--eui-text");
    loc.forEach((place, index) => {
      const { x, y } = at(place);
      context.fillStyle =
        current && highest > 0 ? hue : color(style, networkColor(props.layout, network[index] ?? null));
      context.globalAlpha = current && highest > 0 ? 0.15 + (0.85 * current[index]!) / highest : 1;
      context.beginPath();
      context.arc(x, y, 3.2, 0, 2 * Math.PI);
      context.fill();
    });
    context.globalAlpha = 1;
  }

  // Step 3: the ground with a grid, and the outlines on it
  const [x0, y0, x1, y1] = area.value;
  const ground: Point3[] = [
    [x0, y0, 0],
    [x1, y0, 0],
    [x1, y1, 0],
    [x0, y1, 0],
  ];
  line(ground, true);
  context.fillStyle = color(style, "--eui-schematic-grid");
  context.globalAlpha = 0.35;
  context.fill();
  context.globalAlpha = 1;
  context.lineWidth = 0.7;
  context.strokeStyle = color(style, "--eui-border");
  const step = [1, 5, 10, 50, 100].find((value) => (x1 - x0 + y1 - y0) / value <= 60) ?? 500;
  for (let x = Math.ceil(x0 / step) * step; x <= x1; x += step) {
    line([
      [x, y0, 0],
      [x, y1, 0],
    ]);
    context.stroke();
  }
  for (let y = Math.ceil(y0 / step) * step; y <= y1; y += step) {
    line([
      [x0, y, 0],
      [x1, y, 0],
    ]);
    context.stroke();
  }
  context.lineWidth = 1.6;
  for (const item of props.layout.outlines) {
    context.strokeStyle = context.fillStyle = color(style, networkColor(props.layout, item.network));
    context.setLineDash(item.kind === "fence" ? [10, 3, 2, 3] : item.kind === "area" ? [5, 4] : []);
    line(
      item.points.map(([x, y]): Point3 => [x, y, 0]),
      item.kind !== "fence",
    );
    context.stroke();
  }
  context.setLineDash([]);

  // Step 4: the voltage above the ground
  const picture = props.picture;
  if (picture) {
    context.lineWidth = 0.5;
    context.globalAlpha = 0.82;
    for (const piece of surface(picture.map, picture.values, surfaceHeight.value, view)) {
      const band = picture.bands.find((item) => item.to === null || piece.value <= item.to) ?? picture.bands.at(-1)!;
      context.fillStyle = context.strokeStyle = band.color;
      line(piece.corners, true);
      context.fill();
      context.stroke();
    }
    context.globalAlpha = 1;
  }

  // Step 5: directions of x and y
  context.fillStyle = color(style, "--eui-text");
  context.font = `12px ${style.fontFamily}`;
  for (const [text, point] of [
    ["X", [x1, y0, 0]],
    ["Y", [x0, y1, 0]],
  ] as [string, Point3][]) {
    const { x, y } = at(point);
    context.fillText(text, x + 6, y + 4);
  }
}

watch(() => [props.layout, props.picture, props.mesh, props.dark, camera.value, size.value], redraw, {
  flush: "post",
});
watch(camera, (value) => emit("zoom", value.scale / 1000 / FULL_SCALE));

// -- View ------------------------------------------------------------------------------

function fit() {
  const [x0, y0, x1, y1] = area.value;
  const lowest = Math.min(0, ...props.layout.electrodes.flatMap((e) => e.shape.lines.map((l) => Math.min(l[2], l[5]))));
  const highest = props.picture ? surfaceHeight.value : 0;
  const points = [lowest, highest].flatMap((z): Point3[] => [
    [x0, y0, z],
    [x1, y0, z],
    [x1, y1, z],
    [x0, y1, z],
  ]);
  camera.value = fitPoints(camera.value, points, size.value.width, size.value.height);
}

function zoomTo(direction: 1 | -1, x: number, y: number) {
  const view = camera.value;
  // The same steps as on the plan, whose unit is 1 mm
  const scale = Math.min(ZOOM_LIMITS.max, steppedScale(view.scale / 1000, direction)) * 1000;
  const factor = scale / view.scale;
  camera.value = { ...view, scale, tx: x + (view.tx - x) * factor, ty: y + (view.ty - y) * factor };
}
const zoomStep = (direction: 1 | -1) => zoomTo(direction, size.value.width / 2, size.value.height / 2);

function move(dx: number, dy: number) {
  camera.value = { ...camera.value, tx: camera.value.tx + dx, ty: camera.value.ty + dy };
}

function onWheel(event: WheelEvent) {
  if (event.ctrlKey || event.metaKey) {
    wheelZoom += event.deltaY;
    if (Math.abs(wheelZoom) < 40) return;
    const rect = host.value!.getBoundingClientRect();
    zoomTo(wheelZoom < 0 ? 1 : -1, event.clientX - rect.left, event.clientY - rect.top);
    wheelZoom = 0;
  } else if (event.shiftKey) move(-(event.deltaY || event.deltaX), 0);
  else move(-event.deltaX, -event.deltaY);
}

function onPointerDown(event: PointerEvent) {
  host.value?.focus({ preventScroll: true });
  host.value?.setPointerCapture?.(event.pointerId);
  drag.value = { x: event.clientX, y: event.clientY, pan: event.button !== 0 || event.shiftKey };
}
function onPointerMove(event: PointerEvent) {
  const start = drag.value;
  if (!start) return;
  const dx = event.clientX - start.x;
  const dy = event.clientY - start.y;
  drag.value = { ...start, x: event.clientX, y: event.clientY };
  if (start.pan) move(dx, dy);
  else turnAbout(dx * 0.008, dy * 0.008);
}

/** Turns the view about the middle of the ground area. */
function turnAbout(yaw: number, pitch: number) {
  const [x0, y0, x1, y1] = area.value;
  const middle: Point3 = [(x0 + x1) / 2, (y0 + y1) / 2, 0];
  const before = project(camera.value, middle);
  const next = turn(camera.value, yaw, pitch);
  const after = project(next, middle);
  camera.value = { ...next, tx: next.tx + before.x - after.x, ty: next.ty + before.y - after.y };
}

const TURNS: Record<string, [number, number]> = {
  ArrowLeft: [-0.1, 0],
  ArrowRight: [0.1, 0],
  ArrowUp: [0, -0.08],
  ArrowDown: [0, 0.08],
};
function onKey(event: KeyboardEvent) {
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  const step = TURNS[event.key];
  if (step) turnAbout(...step);
  else if (event.key === "+" || event.key === "=") zoomStep(1);
  else if (event.key === "-") zoomStep(-1);
  else if (["f", "F", "0"].includes(event.key)) fit();
  else return;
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
// The first map needs room above the ground
watch(
  () => !!props.picture,
  (shown) => shown && fit(),
);

defineExpose({ fit, zoomStep, focus: () => host.value?.focus({ preventScroll: true }) });
</script>

<style scoped>
.space {
  position: relative;
  flex: 1;
  min-height: 0;
  overflow: hidden;
  outline: none;
  cursor: grab;
  touch-action: none;
}
.space:active {
  cursor: grabbing;
}
.space:focus-visible {
  box-shadow: inset 0 0 0 2px var(--eui-focus-ring);
}
.space__canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
.space__hint {
  position: absolute;
  bottom: var(--eui-space-2);
  left: var(--eui-space-3);
  margin: 0;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
  pointer-events: none;
}
</style>

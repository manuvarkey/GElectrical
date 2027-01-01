<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Plan of an earthing layout (ADR 0080): electrodes, outlines and the
     voltage map, seen from above. Pointer and key input become intents that
     the workbench sends as backend commands; the layout that comes back is
     the only committed geometry. Pan, zoom, selection and placing work as on
     the schematic (SchematicView.vue). -->
<template>
  <div
    ref="host"
    class="plan"
    :class="{ 'plan--panning': gesture?.kind === 'pan' && gesture.moved, 'plan--crosshair': tool.mode !== 'select' }"
    tabindex="0"
    role="application"
    :aria-label="`Plan of ${layout.name}, ${layout.electrodes.length} electrodes, ${layout.outlines.length} outlines`"
    aria-roledescription="plan editor"
    :aria-describedby="hintId"
    :data-tool="tool.mode"
    :data-view="`${view.scale},${view.tx},${view.ty}`"
    data-testid="earthing-plan"
    @keydown="onKey"
    @keyup="onKeyUp"
    @wheel.prevent="onWheel"
    @pointerdown="onPointerDown"
    @pointermove="onPointerMove"
    @pointerup="onPointerUp"
    @pointerleave="onLeave"
    @dblclick="onDoubleClick"
    @contextmenu.prevent
  >
    <svg class="plan__svg" :width="size.width" :height="size.height">
      <defs>
        <pattern :id="`${uid}-grid`" :width="grid" :height="grid" patternUnits="userSpaceOnUse">
          <path :d="`M ${grid} 0 H 0 V ${grid}`" class="plan__grid" :stroke-width="0.7 / view.scale" />
        </pattern>
        <pattern :id="`${uid}-major`" :width="major" :height="major" patternUnits="userSpaceOnUse">
          <path
            :d="`M ${major} 0 H 0 V ${major}`"
            class="plan__grid plan__grid--major"
            :stroke-width="0.9 / view.scale"
          />
        </pattern>
        <pattern
          v-for="item in hatches.values()"
          :id="item.id"
          :key="item.id"
          :width="9 / view.scale"
          :height="9 / view.scale"
          patternUnits="userSpaceOnUse"
          :patternTransform="`rotate(${-item.angle})`"
        >
          <path
            :d="`M 0 ${4.5 / view.scale} H ${9 / view.scale}`"
            class="plan__hatch"
            :style="{ stroke: item.color }"
            :stroke-width="0.9 / view.scale"
          />
        </pattern>
      </defs>
      <g :transform="viewportTransform(view)">
        <!-- Colour bands: each covers the higher ones too, which are drawn over it -->
        <g v-if="picture" class="plan__map" transform="scale(1 -1)" data-testid="earthing-map">
          <path v-for="band in picture.bands" :key="band.from" :d="band.path" :fill="band.color" fill-rule="evenodd" />
          <template v-if="lines">
            <path v-for="line in picture.map.lines" :key="line.value" :d="line.path" class="plan__contour" />
          </template>
        </g>
        <template v-if="gridShown">
          <rect v-bind="visible" :fill="`url(#${uid}-grid)`" class="plan__passive" />
          <rect v-bind="visible" :fill="`url(#${uid}-major)`" class="plan__passive" />
        </template>
        <path
          class="plan__axis"
          :d="`M ${visible.x} 0 H ${visible.x + visible.width} M 0 ${visible.y} V ${visible.y + visible.height}`"
        />
        <g role="list" aria-label="Outlines">
          <g
            v-for="item in outlineItems"
            :key="item.uid"
            class="plan__item plan__outline"
            :class="[`plan__outline--${item.kind}`, { 'plan__item--selected': selectedSet.has(item.uid) }]"
            :style="{ color: item.color }"
            :data-id="item.uid"
            role="listitem"
            :aria-label="item.name"
            :aria-selected="selectedSet.has(item.uid)"
          >
            <template v-if="item.closed && !plain">
              <path class="plan__outline-fill" :d="item.path" />
              <!-- Faint hatching in the colour of the line -->
              <path v-for="id in item.hatch" :key="id" class="plan__passive" :d="item.path" :fill="`url(#${id})`" />
            </template>
            <path class="plan__hit" :d="item.path" />
            <path class="plan__halo" :d="item.path" />
            <path class="plan__outline-line" :class="{ plan__fence: !item.closed }" :d="item.path" />
            <!-- A fence: short marks across it for its posts -->
            <path v-if="item.ticks" class="plan__outline-line" :d="item.ticks" />
          </g>
        </g>
        <!-- Backfill under all electrodes. Over a map it is left out, as it would hide the colours -->
        <g v-if="!picture" class="plan__passive" data-testid="backfill">
          <path
            v-for="item in electrodeItems.filter((e) => e.backfill)"
            :key="item.uid"
            class="plan__backfill"
            :d="item.backfill"
          />
        </g>
        <g role="list" aria-label="Electrodes">
          <g
            v-for="item in electrodeItems"
            :key="item.uid"
            class="plan__item"
            :class="{ 'plan__item--selected': selectedSet.has(item.uid) }"
            :style="{ color: item.color }"
            :data-id="item.uid"
            :data-type="item.type"
            role="listitem"
            :aria-label="item.label"
            :data-tooltip="item.label"
            :aria-selected="selectedSet.has(item.uid)"
          >
            <path class="plan__hit" :d="item.path" />
            <path class="plan__halo" :d="item.path" />
            <!-- Over a map a line of the background keeps the conductor apart from the colours -->
            <path v-if="picture" class="plan__casing" :d="item.path" />
            <path class="plan__conductor" :d="item.path" />
            <template v-for="(dot, i) in item.shape.dots" :key="i">
              <circle class="plan__hit-dot" :cx="dot.x" :cy="dot.y" :r="9 / view.scale" />
              <circle
                class="plan__dot"
                :cx="dot.x"
                :cy="dot.y"
                :r="(selectedSet.has(item.uid) ? 6 : 4.5) / view.scale"
              />
            </template>
            <!-- A vertical plate is only a short line from above: a square marks it, also over a strip -->
            <g
              v-for="(plate, i) in item.plates"
              :key="`plate-${i}`"
              :transform="`translate(${plate.x} ${plate.y}) rotate(${plate.angle}) scale(${1 / view.scale})`"
            >
              <rect class="plan__plate" x="-6" y="-6" width="12" height="12" />
              <path class="plan__plate" d="M -6 0 H 6" />
            </g>
          </g>
        </g>
        <!-- Lines kept for the report, other than the one shown -->
        <g class="plan__passive plan__lines" data-testid="kept-lines">
          <template v-for="item in keptLines" :key="item.uid">
            <path :d="path(item.points)" />
            <text
              class="plan__label"
              :x="item.points[0]!.x + 6 / view.scale"
              :y="item.points[0]!.y - 6 / view.scale"
              :font-size="11 / view.scale"
              :stroke-width="3 / view.scale"
            >
              {{ item.name }}
            </text>
          </template>
        </g>
        <g v-if="profileLine" class="plan__passive plan__profile" data-testid="profile-line">
          <path :d="path(profileLine.map(toWorld))" />
          <template v-for="(end, index) in profileLine.map(toWorld)" :key="index">
            <circle :cx="end.x" :cy="end.y" :r="3.5 / view.scale" />
            <text
              class="plan__label"
              :x="end.x + 7 / view.scale"
              :y="end.y - 7 / view.scale"
              :font-size="12 / view.scale"
              :stroke-width="3 / view.scale"
            >
              {{ index ? "B" : "A" }}
            </text>
          </template>
        </g>
        <g v-if="maximum" class="plan__passive plan__maximum" data-testid="earthing-maximum">
          <path
            :d="`M ${maximum.x - 7 / view.scale} ${maximum.y} H ${maximum.x + 7 / view.scale} M ${maximum.x} ${maximum.y - 7 / view.scale} V ${maximum.y + 7 / view.scale}`"
          />
        </g>
        <g v-if="ghost" class="plan__ghost plan__passive" :data-testid="tool.mode === 'move' ? 'moving' : 'floating'">
          <g :transform="`translate(${ghost.dx} ${ghost.dy})`">
            <path :d="ghost.path" />
            <circle v-for="(dot, i) in ghost.dots" :key="i" :cx="dot.x" :cy="dot.y" :r="4.5 / view.scale" />
          </g>
        </g>
        <g v-if="tool.mode === 'draw'" class="plan__ghost plan__passive" data-testid="drawing">
          <path :d="path(drawn, tool.what === 'outline' && tool.kind !== 'fence')" />
          <circle v-for="(dot, i) in drawn" :key="i" :cx="dot.x" :cy="dot.y" :r="3 / view.scale" />
          <text
            v-if="drawnLength"
            class="plan__label"
            :x="pointer!.x + 12 / view.scale"
            :y="pointer!.y - 12 / view.scale"
            :font-size="12 / view.scale"
            :stroke-width="3 / view.scale"
          >
            {{ drawnLength }}
          </text>
        </g>
        <circle
          v-if="tool.mode !== 'select' && pointer"
          class="plan__cursor plan__passive"
          :cx="pointer.x"
          :cy="pointer.y"
          :r="4 / view.scale"
        />
        <rect v-if="box" class="plan__box plan__passive" v-bind="box" />
      </g>
    </svg>
    <ViewBadges :items="badges" />
    <!-- Distances in metres along the upper and the left edge -->
    <svg
      class="plan__scales"
      :width="size.width"
      :height="size.height"
      aria-hidden="true"
      data-testid="distance-scales"
    >
      <rect class="plan__scale" :width="size.width" :height="SCALE" />
      <rect class="plan__scale" :width="SCALE" :height="size.height" />
      <path class="plan__scale-marks" :d="scales.path" />
      <text v-for="mark in scales.x" :key="`x${mark.text}`" :x="mark.at + 3" :y="11">{{ mark.text }}</text>
      <text v-for="mark in scales.y" :key="`y${mark.text}`" :transform="`translate(11 ${mark.at - 3}) rotate(-90)`">
        {{ mark.text }}
      </text>
      <path v-if="pointer" class="plan__scale-pointer" :d="pointerMarks" />
      <rect class="plan__scale" :width="SCALE" :height="SCALE" />
      <text :x="SCALE / 2" :y="14" text-anchor="middle">m</text>
    </svg>
    <p :id="hintId" class="eui-visually-hidden">
      Click selects, Shift or Ctrl click adds to the selection, drag on empty space selects by box. Drag an item to pick
      it up, then click to put it down. Enter finishes a strip or an outline, Backspace removes its last point, R turns
      a plate or a mesh and Escape cancels. Delete removes the selection, Shift with arrow keys moves it by one grid
      step. Square brackets step through the items; arrow keys scroll; Ctrl with the mouse wheel zooms.
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, useId, watch } from "vue";
import {
  fitRect,
  itemsInBox,
  panBy,
  rectFromPoints,
  screenToWorld,
  updateSelection,
  viewportTransform,
  visibleWorldRect,
  worldToScreen,
  zoomAt,
  type EuiPoint,
  type EuiRect,
  type EuiViewport,
} from "@kavilgroup/engineering-ui/drawing";
import { layoutBadges } from "./badges";
import ViewBadges from "./ViewBadges.vue";
import {
  bounds,
  fenceTicks,
  FULL_SCALE,
  gridStep,
  majorStep,
  networkColor,
  outlineLineColor,
  path,
  planShape,
  scaleMarks,
  backfillPath,
  shapePath,
  shapePoints,
  snapped,
  snapTargets,
  steppedScale,
  straight,
  toPlan,
  toWorld,
  valueAt,
  ZOOM_LIMITS,
  type PlanTool,
} from "./plan";
import type { MapPicture } from "./mapPicture";
import type { FloatingElectrode, LayoutDetail, OutlineStyle, PlanPoint } from "./types";

const props = defineProps<{
  layout: LayoutDetail;
  floating: FloatingElectrode | null;
  /** Voltage map with its colours; null shows the plan alone. */
  picture: MapPicture | null;
  styles: OutlineStyle[];
  /** Outlines as thin lines only, without filling, fence posts and names. */
  plain: boolean;
  /** Line of the voltages along it, from A to B; null without one. */
  profileLine: [PlanPoint, PlanPoint] | null;
  /** Contour lines of the map. */
  lines: boolean;
  gridShown: boolean;
  /** Pixels at the right that panels cover. */
  inset: number;
  initialView: EuiViewport | null;
}>();
const selection = defineModel<string[]>("selection", { required: true });
const tool = defineModel<PlanTool>("tool", { required: true });
const emit = defineEmits<{
  pointer: [point: PlanPoint | null, value: number | null];
  view: [view: EuiViewport];
  place: [point: PlanPoint, again: boolean];
  finish: [points: PlanPoint[]];
  drop: [uids: string[], dx: number, dy: number, copy: boolean];
  delete: [];
  rotate: [];
}>();

const uid = useId();
const hintId = `${uid}-hint`;
const host = ref<HTMLElement | null>(null);
const size = shallowRef({ width: 800, height: 600 });
const view = shallowRef<EuiViewport>({ scale: FULL_SCALE, tx: 0, ty: 0 });
const grid = computed(() => gridStep(view.value.scale));
const major = computed(() => majorStep(grid.value));
const visible = computed(() => visibleWorldRect(view.value, size.value.width, size.value.height));

type Gesture =
  | { kind: "pan"; x: number; y: number; button: number; moved: boolean }
  | { kind: "drag"; uid: string; start: EuiPoint }
  | { kind: "box"; start: EuiPoint; toggle: boolean; moved: boolean };
const gesture = shallowRef<Gesture | null>(null);
const box = shallowRef<EuiRect | null>(null);
/** Snapped place of the pointer; null while it is outside. */
const pointer = shallowRef<EuiPoint | null>(null);
const spaceDown = ref(false);
let wheelZoom = 0;

// -- What is drawn ------------------------------------------------------------------

const selectedSet = computed(() => new Set(selection.value));
/** Over a map all electrodes have the text colour: the colours of the networks would mix with those of the map. */
const colorOf = (network: string | null) =>
  props.picture ? "var(--eui-schematic-normal)" : networkColor(props.layout, network);

/** Conductors first: plates and rods are drawn over them. */
const ORDER: Record<string, number> = { plate: 1, rod: 2 };
const electrodeItems = computed(() =>
  [...props.layout.electrodes]
    .sort((a, b) => (ORDER[a.type] ?? 0) - (ORDER[b.type] ?? 0))
    .map((item) => {
      const shape = planShape(item.shape);
      const network = props.layout.networks.find((n) => n.uid === item.network)?.name ?? "";
      return {
        uid: item.uid,
        type: item.type,
        network: item.network,
        shape,
        path: shapePath(shape),
        backfill: backfillPath(item.shape),
        bounds: bounds(shapePoints(shape)),
        plates: shape.polygons.map((corners) => ({
          x: corners.reduce((sum, p) => sum + p.x, 0) / corners.length,
          y: corners.reduce((sum, p) => sum + p.y, 0) / corners.length,
          angle: -Number(item.values.angle ?? 0),
        })),
        color: colorOf(item.network),
        label: `${item.title}, ${network}`,
      };
    }),
);

/** Colour of the line of an outline. */
const lineColor = (item: { kind: string; network: string | null }) =>
  outlineLineColor(props.layout, item, props.plain || !!props.picture);
/** Hatching of the outlines: one pattern for each direction and colour, as a pattern does not take the colour of
 * the shape that uses it. */
const hatches = computed(() => {
  const found = new Map<string, { id: string; angle: number; color: string }>();
  for (const item of props.layout.outlines) {
    const color = lineColor(item);
    for (const angle of props.styles.find((style) => style.kind === item.kind)?.hatch ?? []) {
      const key = `${angle}|${color}`;
      if (!found.has(key)) found.set(key, { id: `${uid}-hatch-${found.size}`, angle, color });
    }
  }
  return found;
});

/** Lines of the layout kept for the report, without the one that is shown. */
const keptLines = computed(() =>
  props.layout.lines
    .filter((item) => !sameLine(item.points, props.profileLine))
    .map((item) => ({ uid: item.uid, name: item.name, points: item.points.map(toWorld) })),
);
function sameLine(a: readonly PlanPoint[], b: readonly PlanPoint[] | null): boolean {
  return !!b && a.every((point, k) => point[0] === b[k]![0] && point[1] === b[k]![1]);
}

/** Posts of a fence are marked when they are at least this far apart on the screen (px). */
const POSTS = 14;
/** Distance between the marks of the posts (m). */
const POST_GAP = 2.5;
const outlineItems = computed(() =>
  props.layout.outlines.map((item) => {
    const points = item.points.map(toWorld);
    const closed = item.kind !== "fence";
    const metre = view.value.scale * 1000;
    return {
      uid: item.uid,
      kind: item.kind,
      closed,
      path: path(points, closed),
      bounds: bounds(points),
      color: lineColor(item),
      hatch: (props.styles.find((style) => style.kind === item.kind)?.hatch ?? []).map(
        (angle) => hatches.value.get(`${angle}|${lineColor(item)}`)!.id,
      ),
      ticks:
        item.kind === "fence" && !props.plain && POST_GAP * metre >= POSTS
          ? fenceTicks(points, POST_GAP * 1000, 3.5 / view.value.scale)
              .map((line) => path(line))
              .join(" ")
          : "",
      name: item.name || props.styles.find((style) => style.kind === item.kind)?.name || item.kind,
    };
  }),
);

const badges = computed(() =>
  layoutBadges(props.layout, props.styles, props.picture, props.lines, props.plain, view.value.scale * 1000, (point) =>
    worldToScreen(view.value, toWorld(point)),
  ),
);

const maximum = computed(() => {
  const at = props.picture?.map.at;
  return at ? toWorld(at) : null;
});

/** Width of the distance scales (px). */
const SCALE = 20;
const scales = computed(() => {
  const { scale, tx, ty } = view.value;
  const { width, height } = size.value;
  const metre = scale * 1000;
  const x = scaleMarks((SCALE - tx) / metre, (width - tx) / metre, metre).map((m) => ({
    at: tx + m.at * metre,
    text: m.text,
  }));
  const y = scaleMarks((ty - height) / metre, (ty - SCALE) / metre, metre).map((m) => ({
    at: ty - m.at * metre,
    text: m.text,
  }));
  const from = (text: string) => (text ? 0 : SCALE - 5);
  return {
    path: [
      ...x.map((m) => `M ${m.at} ${from(m.text)} V ${SCALE}`),
      ...y.map((m) => `M ${from(m.text)} ${m.at} H ${SCALE}`),
    ].join(" "),
    x: x.filter((m) => m.text),
    y: y.filter((m) => m.text),
  };
});
const pointerMarks = computed(() => {
  if (!pointer.value) return "";
  const { x, y } = worldToScreen(view.value, pointer.value);
  return `M ${x} 0 V ${SCALE} M 0 ${y} H ${SCALE}`;
});

/** The electrode being placed, or the items being moved, at the pointer. */
const ghost = computed(() => {
  const t = tool.value;
  if (!pointer.value) return null;
  if (t.mode === "place" && props.floating) {
    const shape = planShape(props.floating.shape);
    return { path: shapePath(shape), dots: shape.dots, dx: pointer.value.x, dy: pointer.value.y };
  }
  if (t.mode === "move") {
    const uids = new Set(t.uids);
    const items = electrodeItems.value.filter((item) => uids.has(item.uid));
    const start = toWorld(t.start);
    return {
      path: [...items, ...outlineItems.value.filter((item) => uids.has(item.uid))].map((item) => item.path).join(" "),
      dots: items.flatMap((item) => item.shape.dots),
      dx: pointer.value.x - start.x,
      dy: pointer.value.y - start.y,
    };
  }
  return null;
});

const drawn = computed(() => {
  const t = tool.value;
  if (t.mode !== "draw") return [];
  return [...t.points.map(toWorld), ...(pointer.value ? [pointer.value] : [])];
});
/** Length of the segment that follows the pointer. */
const drawnLength = computed(() => {
  const points = drawn.value;
  if (!pointer.value || points.length < 2) return "";
  const [a, b] = points.slice(-2) as [EuiPoint, EuiPoint];
  return `${(Math.hypot(b.x - a.x, b.y - a.y) / 1000).toFixed(2)} m`;
});

const targets = computed(() => snapTargets(props.layout));

// -- View ----------------------------------------------------------------------------

function setView(next: EuiViewport) {
  view.value = next;
  emit("view", next);
}

function localPoint(event: { clientX: number; clientY: number }): EuiPoint {
  const rect = host.value!.getBoundingClientRect();
  return { x: event.clientX - rect.left, y: event.clientY - rect.top };
}

function zoomTo(scale: number, anchor: EuiPoint) {
  setView(zoomAt(view.value, anchor, scale / view.value.scale, ZOOM_LIMITS));
}

function zoomStep(direction: 1 | -1) {
  zoomTo(steppedScale(view.value.scale, direction), { x: size.value.width / 2, y: size.value.height / 2 });
}

/** The view of the last fit. */
let fittedView: EuiViewport | null = null;
/** Everything that is drawn, or the first ten metres of an empty plan. */
function fit() {
  const { extent } = props.layout;
  const [x0, y0, x1, y1] = extent ?? [0, 0, 10, 6];
  const rect = rectFromPoints(toWorld([x0, y0]), toWorld([x1, y1]));
  // A single rod has no size: show some ground around it
  const pad = Math.max(1000, 0.05 * Math.max(rect.width, rect.height));
  const wide = { x: rect.x - pad, y: rect.y - pad, width: rect.width + 2 * pad, height: rect.height + 2 * pad };
  // Beside the scales and the panels
  const width = size.value.width - SCALE - (size.value.width > 2 * props.inset ? props.inset : 0);
  const fitted = fitRect(wide, width, size.value.height - SCALE, 16, ZOOM_LIMITS);
  setView({ ...fitted, tx: fitted.tx + SCALE, ty: fitted.ty + SCALE });
  fittedView = view.value;
}
// The results panel was opened or closed: a drawing that the user has not moved since is fitted again beside it
watch(
  () => props.inset,
  () => view.value === fittedView && fit(),
);

function onWheel(event: WheelEvent) {
  if (event.ctrlKey || event.metaKey) {
    wheelZoom += event.deltaY;
    if (Math.abs(wheelZoom) < 40) return;
    const direction = wheelZoom < 0 ? 1 : -1;
    wheelZoom = 0;
    zoomTo(steppedScale(view.value.scale, direction), localPoint(event));
    return;
  }
  const dx = event.shiftKey ? event.deltaY || event.deltaX : event.deltaX;
  const dy = event.shiftKey ? 0 : event.deltaY;
  setView(panBy(view.value, -dx, -dy));
}

// -- Pointer --------------------------------------------------------------------------

function hitId(target: EventTarget | null): string | null {
  return (target as Element | null)?.closest?.("[data-id]")?.getAttribute("data-id") ?? null;
}

/** Point for a click: on an existing point or the grid; Shift keeps a drawn line along x or y. */
function pointFor(event: { shiftKey: boolean }, world: EuiPoint): EuiPoint {
  const t = tool.value;
  const point = snapped(world, view.value, t.mode === "move" && !t.copy ? [] : targets.value);
  const last = t.mode === "draw" ? t.points[t.points.length - 1] : undefined;
  return last && event.shiftKey ? straight(toWorld(last), point) : point;
}

function onPointerDown(event: PointerEvent) {
  host.value?.focus({ preventScroll: true });
  const world = screenToWorld(view.value, localPoint(event));
  if (event.button === 1 || event.button === 2 || (event.button === 0 && spaceDown.value)) {
    gesture.value = { kind: "pan", x: event.clientX, y: event.clientY, button: event.button, moved: false };
    host.value?.setPointerCapture?.(event.pointerId);
    return;
  }
  if (event.button !== 0) return;
  const t = tool.value;
  const point = pointFor(event, world);
  pointer.value = point;
  if (t.mode === "place") {
    emit("place", toPlan(point), event.shiftKey);
    return;
  }
  if (t.mode === "move") {
    const [x, y] = toPlan(point);
    tool.value = { mode: "select" };
    emit("drop", t.uids, x - t.start[0], y - t.start[1], t.copy);
    return;
  }
  if (t.mode === "draw") {
    const next = toPlan(point);
    const first = t.points[0];
    const last = t.points[t.points.length - 1];
    // A click on the first corner closes an outline
    if (t.what === "outline" && t.points.length > 2 && first && first[0] === next[0] && first[1] === next[1])
      // A fence stays closed because its last point is the first one again
      emit("finish", t.kind === "fence" ? [...t.points, first] : t.points);
    // The line of a profile is finished by its second point
    else if (t.what === "profile" && first && (first[0] !== next[0] || first[1] !== next[1]))
      emit("finish", [first, next]);
    else if (!last || last[0] !== next[0] || last[1] !== next[1]) tool.value = { ...t, points: [...t.points, next] };
    return;
  }
  const id = hitId(event.target);
  const toggle = event.ctrlKey || event.shiftKey || event.metaKey;
  host.value?.setPointerCapture?.(event.pointerId);
  if (id) {
    // An item of the selection keeps the selection, so that a drag moves all of it
    if (toggle || !selectedSet.value.has(id)) selection.value = updateSelection(selection.value, [id], toggle);
    if (!toggle) gesture.value = { kind: "drag", uid: id, start: world };
  } else {
    if (!toggle) selection.value = [];
    gesture.value = { kind: "box", start: world, toggle, moved: false };
  }
}

function onPointerMove(event: PointerEvent) {
  const world = screenToWorld(view.value, localPoint(event));
  pointer.value = pointFor(event, world);
  const place = toPlan(world);
  emit("pointer", place, props.picture ? valueAt(props.picture.map, props.picture.values, place) : null);
  const g = gesture.value;
  if (!g) return;
  if (g.kind === "pan") {
    const dx = event.clientX - g.x;
    const dy = event.clientY - g.y;
    if (!g.moved && Math.hypot(dx, dy) < 4) return;
    setView(panBy(view.value, dx, dy));
    gesture.value = { ...g, x: event.clientX, y: event.clientY, moved: true };
    return;
  }
  const distance = Math.hypot(world.x - g.start.x, world.y - g.start.y) * view.value.scale;
  if (g.kind === "drag") {
    if (distance < 4) return;
    // The drag picks the items up; a click puts them down (as on the schematic)
    gesture.value = null;
    host.value?.releasePointerCapture?.(event.pointerId);
    tool.value = { mode: "move", uids: [...selection.value], start: reference(g.uid, g.start), copy: false };
  } else if (g.moved || distance >= 4) {
    if (!g.moved) gesture.value = { ...g, moved: true };
    box.value = rectFromPoints(g.start, world);
  }
}

/** The point of an item nearest to where it was picked up; it is this point that snaps when the item is put down. */
function reference(id: string, at: EuiPoint): PlanPoint {
  const electrode = electrodeItems.value.find((item) => item.uid === id);
  const outline = props.layout.outlines.find((item) => item.uid === id);
  const points = electrode ? shapePoints(electrode.shape) : (outline?.points.map(toWorld) ?? [at]);
  const distance = (p: EuiPoint) => Math.hypot(p.x - at.x, p.y - at.y);
  return toPlan(points.reduce((best, p) => (distance(p) < distance(best) ? p : best)));
}

function onPointerUp(event: PointerEvent) {
  host.value?.releasePointerCapture?.(event.pointerId);
  const g = gesture.value;
  gesture.value = null;
  if (g?.kind === "pan" && !g.moved && g.button === 2) {
    if (tool.value.mode !== "select") tool.value = { mode: "select" };
    else selection.value = [];
  } else if (g?.kind === "drag" && !event.shiftKey) {
    // A click without a drag selects the item alone
    selection.value = [g.uid];
  } else if (g?.kind === "box") {
    if (box.value) {
      const items = [...electrodeItems.value, ...outlineItems.value].map((i) => ({ id: i.uid, bounds: i.bounds }));
      selection.value = updateSelection(selection.value, itemsInBox(items, box.value, "contain"), g.toggle);
    }
    box.value = null;
  }
}

function onLeave() {
  pointer.value = null;
  emit("pointer", null, null);
}

function finish() {
  if (tool.value.mode === "draw") emit("finish", tool.value.points);
}

/** The first click of the double click has already added the last point. */
function onDoubleClick() {
  finish();
}

// -- Keys -------------------------------------------------------------------------------

const ARROWS: Record<string, [number, number]> = {
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  ArrowUp: [0, 1],
  ArrowDown: [0, -1],
};

function onKey(event: KeyboardEvent) {
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  const arrow = ARROWS[event.key];
  if (arrow) {
    const [x, y] = arrow;
    if (!event.shiftKey) setView(panBy(view.value, -48 * x, 48 * y));
    else if (tool.value.mode === "select" && selection.value.length)
      emit("drop", selection.value, (x * grid.value) / 1000, (y * grid.value) / 1000, false);
  } else
    switch (event.key) {
      case " ":
        spaceDown.value = true;
        break;
      case "Escape":
        if (tool.value.mode !== "select") tool.value = { mode: "select" };
        else selection.value = [];
        break;
      case "Delete":
        if (tool.value.mode === "select") emit("delete");
        break;
      case "Enter":
        finish();
        break;
      case "Backspace":
        if (tool.value.mode === "draw") tool.value = { ...tool.value, points: tool.value.points.slice(0, -1) };
        break;
      case "r":
      case "R":
        emit("rotate");
        break;
      case "f":
      case "F":
      case "0":
        fit();
        break;
      case "+":
      case "=":
        zoomStep(1);
        break;
      case "-":
        zoomStep(-1);
        break;
      case "]":
      case "[": {
        const ids = [...electrodeItems.value, ...outlineItems.value].map((item) => item.uid);
        if (!ids.length) break;
        const index = ids.indexOf(selection.value[0] ?? "");
        const step = event.key === "]" ? 1 : -1;
        selection.value = [ids[index < 0 ? 0 : (index + step + ids.length) % ids.length]!];
        break;
      }
      default:
        return;
    }
  event.preventDefault();
}

function onKeyUp(event: KeyboardEvent) {
  if (event.key === " ") spaceDown.value = false;
}

let observer: ResizeObserver | null = null;
onMounted(() => {
  const el = host.value!;
  const measure = () => (size.value = { width: el.clientWidth || 800, height: el.clientHeight || 600 });
  measure();
  if (props.initialView) setView(props.initialView);
  else fit();
  observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
  observer?.observe(el);
});
onBeforeUnmount(() => observer?.disconnect());
watch(
  () => tool.value.mode,
  () => (box.value = null),
);

defineExpose({ fit, zoomStep, focus: () => host.value?.focus({ preventScroll: true }) });
</script>

<style scoped>
.plan {
  position: relative;
  flex: 1;
  min-height: 0;
  overflow: hidden;
  outline: none;
  background: var(--eui-schematic-background);
  user-select: none;
  touch-action: none;
}
.plan:focus-visible {
  box-shadow: inset 0 0 0 2px var(--eui-focus-ring);
}
.plan--crosshair,
.plan--crosshair .plan__item {
  cursor: crosshair;
}
.plan--panning {
  cursor: grabbing;
}
.plan__svg {
  display: block;
  font-family: var(--gel-drawing-font, osifont), osifont, var(--eui-font-sans, sans-serif);
}
.plan__svg path,
.plan__svg circle,
.plan__svg rect {
  vector-effect: non-scaling-stroke;
}
.plan__passive,
.plan__map,
.plan__axis {
  pointer-events: none;
}
.plan__grid {
  fill: none;
  stroke: var(--eui-schematic-grid);
  /* The width is given in drawing units: a fixed width is not drawn in a pattern */
  vector-effect: none !important;
}
.plan__grid--major {
  stroke: var(--eui-border);
}
.plan__axis {
  fill: none;
  stroke: var(--eui-schematic-inactive);
  stroke-width: 1;
}
.plan__item {
  cursor: pointer;
}
.plan__hit {
  fill: none;
  stroke: transparent;
  stroke-width: 12;
  pointer-events: stroke;
}
.plan__hit-dot {
  fill: transparent;
}
.plan__halo {
  fill: none;
  stroke: none;
  pointer-events: none;
}
.plan__item--selected .plan__halo {
  stroke: var(--eui-schematic-selected);
  stroke-width: 7;
  stroke-opacity: 0.55;
}
.plan__item--selected .plan__dot {
  stroke: var(--eui-schematic-selected);
  stroke-width: 3;
}
.plan__conductor {
  fill: none;
  stroke: currentColor;
  stroke-width: 2.5;
  stroke-linejoin: round;
  stroke-linecap: round;
  pointer-events: none;
}
.plan__dot {
  fill: currentColor;
  stroke: var(--eui-schematic-background);
  stroke-width: 1.5;
  pointer-events: none;
}
.plan__outline-fill {
  fill: currentColor;
  fill-opacity: 0.07;
  pointer-events: none;
}
.plan__hatch {
  fill: none;
  stroke: currentColor;
  stroke-opacity: 0.25;
  /* As the grid: a fixed width is not drawn in a pattern */
  vector-effect: none !important;
}
.plan__backfill {
  fill: var(--eui-area-3);
}
.plan__casing {
  fill: none;
  stroke: var(--eui-schematic-background);
  stroke-width: 5.5;
  stroke-linejoin: round;
  stroke-linecap: round;
  pointer-events: none;
}
.plan__contour {
  fill: none;
  stroke: var(--eui-text);
  stroke-width: 1;
  stroke-opacity: 0.55;
}
.plan__plate {
  fill: var(--eui-schematic-background);
  stroke: currentColor;
  stroke-width: 2;
}
.plan__item--selected .plan__plate {
  stroke: var(--eui-schematic-selected);
}
.plan__scales {
  position: absolute;
  inset: 0;
  pointer-events: none;
  font-family: var(--gel-drawing-font, osifont), osifont, var(--eui-font-sans, sans-serif);
  font-size: 11px;
}
.plan__scales text {
  fill: var(--eui-text);
}
.plan__scale {
  fill: var(--eui-panel);
}
.plan__scale-marks {
  fill: none;
  stroke: var(--eui-text-muted);
}
.plan__scale-pointer {
  fill: none;
  stroke: var(--eui-accent);
  stroke-width: 2;
}
.plan__outline-line {
  fill: none;
  stroke: currentColor;
  stroke-width: 1;
  pointer-events: none;
}
.plan__outline-line.plan__fence {
  stroke-width: 1.5;
  stroke-linejoin: round;
}
.plan__outline--area .plan__outline-line {
  stroke-dasharray: 5 4;
}
.plan__label {
  fill: var(--eui-text);
  stroke: var(--eui-schematic-background);
  paint-order: stroke;
  stroke-linejoin: round;
}
.plan__maximum path {
  fill: none;
  stroke: var(--eui-text);
  stroke-width: 2;
}
.plan__lines path {
  fill: none;
  stroke: var(--eui-text-muted);
  stroke-width: 1;
  stroke-dasharray: 6 3;
}
.plan__lines text {
  fill: var(--eui-text-muted);
}
.plan__profile path {
  fill: none;
  stroke: var(--eui-accent);
  stroke-width: 2;
  stroke-dasharray: 6 3;
}
.plan__profile circle {
  fill: var(--eui-accent);
}
.plan__ghost path {
  fill: none;
  stroke: var(--eui-schematic-selected);
  stroke-width: 2;
}
.plan__ghost circle {
  fill: var(--eui-schematic-selected);
}
.plan__cursor {
  fill: none;
  stroke: var(--eui-schematic-selected);
  stroke-width: 1.5;
}
.plan__box {
  fill: var(--eui-schematic-selected);
  fill-opacity: 0.08;
  stroke: var(--eui-schematic-selected);
  stroke-width: 1;
}
</style>

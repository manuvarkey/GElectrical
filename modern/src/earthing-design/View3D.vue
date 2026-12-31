<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- 3D view of an earthing layout (ADR 0080, ADR 0089): electrodes below the
     ground, outlines on it, the elements of the calculation, and a voltage map
     as a surface above it. EuiSpaceView draws the ground with its grid and axes
     and moves the camera; this component gives it the layers of the layout
     (spaceDrawing.ts) and finds what is under the pointer. Items can be
     selected and values read at the pointer; the plan is where things are drawn
     and moved. -->
<template>
  <EuiSpaceView
    ref="view"
    v-model:camera="camera"
    class="space"
    :area="area"
    :layers="layers"
    :depth="depth"
    :height="picture ? surfaceHeight : 0"
    :ground-fill="!plain && !densityShown"
    :grid="grid"
    :label="`3D view of ${layout.name}`"
    :cursor="found?.uid ? 'pointer' : undefined"
    :inset="inset"
    :min-scale="ZOOM_LIMITS.min * 1000"
    :max-scale="ZOOM_LIMITS.max * 1000"
    :theme="dark"
    data-testid="earthing-3d"
    @pointer="hover = $event"
    @select="onSelect"
    @key="onKey"
  >
    <ViewBadges :items="badges" />
    <div
      v-if="found && (found.title || found.voltage)"
      class="space__readout"
      :style="readoutStyle"
      aria-hidden="true"
      data-testid="space-readout"
    >
      <strong v-if="found.title">{{ found.title }}</strong>
      <span v-for="line in found.lines" :key="line">{{ line }}</span>
      <span v-if="found.voltage">{{ found.voltage }}</span>
    </div>
  </EuiSpaceView>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef, watch } from "vue";
import {
  EuiSpaceView,
  groundPoint,
  projectPoint,
  updateSelection,
  type EuiCamera,
  type EuiPoint,
} from "@kavilgroup/engineering-ui/drawing";
import { layoutBadges } from "./badges";
import type { ColoredBand, MapPicture } from "./mapPicture";
import { FULL_SCALE, short, valueAt, ZOOM_LIMITS } from "./plan";
import { elementAt, itemAt, surface, surfaceAt } from "./space";
import { spaceLayers } from "./spaceDrawing";
import type { ElementMesh, LayoutDetail, OutlineStyle, PlanPoint } from "./types";
import ViewBadges from "./ViewBadges.vue";

const props = defineProps<{
  layout: LayoutDetail;
  picture: MapPicture | null;
  /** Elements of the calculation; null while they are not known. */
  mesh: ElementMesh | null;
  /** Draw the elements in the colours of their current density. */
  elements: boolean;
  /** Colours of their current density; null without earth currents. */
  densityBands: ColoredBand[] | null;
  styles: OutlineStyle[];
  /** Outlines as thin lines only, without filling, fence posts and names. */
  plain: boolean;
  /** Contour lines on the surface. */
  lines: boolean;
  /** Show where the lower soil layer starts, if there is one. */
  soil: boolean;
  /** Grid on the ground. */
  grid: boolean;
  /** Pixels at the right that panels cover. */
  inset: number;
  dark: boolean;
}>();
const emit = defineEmits<{
  zoom: [value: number];
  /** Place under the pointer (m) and the voltage there. */
  pointer: [point: PlanPoint | null, value: number | null];
  delete: [];
}>();
/** Uids of the selected electrodes and outlines. */
const selection = defineModel<string[]>("selection", { required: true });

const view = ref<InstanceType<typeof EuiSpaceView> | null>(null);
const host = computed(() => (view.value?.$el as HTMLElement | undefined) ?? null);
const camera = shallowRef<EuiCamera>({ yaw: -0.5, pitch: 0.6, scale: 50, tx: 0, ty: 0 });
/** Pointer on the view while nothing is dragged. */
const hover = shallowRef<EuiPoint | null>(null);

/** Area shown on the ground (m). */
const area = computed(() => {
  const map = props.picture?.map;
  if (map) return [map.x0, map.y0, map.x0 + (map.nx - 1) * map.spacing, map.y0 + (map.ny - 1) * map.spacing] as const;
  const [x0, y0, x1, y1] = props.layout.extent ?? [0, 0, 10, 6];
  return [x0 - 2, y0 - 2, x1 + 2, y1 + 2] as const;
});
const surfaceHeight = computed(() => 0.25 * Math.max(area.value[2] - area.value[0], area.value[3] - area.value[1]));

/** Pieces of the voltage surface, from the back to the front. */
const pieces = computed(() =>
  props.picture ? surface(props.picture.map, props.picture.values, surfaceHeight.value, camera.value) : [],
);
/** Lowest point of the electrodes (m, not above 0). */
const lowest = computed(() =>
  Math.min(
    0,
    ...props.layout.electrodes.flatMap((e) => [
      ...e.shape.lines.map((l) => Math.min(l[2], l[5])),
      ...e.shape.plates.flat().map((corner) => corner[2]),
      -(e.shape.backfill?.bottom ?? 0),
    ]),
  ),
);

/** Height where the lower soil layer starts (m, below 0); null if it is not shown. */
const lowerLayer = computed(() =>
  props.soil && props.layout.soil.layer_depth ? -props.layout.soil.layer_depth : null,
);
/** Lowest point that the view is fitted to. A layer far below the layout would make everything else tiny. */
const depth = computed(() => {
  const [x0, y0, x1, y1] = area.value;
  return Math.min(lowest.value, Math.max(lowerLayer.value ?? 0, -Math.max(x1 - x0, y1 - y0) / 2));
});

const drawnMesh = computed(() => (props.elements ? props.mesh : null));
/** The elements are drawn in the colours of their current density. */
const densityShown = computed(() => !!drawnMesh.value && !!props.densityBands);

/** The layers of the layout; drawn again when anything they show changes, or the theme. */
const layers = computed(() => {
  void props.dark;
  return spaceLayers({
    layout: props.layout,
    style: getComputedStyle(host.value ?? document.documentElement),
    styles: props.styles,
    plain: props.plain,
    picture: props.picture,
    pieces: pieces.value,
    lines: props.lines,
    mesh: drawnMesh.value,
    // Only while the elements are drawn in them
    densityBands: drawnMesh.value ? props.densityBands : null,
    soil: lowerLayer.value === null ? null : { z: lowerLayer.value, area: area.value },
    selection: selection.value,
  });
});

const badges = computed(() => {
  const view = camera.value;
  const picture = props.picture;
  const height = (voltage: number) =>
    picture?.map.max && voltage ? (voltage / picture.map.max) * surfaceHeight.value : 0;
  const items = layoutBadges(
    props.layout,
    props.styles,
    picture,
    props.lines,
    props.plain,
    view.scale,
    ([x, y], v) => projectPoint(view, [x, y, height(v)]),
    // The symbols of the outlines lie on the ground (spaceDrawing.ts)
    false,
  );
  const z = lowerLayer.value;
  if (z !== null) {
    // At the corner of the lower layer that is lowest on the screen, clear of the electrodes
    const [x0, y0, x1, y1] = area.value;
    const corners = [
      [x0, y0],
      [x1, y0],
      [x1, y1],
      [x0, y1],
    ].map(([x, y]) => projectPoint(view, [x!, y!, z]));
    const corner = corners.reduce((best, p) => (p.y > best.y ? p : best));
    items.push({
      key: "soil",
      x: corner.x,
      y: corner.y + 6,
      text: `Lower layer from ${short(-z)} m`,
      color: "var(--eui-text-muted)",
    });
  }
  return items;
});

// -- What is under the pointer ---------------------------------------------------------

const found = computed(() => {
  const at = hover.value;
  if (!at) return null;
  const element = drawnMesh.value ? elementAt(drawnMesh.value, camera.value, at) : null;
  const uid = element === null ? itemAt(props.layout, camera.value, at) : drawnMesh.value!.electrode[element]!;
  const place = surfaceAt(pieces.value, camera.value, at);
  const point: PlanPoint | null = place ?? groundPoint(camera.value, at);
  const value = place && props.picture ? valueAt(props.picture.map, props.picture.values, place) : null;
  const network = (id: string | null) => props.layout.networks.find((item) => item.uid === id)?.name;
  const lines: string[] = [];
  const electrode = props.layout.electrodes.find((item) => item.uid === uid);
  const outline = props.layout.outlines.find((item) => item.uid === uid);
  if (electrode) {
    lines.push(network(electrode.network) ?? "");
    const total = props.mesh?.electrode_currents?.[electrode.uid];
    if (total !== undefined) lines.push(`Current into the soil: ${short(total)} A`);
    if (element !== null) {
      const current = drawnMesh.value!.current?.[element];
      const { loc, along, across, radius, kind, density, backfill } = drawnMesh.value!;
      const cm = (length: number) => `${Number((100 * length).toFixed(1))} cm`;
      const second = kind[element] === "round" ? 2 * radius[element]! : Math.hypot(...across[element]!);
      const size = `${cm(Math.hypot(...along[element]!))} × ${kind[element] === "round" ? "⌀ " : ""}${cm(second)}`;
      const depth = `${(-loc[element]![2]).toFixed(2)} m deep`;
      lines.push(`${backfill[element] ? "This piece of the edge of the backfill" : "This element"}: ${size}, ${depth}`);
      if (density && current !== undefined) lines.push(`${short(density[element])} A/m², ${short(current)} A`);
    }
  } else if (outline) lines.push(network(outline.network) ?? "Not connected to an earth network");
  return {
    uid,
    point,
    value,
    title: electrode
      ? sentence(electrode.title)
      : outline
        ? outline.name || (outline.kind === "area" ? "Area to check" : sentence(outline.kind))
        : "",
    lines,
    voltage:
      value === null || !point
        ? ""
        : `${props.picture!.map.name}: ${short(value)} V at X ${point[0].toFixed(1)} m, Y ${point[1].toFixed(1)} m`,
  };
});
const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
watch(found, (item) => emit("pointer", item?.point ?? null, item?.value ?? null));

/** Beside the pointer, on the side with more room. */
const readoutStyle = computed(() => {
  const at = hover.value;
  if (!at) return {};
  const { width, height } = size.value;
  return {
    ...(at.x < width / 2 ? { left: `${at.x + 14}px` } : { right: `${width - at.x + 14}px` }),
    ...(at.y < height / 2 ? { top: `${at.y + 14}px` } : { bottom: `${height - at.y + 14}px` }),
  };
});

const size = computed(() => ({ width: host.value?.clientWidth ?? 800, height: host.value?.clientHeight ?? 600 }));

// -- Selection and keys --------------------------------------------------------------------

/** A click selects, as on the plan: with Ctrl or Shift it adds or removes one item. */
function onSelect(at: EuiPoint, toggle: boolean) {
  hover.value = at;
  const uid = found.value?.uid;
  if (uid) selection.value = updateSelection(selection.value, [uid], toggle);
  else if (!toggle) selection.value = [];
}

function onKey(event: KeyboardEvent) {
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  if (event.key === "Escape") selection.value = [];
  else if (event.key === "Delete") emit("delete");
  else if (event.key === "]" || event.key === "[") selectNext(event.key === "]" ? 1 : -1);
  else return;
  event.preventDefault();
}

function selectNext(step: 1 | -1) {
  const ids = [...props.layout.electrodes, ...props.layout.outlines].map((item) => item.uid);
  if (!ids.length) return;
  const index = ids.indexOf(selection.value[0] ?? "");
  selection.value = [ids[index < 0 ? 0 : (index + step + ids.length) % ids.length]!];
}

watch(camera, (value) => emit("zoom", value.scale / 1000 / FULL_SCALE));
// The first map needs room above the ground
watch(
  () => !!props.picture,
  (shown) => shown && view.value?.fit(),
  { flush: "post" },
);

defineExpose({
  fit: () => view.value?.fit(),
  zoomStep: (direction: 1 | -1) => view.value?.zoomStep(direction),
  focus: () => view.value?.focus(),
});
</script>

<style scoped>
.space {
  font-family: var(--gel-drawing-font, osifont), osifont, var(--eui-font-sans, sans-serif);
}
.space__readout {
  position: absolute;
  z-index: 3;
  display: flex;
  flex-direction: column;
  max-width: 280px;
  padding: var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border);
  background: var(--eui-raised);
  box-shadow: var(--eui-shadow);
  color: var(--eui-text);
  font-size: var(--eui-font-size-small);
  pointer-events: none;
}
</style>

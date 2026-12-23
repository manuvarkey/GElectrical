<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Schematic editor of one sheet (M10; read-only display since M9). Shows the
     backend scene and turns pointer and key input into intents (place, wire,
     move, delete, rotate); the shell sends them as backend commands and the
     scene that comes back is the only committed geometry. Interaction follows
     the legacy DrawingView (gelectrical/gtk/view/drawing.py), see
     docs/architecture/schematic-editor.md §8. -->
<template>
  <div
    ref="host"
    class="sch-host"
    :class="{
      'sch-host--panning': gesture?.kind === 'pan' && gesture.moved,
      'sch-host--crosshair': tool.mode !== 'select' || !!hoverPort || boxPending,
      'sch-host--highlight': highlight,
    }"
    :style="strokeVars"
    tabindex="0"
    role="application"
    :aria-label="`Sheet ${scene.name}, ${scene.elements.length} elements${overlayCount ? `, ${overlayCount} result nodes` : ''}`"
    aria-roledescription="schematic editor"
    :aria-describedby="hintId"
    :data-tool="tool.mode"
    :data-view="`${view.scale},${view.tx},${view.ty}`"
    data-testid="schematic"
    @keydown="onKey"
    @keyup="onKeyUp"
    @wheel.prevent="onWheel"
    @pointerdown="onPointerDown"
    @pointermove="onPointerMove"
    @pointerup="onPointerUp"
    @pointerleave="pointerInside = false"
    @dblclick="onDoubleClick"
    @contextmenu.prevent
  >
    <svg class="sch-svg" :width="size.width" :height="size.height">
      <defs>
        <!-- Used inside the viewport group: tiles in drawing units, so the lines are the snap points -->
        <pattern :id="gridId" :width="scene.grid" :height="scene.grid" patternUnits="userSpaceOnUse">
          <path
            :d="`M ${scene.grid} 0 H 0 V ${scene.grid}`"
            class="sch-grid"
            :stroke-width="GRID_STROKE / view.scale"
          />
        </pattern>
        <template v-if="earthing">
          <pattern
            v-for="style in EARTHING_STYLES"
            :id="`${earthId}-${style.slug}`"
            :key="style.slug"
            width="8"
            height="8"
            patternUnits="userSpaceOnUse"
            :style="{ color: style.color }"
          >
            <path
              v-if="style.hatch === 'diagonal'"
              d="M -2 2 L 2 -2 M 0 8 L 8 0 M 6 10 L 10 6"
              class="sch-earth-hatch"
            />
            <path v-else-if="style.hatch === 'horizontal'" d="M 0 4 H 8" class="sch-earth-hatch" />
            <path v-else-if="style.hatch === 'vertical'" d="M 4 0 V 8" class="sch-earth-hatch" />
            <path v-else-if="style.hatch === 'cross'" d="M 0 0 L 8 8 M 8 0 L 0 8" class="sch-earth-hatch" />
            <circle v-else cx="4" cy="4" r="1.3" class="sch-earth-dot" />
          </pattern>
        </template>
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
        <g
          v-if="earthing"
          class="sch-earthing"
          :class="`sch-earthing--${earthingDisplay}`"
          aria-hidden="true"
          data-testid="earthing-overlay"
        >
          <!-- One merged outline per region: the rounded element boxes are
               filled in one group (overlaps do not darken) and the outline is
               the ring between the padded and the slightly larger boxes -->
          <g
            v-for="region in earthingRegions"
            :key="region.key"
            class="sch-earth"
            :class="`sch-earth--${region.style.slug}`"
            :data-system="region.style.system"
            :style="{ color: region.style.color }"
          >
            <mask :id="`${earthId}-m${region.key}`" maskUnits="userSpaceOnUse" v-bind="region.extent">
              <rect
                v-for="(b, i) in region.boxes"
                :key="`o${i}`"
                :x="b[0] - EARTH_PAD - EARTH_EDGE"
                :y="b[1] - EARTH_PAD - EARTH_EDGE"
                :width="b[2] + 2 * (EARTH_PAD + EARTH_EDGE)"
                :height="b[3] + 2 * (EARTH_PAD + EARTH_EDGE)"
                :rx="EARTH_PAD + EARTH_EDGE"
                fill="white"
              />
              <rect
                v-for="(b, i) in region.boxes"
                :key="`i${i}`"
                :x="b[0] - EARTH_PAD"
                :y="b[1] - EARTH_PAD"
                :width="b[2] + 2 * EARTH_PAD"
                :height="b[3] + 2 * EARTH_PAD"
                :rx="EARTH_PAD"
                fill="black"
              />
            </mask>
            <g class="sch-earth-fill">
              <rect
                v-for="(b, i) in region.boxes"
                :key="i"
                :x="b[0] - EARTH_PAD"
                :y="b[1] - EARTH_PAD"
                :width="b[2] + 2 * EARTH_PAD"
                :height="b[3] + 2 * EARTH_PAD"
                :rx="EARTH_PAD"
                :fill="earthingDisplay === 'hatch' ? `url(#${earthId}-${region.style.slug})` : 'currentColor'"
              />
            </g>
            <rect class="sch-earth-edge" v-bind="region.extent" :mask="`url(#${earthId}-m${region.key})`" />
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
            :class="{
              'sch-element--selected': selectedSet.has(element.id),
              'sch-element--assembly': element.code === 'element_assembly',
            }"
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
        <g v-if="earthing && networks" class="sch-networks" aria-hidden="true" data-testid="earth-network-overlay">
          <!-- Earth networks (ADR 0047): a badge beside each connection
               point names the point and its network (all of them, those of
               the zone shown alone, or the network shown alone); open return
               conductor ends get a ring unless a network is shown alone -->
          <g
            v-for="badge in networkBadges"
            :key="badge.key"
            class="sch-network-badge"
            :class="{ 'sch-network-badge--shown': shownNetwork }"
            :data-point="badge.point"
            :data-network="badge.network"
            :data-tooltip-heading="badge.heading"
            :data-tooltip="badge.detail"
          >
            <!-- Two-part tag: the designation on a filled block, then the network name -->
            <rect
              class="sch-network-badge__frame"
              :x="badge.x"
              :y="badge.y"
              :width="badge.width"
              :height="badge.height"
              :rx="badge.height / 4"
            />
            <path class="sch-network-badge__tag" :d="badge.tagPath" />
            <text
              class="sch-network-badge__designation"
              :x="badge.x + badge.tagWidth / 2"
              :y="badge.y + badge.baseline"
              :font-size="badge.fontSize"
            >
              {{ badge.designation }}
            </text>
            <text
              class="sch-network-badge__name"
              :x="badge.x + badge.tagWidth + badge.pad"
              :y="badge.y + badge.baseline"
              :font-size="badge.fontSize"
            >
              {{ badge.name }}
            </text>
          </g>
          <g
            v-for="end in networkOpenEnds"
            :key="end.key"
            class="sch-network-open"
            data-testid="open-return-end"
            data-tooltip-heading="Return conductor open"
            data-tooltip="The return conductor (armour, sheath or protective conductor) is not connected at this end."
          >
            <circle :cx="end.at[0]" :cy="end.at[1]" r="5" />
            <path :d="`M ${end.at[0] - 3} ${end.at[1] - 3} l 6 6 M ${end.at[0] + 3} ${end.at[1] - 3} l -6 6`" />
          </g>
        </g>
        <g v-if="results" class="sch-results" data-testid="results-overlay" aria-hidden="true">
          <!-- Results overlay (ADR 0067): the element, or the wires and
               busbars of the node, in the colour of the value and a badge with
               a sign and the value -->
          <rect
            v-for="item in resultBoxes"
            :key="item.key"
            class="sch-result-box"
            :style="{ color: item.color }"
            :x="item.x"
            :y="item.y"
            :width="item.width"
            :height="item.height"
            rx="4"
          />
          <g
            v-for="badge in resultBadges"
            :key="badge.key"
            class="sch-result-badge"
            :data-value="badge.key"
            :data-state="badge.state ?? undefined"
            :data-tooltip-heading="badge.heading"
            :data-tooltip="badge.detail"
          >
            <rect
              class="sch-result-badge__frame"
              :style="{ color: badge.color }"
              :x="badge.x"
              :y="badge.y"
              :width="badge.width"
              :height="badge.height"
              :rx="badge.height / 4"
            />
            <g :transform="`translate(${badge.x} ${badge.y}) scale(${badge.height / 16})`">
              <rect
                class="sch-result-badge__mark"
                :style="{ color: badge.color }"
                x="2"
                y="2"
                width="12"
                height="12"
                rx="3"
              />
              <path v-if="badge.sign" class="sch-result-badge__sign" transform="translate(3 3)" :d="badge.sign" />
            </g>
            <text :x="badge.x + badge.height" :y="badge.y + badge.baseline" :font-size="badge.fontSize">
              {{ badge.text }}
            </text>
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
        <g
          v-if="dragElement && dragOffset"
          class="sch-ghost"
          data-testid="moving"
          :transform="`translate(${dragOffset[0]} ${dragOffset[1]})`"
        >
          <g :transform="dragElement.transform"><SceneLayers :layers="dragElement.layers" :show-text="false" /></g>
        </g>
        <g
          v-if="tool.mode === 'place' && floating && pointerInside"
          class="sch-ghost"
          data-testid="floating"
          :transform="`translate(${pointerSnap[0]} ${pointerSnap[1]})`"
        >
          <g v-for="item in floating.elements" :key="item.id" :transform="item.transform">
            <SceneLayers :layers="item.layers" />
          </g>
          <circle class="sch-attach" cx="0" cy="0" r="3" />
        </g>
        <polyline v-if="wirePreview" class="sch-wire-preview" :points="wirePreview" />
        <rect
          v-if="hoverPort"
          class="sch-port-hover"
          :x="hoverPort[0] - PORT_PICK / 2"
          :y="hoverPort[1] - PORT_PICK / 2"
          :width="PORT_PICK"
          :height="PORT_PICK"
        />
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
    <p :id="hintId" class="eui-visually-hidden">
      Click selects, Shift or Ctrl click adds to the selection, drag on empty space selects by box. Drag an element to
      pick it up, then click to drop it. Click a port to draw a wire. R rotates and C changes the attachment port while
      placing; Enter or a click on a port finishes a wire; Escape cancels. Delete removes the selection, Shift with
      arrow keys moves it. Square brackets step through elements; arrow keys scroll; Ctrl with the mouse wheel zooms.
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, useId, watch } from "vue";
import {
  clampToRect,
  fitRect,
  itemsInBox,
  panBy,
  rectFromPoints,
  screenToWorld,
  snapDelta,
  updateSelection,
  viewportTransform,
  zoomAt,
  type EuiPoint,
  type EuiRect,
  type EuiViewport,
} from "@kavilgroup/engineering-ui/drawing";
import SceneLayers from "../schematic/svg/SceneLayers.vue";
import { elementName } from "../schematic/editing";
import {
  PORT_PICK,
  portAt,
  shortcutAction,
  snapPoint,
  steppedScale,
  wirePoints,
  type EditorTool,
} from "../schematic/tools";
import type { Point, SceneElement } from "../schematic/types";
import type {
  BackendScene,
  EarthingElement,
  EarthNetworkOverlay,
  FloatingScene,
  ResultQuantity,
} from "../services/types";
import { networkPointLabel, networkPointName } from "../earthNetworks";
import { EARTHING_STYLES, earthingDisplay, earthingStyle, type EarthingFocus, type EarthingStyle } from "../earthing";
import { valueColor, valueSign } from "../resultOverlay";
import { viewSize } from "../viewState";

const props = withDefaults(
  defineProps<{
    scene: BackendScene;
    floating?: FloatingScene | null;
    showGrid?: boolean;
    initialView?: EuiViewport | null;
    /** Draw the selection in the warning colour (selected from a message, B26). */
    highlight?: boolean;
    /** Earthing system per element uid (ADR 0037); null hides the earthing overlay. */
    earthing?: Record<string, EarthingElement> | null;
    /** Earth networks of the earthing overlay (ADR 0047). */
    networks?: EarthNetworkOverlay | null;
    /** A zone or network shown alone in the earthing overlay; null shows all zones. */
    earthingFocus?: EarthingFocus | null;
    /** Elements of the zone shown alone (their earth network badges stay); null otherwise. */
    earthingScope?: Set<string> | null;
    /** Result shown over the drawing (ADR 0067); null hides the results overlay. */
    results?: ResultQuantity | null;
    /** Text size of the result badges in drawing units. */
    resultsFontSize?: number;
  }>(),
  {
    floating: null,
    showGrid: true,
    initialView: null,
    highlight: false,
    earthing: null,
    networks: null,
    earthingFocus: null,
    earthingScope: null,
    results: null,
    resultsFontSize: 9,
  },
);
const selection = defineModel<string[]>("selection", { default: () => [] });
const tool = defineModel<EditorTool>("tool", { default: () => ({ mode: "select" }) });
const emit = defineEmits<{
  pointer: [Point];
  zoom: [number];
  view: [EuiViewport];
  place: [point: Point, keep: boolean];
  wire: [points: Point[]];
  move: [uids: string[], dx: number, dy: number];
  delete: [uids: string[]];
  rotate: [uid: string];
}>();

type Gesture =
  | { kind: "pan"; x: number; y: number; button: number; moved: boolean }
  | { kind: "drag"; id: string; start: EuiPoint; moved: boolean }
  | { kind: "box"; start: EuiPoint; toggle: boolean; moved: boolean; hadSelection: boolean };

const host = ref<HTMLDivElement | null>(null);
const size = ref({ width: 800, height: 600 });
const view = shallowRef<EuiViewport>({ scale: 1, tx: 0, ty: 0 });
const gridId = `sch-grid-${useId()}`;
const earthId = `sch-earth-${useId()}`;
/** Padding of the element boxes and width of the region outline (world units). */
const EARTH_PAD = 6;
const EARTH_EDGE = 1.5;
/** Earthing regions of the sheet, drawn under the symbols (ADR 0037): the boxes of their elements. */
const earthingRegions = computed(() => {
  const earthing = props.earthing;
  const focus = props.earthingFocus;
  // A network shown alone hides the zones; a zone shown alone hides the others
  if (!earthing || focus?.kind === "network") return [];
  const regions = new Map<string, { key: string; style: EarthingStyle; boxes: [number, number, number, number][] }>();
  for (const element of props.scene.elements) {
    const entry = earthing[element.id];
    const style = earthingStyle(entry?.system);
    if (!entry || !style || (focus?.kind === "zone" && entry.region !== focus.index)) continue;
    const key = entry.region === null ? `s${style.slug}` : String(entry.region);
    let region = regions.get(key);
    if (!region) regions.set(key, (region = { key, style, boxes: [] }));
    const [x, y, w, h] = element.bbox;
    region.boxes.push([x, y, Math.max(w, 0), Math.max(h, 0)]);
  }
  const margin = EARTH_PAD + EARTH_EDGE + 1;
  return [...regions.values()].map((region) => {
    const x0 = Math.min(...region.boxes.map((b) => b[0])) - margin;
    const y0 = Math.min(...region.boxes.map((b) => b[1])) - margin;
    const x1 = Math.max(...region.boxes.map((b) => b[0] + b[2])) + margin;
    const y1 = Math.max(...region.boxes.map((b) => b[1] + b[3])) + margin;
    return { ...region, extent: { x: x0, y: y0, width: x1 - x0, height: y1 - y0 } };
  });
});
/** Earth networks (ADR 0047 §7): connection badges and open return ends. */
const shownNetwork = computed(() => {
  const focus = props.earthingFocus;
  return focus?.kind === "network" ? (props.networks?.networks.find((item) => item.uid === focus.uid) ?? null) : null;
});
const networkByUid = computed(() => new Map((props.networks?.networks ?? []).map((item) => [item.uid, item])));
const networkBadges = computed(() => {
  const overlay = props.networks;
  if (!overlay) return [];
  const only = shownNetwork.value;
  const scope = props.earthingScope;
  const badges = [];
  for (const element of props.scene.elements) {
    if (scope && !scope.has(element.id)) continue;
    const marks = (overlay.marks[element.id] ?? []).filter((mark) => !only || mark.network === only.uid);
    const [x, y, w] = element.bbox;
    for (const [index, mark] of marks.entries()) {
      const network = networkByUid.value.get(mark.network);
      if (!network) continue;
      // The standard designation and the network, so badges read without colour: "RB | RB T1".
      // Text is the element text size; widths are estimated from it (no text measuring in SVG).
      const designation = networkPointLabel(mark);
      const fontSize = overlay.font_size;
      const pad = fontSize * 0.45;
      const height = fontSize * 1.5;
      const charWidth = fontSize * 0.62;
      const tagWidth = designation.length * charWidth + 2 * pad;
      const width = tagWidth + network.name.length * charWidth * 0.92 + 2 * pad;
      const bx = x + Math.max(w, 0) + 3;
      const by = y + index * (height + 2);
      const r = height / 4;
      badges.push({
        key: `${element.id}-${index}`,
        point: mark.point,
        network: mark.network,
        label: `${designation}: ${network.name}`,
        designation,
        name: network.name,
        heading: networkPointName(mark),
        detail: `${network.name}, ${network.r_earth ? `${network.r_earth} Ω` : "ideal earth (0 Ω)"}`,
        // Beside the element's right edge, one row per connection point
        x: bx,
        y: by,
        width,
        height,
        tagWidth,
        pad,
        fontSize,
        baseline: height / 2 + fontSize * 0.36,
        // Filled left block with rounded outer corners and a square inner edge
        tagPath:
          `M${bx + tagWidth},${by} H${bx + r} A${r},${r} 0 0 0 ${bx},${by + r} ` +
          `V${by + height - r} A${r},${r} 0 0 0 ${bx + r},${by + height} H${bx + tagWidth} Z`,
      });
    }
  }
  return badges;
});
const networkOpenEnds = computed(() => {
  const overlay = props.networks;
  if (!overlay || shownNetwork.value) return [];
  return props.scene.elements.flatMap((element) =>
    (overlay.open_ends[element.id] ?? []).map((at, index) => ({ key: `${element.id}-${index}`, at })),
  );
});
/** Results overlay (ADR 0067): coloured boxes under the badges. */
const resultBoxes = computed(() =>
  (props.results?.values ?? []).flatMap((value) =>
    value.uids.flatMap((uid) => {
      const element = byId.value.get(uid);
      if (!element) return [];
      const [x, y, w, h] = element.bbox;
      return [
        {
          key: `${value.key}-${uid}`,
          color: valueColor(value),
          x: x - 3,
          y: y - 3,
          width: Math.max(w, 0) + 6,
          height: Math.max(h, 0) + 6,
        },
      ];
    }),
  ),
);
/** Captions stand to the right of the symbols, so a node has its badge on the
 *  left, and an element on the bottom edge of its own box (never on a neighbour). */
const resultBadges = computed(() => {
  const fontSize = props.resultsFontSize;
  const height = fontSize * 1.5;
  return (props.results?.values ?? []).flatMap((value) => {
    const element = value.at.length ? undefined : byId.value.get(value.key);
    const node = value.at.find(([sheet]) => sheet === props.scene.id);
    // Width estimated from the text (no text measuring in SVG)
    const width = height + value.text.length * fontSize * 0.6 + fontSize * 0.3;
    let x: number;
    let y: number;
    if (element) {
      const [left, top, w, h] = element.bbox;
      x = Math.max(left - 3, left + Math.max(w, 0) + 3 - width);
      y = top + Math.max(h, 0) + 3 - height / 2;
    } else if (node) {
      x = node[1] - 5 - width;
      y = node[2] - height / 2;
    } else return [];
    return [
      {
        key: value.key,
        state: value.state,
        color: valueColor(value),
        sign: valueSign(value),
        text: value.text,
        heading: value.ref,
        detail: [`${props.results!.caption}: ${value.text}`, value.note].filter(Boolean).join("\n"),
        x,
        y,
        width,
        height,
        fontSize,
        baseline: height / 2 + fontSize * 0.36,
      },
    ];
  });
});
const hintId = `sch-hint-${useId()}`;
const gesture = shallowRef<Gesture | null>(null);
const focusId = ref<string | null>(null);
const pointerWorld = ref<Point>([0, 0]);
const pointerInside = ref(false);
const spaceDown = ref(false);
const box = ref<EuiRect | null>(null);
/** Legacy two-click box selection: a click on empty space with nothing selected starts it. */
const boxPending = ref<EuiPoint | null>(null);
let wheelZoom = 0;
/** Where and when the last wire was finished: the second click of a double click must not start a new wire. */
let finished: { at: Point; time: number } | null = null;

const overlayCount = computed(() => props.scene.overlay?.length ?? 0);
const byId = computed(() => new Map(props.scene.elements.map((e) => [e.id, e])));
const selectedSet = computed(() => new Set(selection.value));
const selectionOutline = computed(() =>
  props.scene.elements.filter((e) => selectedSet.value.has(e.id)).map((e) => [...e.bbox, e.id] as const),
);
const strokeVars = computed(() =>
  Object.fromEntries(
    Object.entries(props.scene.stroke_widths).map(([code, width]) => [`--sch-w-${code}`, String(width)]),
  ),
);
const pointerSnap = computed<Point>(() => snapPoint(pointerWorld.value, props.scene.elements, props.scene.grid));
const hoverPort = computed<Point | null>(() =>
  pointerInside.value && !gesture.value?.moved ? portAt(pointerWorld.value, props.scene.elements) : null,
);
/** The element picked up by a drag; it moves by grid steps with the pointer until a click drops it. */
const dragElement = computed(() => (tool.value.mode === "move" ? (byId.value.get(tool.value.id) ?? null) : null));
const dragOffset = computed<Point | null>(() => {
  const t = tool.value;
  if (t.mode !== "move") return null;
  const d = snapDelta(pointerWorld.value[0] - t.start[0], pointerWorld.value[1] - t.start[1], props.scene.grid);
  return [d.x, d.y];
});
const wirePreview = computed(() => {
  const t = tool.value;
  if (t.mode !== "wire" || !t.points.length) return null;
  return [...t.points, pointerSnap.value].map((p) => p.join(",")).join(" ");
});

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

function worldOf(event: { clientX: number; clientY: number }): EuiPoint {
  return screenToWorld(view.value, localPoint(event));
}

function hitId(target: EventTarget | null): string | null {
  return (target as Element | null)?.closest?.("[data-id]")?.getAttribute("data-id") ?? null;
}

/** Grid line width in screen pixels. */
const GRID_STROKE = 0.5;

function setView(next: EuiViewport) {
  // Like the legacy scrolled page: no scrolling past its edges, top-left anchored when smaller
  next = clampToRect(
    next,
    { x: 0, y: 0, width: props.scene.width, height: props.scene.height },
    size.value.width,
    size.value.height,
  );
  view.value = next;
  emit("zoom", next.scale);
  emit("view", next);
}

function cancelTool() {
  boxPending.value = null;
  box.value = null;
  tool.value = { mode: "select" };
}

function finishWire(points: Point[]) {
  const unique = wirePoints(points);
  finished = unique.length ? { at: unique[unique.length - 1]!, time: performance.now() } : null;
  tool.value = { mode: "select" };
  if (unique.length >= 2) emit("wire", unique);
}

function selectBox(rect: EuiRect, toggle: boolean) {
  const items = props.scene.elements.map((e) => ({
    id: e.id,
    bounds: { x: e.bbox[0], y: e.bbox[1], width: e.bbox[2], height: e.bbox[3] },
  }));
  selection.value = updateSelection(toggle ? selection.value : [], itemsInBox(items, rect, "touch"), toggle);
}

function onPointerDown(event: PointerEvent) {
  host.value?.focus({ preventScroll: true });
  const world = worldOf(event);
  pointerWorld.value = [world.x, world.y];
  pointerInside.value = true;
  if (event.button === 1 || event.button === 2 || (event.button === 0 && spaceDown.value)) {
    gesture.value = { kind: "pan", x: event.clientX, y: event.clientY, button: event.button, moved: false };
    host.value?.setPointerCapture?.(event.pointerId);
    return;
  }
  if (event.button !== 0) return;
  const t = tool.value;
  const snapped = snapPoint([world.x, world.y], props.scene.elements, props.scene.grid);
  if (t.mode === "place") {
    // Shift keeps placing (legacy MODE_INSERT)
    emit("place", snapped, event.shiftKey);
    return;
  }
  if (t.mode === "move") {
    // Parity (owner decision Q6): the dragged element moves, not the selection
    const offset = dragOffset.value;
    const present = !!dragElement.value;
    tool.value = { mode: "select" };
    if (present && offset && (offset[0] || offset[1])) emit("move", [t.id], offset[0], offset[1]);
    return;
  }
  if (t.mode === "wire") {
    const onPort = portAt([world.x, world.y], props.scene.elements) !== null;
    if (onPort && t.points.length) finishWire([...t.points, snapped]);
    else tool.value = { mode: "wire", points: [...t.points, snapped] };
    return;
  }
  if (boxPending.value) {
    const rect = rectFromPoints(boxPending.value, world);
    boxPending.value = null;
    box.value = null;
    selectBox(rect, false);
    return;
  }
  // A highlighted port starts a wire (legacy MODE_DEFAULT); result node
  // markers sit on ports and are selected instead
  const onNode = hitId(event.target)?.startsWith("N[") ?? false;
  const port = onNode ? null : portAt([world.x, world.y], props.scene.elements);
  if (port) {
    const repeat = finished && finished.at[0] === port[0] && finished.at[1] === port[1];
    if (!(repeat && performance.now() - finished!.time < 500)) tool.value = { mode: "wire", points: [port] };
    return;
  }
  const id = hitId(event.target);
  const toggle = event.ctrlKey || event.shiftKey || event.metaKey;
  host.value?.setPointerCapture?.(event.pointerId);
  if (id) {
    selection.value = updateSelection(selection.value, [id], toggle);
    if (!id.startsWith("N[") && !toggle) gesture.value = { kind: "drag", id, start: world, moved: false };
  } else {
    const hadSelection = selection.value.length > 0;
    if (!toggle) selection.value = [];
    gesture.value = { kind: "box", start: world, toggle, moved: false, hadSelection };
  }
}

function onPointerMove(event: PointerEvent) {
  const world = worldOf(event);
  pointerWorld.value = [world.x, world.y];
  pointerInside.value = true;
  emit("pointer", [Math.round(world.x), Math.round(world.y)]);
  const g = gesture.value;
  if (boxPending.value && !g) {
    box.value = rectFromPoints(boxPending.value, world);
    return;
  }
  if (!g) return;
  if (g.kind === "pan") {
    const dx = event.clientX - g.x;
    const dy = event.clientY - g.y;
    if (!g.moved && Math.hypot(dx, dy) < 4) return;
    setView(panBy(view.value, dx, dy));
    gesture.value = { ...g, x: event.clientX, y: event.clientY, moved: true };
    return;
  }
  const screenDistance = Math.hypot(world.x - g.start.x, world.y - g.start.y) * view.value.scale;
  if (!g.moved && screenDistance < 4) return;
  if (!g.moved) gesture.value = { ...g, moved: true };
  if (g.kind === "drag") {
    // The drag picks the element up; releasing the button does not drop it, a click does
    gesture.value = null;
    host.value?.releasePointerCapture?.(event.pointerId);
    tool.value = { mode: "move", id: g.id, start: [g.start.x, g.start.y] };
  } else {
    box.value = rectFromPoints(g.start, world);
  }
}

function onPointerUp(event: PointerEvent) {
  host.value?.releasePointerCapture?.(event.pointerId);
  const g = gesture.value;
  gesture.value = null;
  if (!g) return;
  if (g.kind === "pan") {
    if (g.moved) return;
    const t = tool.value;
    if (g.button === 2) {
      // Right click cancels placing, moving and wires, otherwise deselects (legacy)
      if (t.mode !== "select" || boxPending.value) cancelTool();
      else selection.value = [];
    } else if (g.button === 1 && t.mode === "wire") {
      finishWire([...t.points, pointerSnap.value]);
    }
    return;
  }
  if (g.kind === "drag") return;
  const rect = box.value;
  box.value = null;
  if (g.moved && rect) selectBox(rect, g.toggle);
  else if (!g.toggle && !g.hadSelection) {
    boxPending.value = g.start;
    box.value = rectFromPoints(g.start, g.start);
  }
}

function onDoubleClick() {
  const t = tool.value;
  // The clicks of the double click already added their points
  if (t.mode === "wire" && t.points.length >= 2) finishWire(t.points);
}

function onWheel(event: WheelEvent) {
  if (event.ctrlKey || event.metaKey) {
    // Legacy Ctrl+scroll: one 0.2 step per wheel notch, about the pointer
    wheelZoom += event.deltaY;
    if (Math.abs(wheelZoom) < 40) return;
    const direction = wheelZoom < 0 ? 1 : -1;
    wheelZoom = 0;
    zoomTo(steppedScale(view.value.scale, direction), localPoint(event));
    return;
  }
  // Chromium and WebKitGTK already turn Shift with the wheel into deltaX
  // (deltaY 0); other engines keep deltaY, so take whichever moved
  const dx = event.shiftKey ? event.deltaY || event.deltaX : event.deltaX;
  const dy = event.shiftKey ? 0 : event.deltaY;
  setView(panBy(view.value, -dx, -dy));
}

function zoomTo(scale: number, anchor: EuiPoint) {
  setView(zoomAt(view.value, anchor, scale / view.value.scale));
}

/** Ribbon and Ctrl++/Ctrl+-: legacy 0.2 steps about the centre. */
function zoomStep(direction: 1 | -1) {
  zoomTo(steppedScale(view.value.scale, direction), { x: size.value.width / 2, y: size.value.height / 2 });
}

/** Default zoom of a newly shown sheet in percent (view state `drawing_zoom`; 0 fits the sheet). */
const DEFAULT_ZOOM = 120;

/** A sheet opens at the default zoom from its top left corner, as the legacy drawing did. */
function openingView() {
  const zoom = viewSize("drawing_zoom", DEFAULT_ZOOM);
  if (zoom > 0) setView({ scale: zoom / 100, tx: 0, ty: 0 });
  else fit();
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

function elementSelection(): string[] {
  return selection.value.filter((id) => byId.value.has(id));
}

function onKey(event: KeyboardEvent) {
  if (event.key === " ") {
    spaceDown.value = true;
    event.preventDefault();
    return;
  }
  const action = shortcutAction(event, props.scene.grid);
  if (!action) return;
  const t = tool.value;
  if (typeof action === "object") {
    if ("pan" in action) setView(panBy(view.value, action.pan[0], action.pan[1]));
    else if (t.mode === "select" && elementSelection().length) emit("move", elementSelection(), ...action.move);
    event.preventDefault();
    return;
  }
  switch (action) {
    case "cancel":
      if (t.mode === "wire" && t.points.length > 1) tool.value = { mode: "wire", points: [] };
      else if (t.mode !== "select" || boxPending.value) cancelTool();
      else if (selection.value.length) selection.value = [];
      else return;
      break;
    case "delete":
      if (t.mode !== "select" || !elementSelection().length) return;
      emit("delete", elementSelection());
      break;
    case "rotate":
      if (t.mode === "place") {
        if (!props.floating?.rotatable) return;
        tool.value = { ...t, orientation: t.orientation === "vertical" ? "horizontal" : "vertical" };
      } else if (t.mode === "select" && elementSelection().length === 1) {
        emit("rotate", elementSelection()[0]!);
      } else return;
      break;
    case "cycle-port":
      if (t.mode !== "place") return;
      tool.value = { ...t, port: props.floating?.port_count ? (t.port + 1) % props.floating.port_count : 0 };
      break;
    case "finish-wire":
      if (t.mode !== "wire") return;
      finishWire(t.points);
      break;
    case "undo-point":
      if (t.mode !== "wire") return;
      tool.value = { mode: "wire", points: t.points.slice(0, -1) };
      break;
    case "zoom-in":
      zoomStep(1);
      break;
    case "zoom-out":
      zoomStep(-1);
      break;
    case "fit":
      fit();
      break;
    case "next-element":
      focusElement(1);
      break;
    case "previous-element":
      focusElement(-1);
      break;
  }
  event.preventDefault();
}

function onKeyUp(event: KeyboardEvent) {
  if (event.key === " ") spaceDown.value = false;
}

let observer: ResizeObserver | null = null;
onMounted(() => {
  const el = host.value;
  if (!el) return;
  const measure = () => {
    size.value = { width: el.clientWidth || 800, height: el.clientHeight || 600 };
    setView(view.value);
  };
  measure();
  if (props.initialView) setView(props.initialView);
  else openingView();
  observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
  observer?.observe(el);
});
onBeforeUnmount(() => observer?.disconnect());
watch(
  () => [props.scene.width, props.scene.height],
  () => setView(view.value),
);
watch(
  () => tool.value.mode,
  () => {
    boxPending.value = null;
    box.value = null;
  },
);

defineExpose({ fit, zoomStep, focus: () => host.value?.focus({ preventScroll: true }), getView: () => view.value });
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
.sch-host--crosshair {
  cursor: crosshair;
}
.sch-host--panning {
  cursor: grabbing;
}
.sch-svg {
  display: block;
  font-family: var(--gel-drawing-font, osifont), osifont, var(--eui-font-sans, sans-serif);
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
}
.sch-page-grid,
.sch-frame,
.sch-junctions,
.sch-selection,
.sch-ghost,
.sch-wire-preview,
.sch-port-hover,
.sch-box {
  pointer-events: none;
}
.sch-hit {
  fill: transparent;
}
/* An assembly is picked by its frame, so that its children stay clickable */
.sch-element--assembly .sch-hit {
  fill: none;
  stroke: transparent;
  stroke-width: 8;
  pointer-events: stroke;
}
.sch-element,
.sch-node {
  cursor: pointer;
}
.sch-host--crosshair .sch-element,
.sch-host--crosshair .sch-node {
  cursor: crosshair;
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
.sch-element--selected :deep(.sch-tone-inactive),
.sch-node--selected :deep(*) {
  color: var(--eui-schematic-selected);
}
/* Selection from a message (legacy COLOR_SELECTED_WARNING) */
.sch-host--highlight .sch-element--selected :deep(.sch-tone-normal),
.sch-host--highlight .sch-element--selected :deep(.sch-tone-inactive),
.sch-host--highlight .sch-element--selected :deep(.sch-tone-selected),
.sch-host--highlight .sch-node--selected :deep(*) {
  color: var(--eui-schematic-warning);
}
.sch-network-badge {
  color: var(--eui-schematic-normal);
}
/* One network shown alone: its badges stand out */
.sch-network-badge--shown {
  color: var(--eui-schematic-selected);
}
.sch-network-badge__frame {
  fill: var(--eui-schematic-background);
  stroke: currentColor;
  stroke-width: 1;
}
.sch-network-badge__tag {
  fill: currentColor;
}
/* Text inherits the drawing font from .sch-svg, like the element text; the size comes from the backend */
.sch-network-badge__designation {
  fill: var(--eui-schematic-background);
  font-weight: 700;
  text-anchor: middle;
}
.sch-network-badge__name {
  fill: currentColor;
  text-anchor: start;
}
.sch-network-open {
  fill: none;
  /* The ring is hollow: hovering inside it still shows its tooltip */
  pointer-events: all;
  stroke: var(--eui-schematic-warning);
  stroke-width: 1.5;
}
.sch-result-box {
  fill: currentColor;
  fill-opacity: 0.2;
  stroke: currentColor;
  stroke-width: 1;
  pointer-events: none;
}
.sch-result-badge__frame {
  fill: var(--eui-schematic-background);
  stroke: currentColor;
  stroke-width: 1;
}
.sch-result-badge__mark {
  fill: currentColor;
}
.sch-result-badge__sign {
  fill: none;
  stroke: var(--eui-schematic-background);
  stroke-width: 2;
  stroke-linecap: round;
}
.sch-result-badge text {
  fill: var(--eui-schematic-normal);
}
.sch-host--highlight .sch-selection rect {
  stroke: var(--eui-schematic-warning);
}
.sch-junctions {
  fill: var(--eui-schematic-normal);
}
.sch-earthing--fill .sch-earth-fill {
  opacity: 0.16;
}
.sch-earthing--hatch .sch-earth-fill {
  opacity: 0.7;
}
.sch-earth-edge {
  fill: currentColor;
  opacity: 0.85;
}
.sch-earth-hatch {
  stroke: currentColor;
  stroke-width: 1;
  opacity: 0.55;
}
.sch-earth-dot {
  fill: currentColor;
  opacity: 0.6;
}
.sch-selection rect {
  fill: none;
  stroke: var(--eui-schematic-selected);
  stroke-dasharray: 6 3;
  vector-effect: non-scaling-stroke;
}
.sch-ghost {
  opacity: 0.6;
}
.sch-ghost :deep(*) {
  color: var(--eui-schematic-selected);
}
.sch-attach {
  fill: var(--eui-schematic-selected);
}
.sch-port-hover {
  fill: none;
  stroke: var(--eui-schematic-selected);
  vector-effect: non-scaling-stroke;
  stroke-width: 1.5;
}
.sch-wire-preview {
  fill: none;
  stroke: var(--eui-schematic-selected);
  stroke-dasharray: 4 4;
  vector-effect: non-scaling-stroke;
  stroke-width: 1.5;
}
.sch-box {
  fill: color-mix(in srgb, var(--eui-schematic-selected) 12%, transparent);
  stroke: var(--eui-schematic-selected);
}
</style>

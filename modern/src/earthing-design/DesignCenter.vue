<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Centre of the earthing design workbench: tabs of the layouts, the plan,
     and the panels over it (keys of the current tool, voltage map). -->
<template>
  <div ref="root" class="design">
    <EuiTabs
      v-if="(design.list?.layouts.length ?? 0) > 1"
      :model-value="design.layout?.uid ?? ''"
      :tabs="design.list!.layouts.map((item) => ({ id: item.uid, label: item.name }))"
      label="Layouts"
      @update:model-value="design.showLayout"
    />
    <View3D
      v-if="design.layout && design.space"
      :ref="(instance) => (design.plan = instance as unknown as PlanHandle | null)"
      :key="`3d:${design.viewKey}`"
      :layout="design.layout"
      :picture="picture"
      v-model:selection="design.selection"
      :mesh="design.mesh"
      :elements="design.showElements"
      :dark="dark"
      @pointer="onPointer"
      @delete="design.remove"
      @zoom="design.zoom = $event"
    />
    <PlanView
      v-else-if="design.layout"
      :ref="(instance) => (design.plan = instance as unknown as PlanHandle | null)"
      :key="design.viewKey"
      v-model:selection="design.selection"
      v-model:tool="design.tool"
      :layout="design.layout"
      :floating="design.floating"
      :picture="picture"
      :initial-view="design.viewFor(design.viewKey)"
      @pointer="onPointer"
      @view="onView"
      @place="design.place"
      @finish="design.finishDrawing"
      @drop="design.drop"
      @delete="design.remove"
      @rotate="design.rotate"
    />
    <div v-else class="design__empty">
      <template v-if="!design.list">Loading…</template>
      <template v-else-if="!design.list.editable">
        The earthing design of this project was made with a newer version of the program. It is kept in the file, but
        cannot be shown here.
      </template>
      <template v-else>
        <p>
          A layout is the plan of a site with its earth electrodes. Add one, add an earth network of the project to it,
          and draw the electrodes.
        </p>
        <QBtn
          unelevated
          no-caps
          color="primary"
          label="New layout"
          data-testid="layout-first"
          @click="design.addLayout()"
        />
      </template>
    </div>
    <div v-if="design.layout && (design.mapKind || design.space)" class="design__panels">
      <DrawingPanel v-if="design.space" title="3D view" data-testid="space-panel">
        <label class="eui-check">
          <input v-model="design.showElements" type="checkbox" />
          Elements of the calculation
        </label>
        <p v-if="design.showElements && !design.layout.result?.current">Run the calculation to see the elements.</p>
        <p v-else-if="design.showElements && !design.mesh">
          The elements are not in memory. Run the calculation again to see them.
        </p>
        <p v-else-if="design.showElements && design.mesh?.current">
          Stronger colour: more current into the soil, up to {{ short(Math.max(...design.mesh.current)) }} A for one
          element.
        </p>
      </DrawingPanel>
      <DrawingPanel v-if="design.mapKind" :title="mapName" data-testid="map-panel">
        <p v-if="design.mapNotice" class="design__notice">{{ design.mapNotice }}</p>
        <template v-else-if="design.map">
          <p class="design__highest">
            Highest: <strong>{{ short(design.map.max) }} V</strong>
            <template v-if="design.map.at">
              at X {{ design.map.at[0].toFixed(1) }} m, Y {{ design.map.at[1].toFixed(1) }} m
            </template>
          </p>
          <p v-if="design.map.limit !== null" class="design__verdict" :data-ok="design.map.within_limit">
            <EuiIcon :name="design.map.within_limit ? 'success' : 'error'" :size="16" />
            {{ design.map.within_limit ? "Within" : "Above" }} the limit of {{ short(design.map.limit) }} V ({{
              design.map.standard
            }})
          </p>
          <p v-else-if="design.map.kind === 'step'">{{ design.map.standard }} has no limit for the step voltage.</p>
          <ul v-if="picture" class="design__legend" aria-label="Colours">
            <li v-for="band in [...picture.bands].reverse()" :key="band.from">
              <span class="design__swatch" :style="{ background: band.color }" />
              {{ band.over ? `Above the limit (${short(band.from)} V)` : `${short(band.from)} – ${short(band.to)} V` }}
            </li>
          </ul>
          <p v-if="design.map.everywhere" class="eui-hint">
            No outline is connected to an earth network, so this is the touch voltage of {{ networkName }} at every
            place. To check only where metal can be touched, choose an earth network for the outlines.
          </p>
        </template>
      </DrawingPanel>
    </div>
    <ModePanel
      v-if="mode"
      class="design__mode"
      :title="mode.title"
      :shortcuts="mode.shortcuts"
      :insert="insert"
      @cancel="cancel"
      @insert-change="design.setToolValue"
      @done="design.plan?.focus()"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef, watch } from "vue";
import { QBtn } from "quasar";
import type { EuiViewport } from "@kavilgroup/engineering-ui/drawing";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import { EuiTabs } from "@kavilgroup/engineering-ui/navigation";
import DrawingPanel from "../components/DrawingPanel.vue";
import ModePanel, { type InsertProperties } from "../components/ModePanel.vue";
import { mapPicture, type MapPicture } from "./mapPicture";
import { FULL_SCALE, short } from "./plan";
import PlanView from "./PlanView.vue";
import View3D from "./View3D.vue";
import type { PlanPoint } from "./types";
import type { EarthingDesign, PlanHandle } from "./useEarthingDesign";

const props = defineProps<{
  design: EarthingDesign;
  /** Theme shown; the colours of the voltage map follow it. */
  dark: boolean;
  /** The inspector is shown (it has the values of a new electrode). */
  inspector: boolean;
}>();

const root = ref<HTMLElement | null>(null);
const picture = shallowRef<MapPicture | null>(null);
// After the update of the page, so that the colours are those of the new theme
watch(
  () => [props.design.map, props.dark] as const,
  ([map]) => (picture.value = map && root.value ? mapPicture(map, root.value) : null),
  { immediate: true, flush: "post" },
);

const mapName = computed(
  () => props.design.types?.maps.find((item) => item.kind === props.design.mapKind)?.name ?? "Voltage",
);
const networkName = computed(
  () => props.design.layout?.networks.find((item) => item.uid === props.design.network)?.name ?? "",
);

// The design is reactive: assigning its fields is the way the workbench keeps the view state
function onPointer(point: PlanPoint | null, value: number | null) {
  props.design.pointer = point;
  props.design.pointerValue = value;
}
function onView(view: EuiViewport) {
  props.design.rememberView(props.design.viewKey, view);
  props.design.scale = view.scale;
  props.design.zoom = view.scale / FULL_SCALE;
}

function cancel() {
  props.design.cancel();
  props.design.plan?.focus();
}

const DRAW_KEYS: [string, string][] = [
  ["Click", "Add a point"],
  ["Shift", "Straight along X or Y"],
  ["Enter", "Finish (also a double click)"],
  ["Backspace", "Remove the last point"],
  ["Escape", "Cancel (also a right click)"],
];
const mode = computed((): { title: string; shortcuts: [string, string][] } | null => {
  const t = props.design.tool;
  const types = props.design.types;
  if (t.mode === "place") {
    const turn: [string, string][] = "angle" in (props.design.floating?.values ?? {}) ? [["R", "Turn by 90°"]] : [];
    return {
      title: `Place ${types?.electrodes.find((item) => item.type === t.type)?.name.toLowerCase() ?? ""}`,
      shortcuts: [
        ["Click", "Place it"],
        ["Shift+click", "Place it and continue with another"],
        ...turn,
        ["Escape", "Cancel (also a right click)"],
      ],
    };
  }
  if (t.mode === "draw") {
    const name =
      t.what === "strip"
        ? types?.electrodes.find((item) => item.type === t.kind)?.name
        : types?.outlines.find((item) => item.kind === t.kind)?.name;
    return { title: `Draw ${name?.toLowerCase() ?? ""}`, shortcuts: DRAW_KEYS };
  }
  if (t.mode === "move")
    return {
      title: t.copy ? "Paste" : "Move",
      shortcuts: [
        ["Click", t.copy ? "Put the copy down here" : "Put it down here"],
        ["Escape", "Cancel (also a right click)"],
      ],
    };
  return null;
});

/** Values of the new electrode, shown here only while the inspector is hidden: this panel covers the plan. */
const insert = computed<InsertProperties | null>(() => {
  const fields = props.design.newFields;
  if (!fields || !mode.value || props.inspector) return null;
  return { name: mode.value.title, fields: fields.schema, values: fields.values, errors: props.design.errors };
});
</script>

<style scoped>
.design {
  position: relative;
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}
.design__empty {
  max-width: 420px;
  margin: auto;
  padding: var(--eui-space-4);
  color: var(--eui-text-muted);
  text-align: center;
}
.design__panels {
  position: absolute;
  top: var(--eui-space-3);
  right: var(--eui-space-3);
  z-index: 2;
  max-height: calc(100% - 2 * var(--eui-space-3));
  overflow: auto;
}
.design__panels {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
}
.design__panels p {
  margin: 0 0 var(--eui-space-2);
}
.design__verdict {
  display: flex;
  align-items: flex-start;
  gap: var(--eui-space-1);
  color: var(--eui-danger);
}
.design__verdict[data-ok="true"] {
  color: var(--eui-success);
}
.design__legend {
  margin: 0 0 var(--eui-space-2);
  padding: 0;
  list-style: none;
}
.design__legend li {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
}
.design__swatch {
  width: 22px;
  height: 14px;
  border: var(--eui-border-width) solid var(--eui-border);
}
.design__mode {
  position: absolute;
  right: var(--eui-space-3);
  bottom: var(--eui-space-3);
  z-index: 3;
  max-height: calc(100% - 2 * var(--eui-space-3));
  overflow: auto;
}
</style>

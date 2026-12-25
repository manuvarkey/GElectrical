<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Centre of the earthing design workbench: the plan or the 3D view, and the
     panels over it (results, elements in 3D, keys of the current tool). -->
<template>
  <div ref="root" class="design">
    <View3D
      v-if="design.layout && design.space"
      :ref="(instance) => (design.plan = instance as unknown as PlanHandle | null)"
      :key="`3d:${design.viewKey}`"
      :layout="design.layout"
      :picture="picture"
      v-model:selection="design.selection"
      :mesh="design.mesh"
      :density-bands="densityBands"
      :elements="design.showElements"
      :styles="styles"
      :lines="design.lines"
      :grid="design.grid"
      :inset="inset"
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
      :styles="styles"
      :lines="design.lines"
      :grid-shown="design.grid"
      :inset="inset"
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
    <div v-if="design.layout && (design.summary || design.space)" class="design__panels">
      <DesignResults v-if="design.summary" :design="design" :layout="design.layout" :picture="picture" />
      <DrawingPanel v-if="design.space" title="3D view" movable data-testid="space-panel">
        <label
          class="eui-check"
          data-tooltip="The pieces that the electrodes are divided into for the calculation.\nThin strips and rods are drawn wider than they are, so that they can be seen."
        >
          <input v-model="design.showElements" type="checkbox" />
          Elements of the calculation
        </label>
        <p v-if="design.showElements && !design.layout.result?.current">Run the calculation to see the elements.</p>
        <p v-else-if="design.showElements && !design.mesh">
          The elements are not in memory. Run the calculation again to see them.
        </p>
        <template v-else-if="design.showElements && densityBands">
          <p :data-tooltip="DENSITY">Current density at the surface of each element</p>
          <BandLegend :bands="densityBands" unit="A/m²" label="Colours of the current density" />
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
    <EuiDialog v-model="design.askAnalysis" title="Run the network analysis?" :width="440">
      <p class="design__question">
        The earth resistances have changed, so the results of the network analysis are out of date.
        <template v-if="design.layout?.fault">
          The earth currents of this layout come from it (fault at {{ design.layout.fault.name }}) and are taken again
          after the analysis.
        </template>
      </p>
      <template #actions>
        <QBtn flat no-caps label="Not now" @click="design.askAnalysis = false" />
        <QBtn
          unelevated
          no-caps
          color="primary"
          label="Run analysis"
          data-testid="run-analysis"
          @click="design.runAnalysis()"
        />
      </template>
    </EuiDialog>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef, watch } from "vue";
import { QBtn } from "quasar";
import type { EuiViewport } from "@kavilgroup/engineering-ui/drawing";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import DrawingPanel from "../components/DrawingPanel.vue";
import ModePanel, { type InsertProperties } from "../components/ModePanel.vue";
import BandLegend from "./BandLegend.vue";
import DesignResults from "./DesignResults.vue";
import { coloredBands, mapPicture, type ColoredBand, type MapPicture } from "./mapPicture";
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

/** Colours of the current density of the elements. */
const densityBands = shallowRef<ColoredBand[] | null>(null);
watch(
  () => [props.design.mesh?.bands, props.dark] as const,
  ([bands]) => (densityBands.value = bands && root.value ? coloredBands(bands, root.value) : null),
  { immediate: true, flush: "post" },
);
const DENSITY =
  "Current into the soil divided by the surface of the element.\nRed: above the limit, which is for the average of an electrode. A few elements near its ends and edges may be above it.";

const styles = computed(() => props.design.types?.outlines ?? []);
/** Room at the right that the panels take, so that a fitted drawing is beside them (px). */
const inset = computed(() => (props.design.summary || props.design.space ? 320 : 0));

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
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
}
.design__panels p {
  margin: 0 0 var(--eui-space-2);
}
.design__question {
  margin: 0;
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

<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Read-only drawing of a sheet for pickers (B15 link dialog): the scene from
     Python with chosen, choosable and source elements marked. Choosable
     elements toggle with a click, Enter or Space. -->
<template>
  <svg
    class="preview"
    :viewBox="`0 0 ${scene.width} ${scene.height}`"
    preserveAspectRatio="xMidYMid meet"
    role="group"
    :aria-label="label"
    :style="strokeVars"
  >
    <rect class="preview__page" :width="scene.width" :height="scene.height" />
    <g aria-hidden="true">
      <g v-for="(item, i) in scene.frame" :key="i" :transform="item.transform">
        <SceneLayers :layers="item.layers" />
      </g>
    </g>
    <g
      v-for="element in scene.elements"
      :key="element.id"
      :data-id="element.id"
      class="preview__element"
      :class="{
        'preview__element--choice': choices.has(element.id),
        'preview__element--chosen': chosen.includes(element.id),
        'preview__element--source': element.id === source,
      }"
      :role="choices.has(element.id) ? 'checkbox' : undefined"
      :tabindex="choices.has(element.id) ? 0 : undefined"
      :aria-checked="choices.has(element.id) ? chosen.includes(element.id) : undefined"
      :aria-label="choices.has(element.id) ? choices.get(element.id) : undefined"
      @click="toggle(element.id)"
      @keydown.enter.prevent="toggle(element.id)"
      @keydown.space.prevent="toggle(element.id)"
    >
      <rect
        v-if="choices.has(element.id) || element.id === source"
        class="preview__mark"
        :x="element.bbox[0] - 3"
        :y="element.bbox[1] - 3"
        :width="element.bbox[2] + 6"
        :height="element.bbox[3] + 6"
        rx="2"
      />
      <g :transform="element.transform"><SceneLayers :layers="element.layers" /></g>
    </g>
  </svg>
</template>

<script setup lang="ts">
import { computed } from "vue";
import SceneLayers from "../schematic/svg/SceneLayers.vue";
import type { BackendScene } from "../services/types";

const props = defineProps<{
  scene: BackendScene;
  /** Choosable element uids with their accessible names. */
  targets: { uid: string; label: string }[];
  chosen: string[];
  /** The element being linked, marked when on this sheet. */
  source?: string;
  label: string;
}>();
const emit = defineEmits<{ toggle: [uid: string] }>();

const choices = computed(() => new Map(props.targets.map((t) => [t.uid, t.label])));
const strokeVars = computed(() =>
  Object.fromEntries(Object.entries(props.scene.stroke_widths).map(([code, w]) => [`--sch-w-${code}`, String(w)])),
);

function toggle(uid: string) {
  if (choices.value.has(uid)) emit("toggle", uid);
}
</script>

<style scoped>
.preview {
  display: block;
  width: 100%;
  height: 100%;
  /* Lay text out with unrounded glyph advances and no kerning, as the
     backend measures it: at small screen sizes the browser otherwise rounds
     each advance up and labels run past their element boxes */
  text-rendering: geometricPrecision;
  font-kerning: none;
  font-family: var(--gel-drawing-font, osifont), osifont, sans-serif;
  background: var(--eui-panel);
}
.preview__page {
  fill: var(--eui-schematic-background);
}
.preview__mark {
  fill: none;
  stroke: var(--eui-accent);
  stroke-width: 1.5;
  stroke-dasharray: 4 2;
}
.preview__element--choice {
  cursor: pointer;
}
.preview__element--choice:focus-visible {
  outline: none;
}
.preview__element--choice:focus-visible .preview__mark {
  stroke-width: 3;
}
.preview__element--chosen .preview__mark {
  fill: var(--eui-accent-soft);
  stroke-dasharray: none;
}
.preview__element--source .preview__mark {
  stroke: var(--eui-schematic-warning);
  stroke-dasharray: none;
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
:deep(.sch-tone-normal),
:deep(.sch-tone-selected) {
  color: var(--eui-schematic-normal);
}
:deep(.sch-tone-inactive) {
  color: var(--eui-schematic-inactive);
}
:deep(.sch-tone-warning) {
  color: var(--eui-schematic-warning);
}
.preview__element--chosen :deep(.sch-tone-normal) {
  color: var(--eui-schematic-selected);
}
</style>

<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Card over the drawing area (ADR 0067): a title, actions of the header and
     a collapse button. The mode panel and the results panel use it. A movable
     one is dragged by its header; a double click there puts it back. -->
<template>
  <section
    ref="panel"
    class="drawing-panel"
    :class="{ 'drawing-panel--movable': movable }"
    :aria-label="title"
    :style="offset.x || offset.y ? { transform: `translate(${offset.x}px, ${offset.y}px)` } : undefined"
    @pointerdown.stop
  >
    <header
      class="drawing-panel__head"
      @pointerdown="startMove"
      @pointermove="move"
      @pointerup="start = null"
      @pointercancel="start = null"
      @dblclick="offset = { x: 0, y: 0 }"
    >
      <h2 class="drawing-panel__title">{{ title }}</h2>
      <slot name="actions" />
      <button
        type="button"
        class="drawing-panel__button drawing-panel__toggle"
        :aria-expanded="open"
        :aria-label="open ? `Collapse ${title}` : `Expand ${title}`"
        @click="open = !open"
      >
        {{ open ? "−" : "+" }}
      </button>
    </header>
    <div v-if="open" class="drawing-panel__body"><slot /></div>
  </section>
</template>

<script setup lang="ts">
import { ref, shallowRef } from "vue";

const props = defineProps<{ title: string; movable?: boolean }>();
const open = defineModel<boolean>("open", { default: true });

const panel = ref<HTMLElement | null>(null);
/** Distance from the place the page gives the panel (px). */
const offset = shallowRef({ x: 0, y: 0 });
const start = shallowRef<{ x: number; y: number } | null>(null);

function startMove(event: PointerEvent) {
  if (!props.movable || event.button !== 0 || (event.target as Element).closest("button, [tabindex]")) return;
  start.value = { x: event.clientX - offset.value.x, y: event.clientY - offset.value.y };
  (event.currentTarget as Element).setPointerCapture?.(event.pointerId);
}
function move(event: PointerEvent) {
  const box = panel.value?.getBoundingClientRect();
  const area = panel.value?.closest(".design, .drawing")?.getBoundingClientRect();
  if (!start.value || !box || !area) return;
  // The header stays inside the drawing area
  const home = { left: box.left - offset.value.x, top: box.top - offset.value.y };
  const within = (value: number, low: number, high: number) => Math.min(Math.max(value, low), Math.max(low, high));
  offset.value = {
    x: within(event.clientX - start.value.x, area.left - home.left, area.right - box.width - home.left),
    y: within(event.clientY - start.value.y, area.top - home.top, area.bottom - 40 - home.top),
  };
}
</script>

<style scoped>
.drawing-panel {
  box-sizing: border-box;
  width: 300px;
  padding: var(--eui-space-2) var(--eui-space-3);
  background: var(--eui-raised);
  color: var(--eui-text);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  box-shadow: var(--eui-shadow);
  font-size: var(--eui-font-size-small);
}
.drawing-panel__head {
  display: flex;
  align-items: center;
  gap: var(--eui-space-1);
}
/* Not with overflow on the parent: it would cut off a moved panel */
.drawing-panel--movable .drawing-panel__body {
  max-height: 58vh;
  overflow: auto;
}
.drawing-panel--movable .drawing-panel__head {
  cursor: move;
  touch-action: none;
}
.drawing-panel__title {
  flex: 1;
  min-width: 0;
  margin: 0;
  font-size: var(--eui-font-size);
  font-weight: 600;
  line-height: var(--eui-line-height);
}
.drawing-panel__body {
  margin-top: var(--eui-space-1);
}
/* Also for the buttons that a panel puts in the header */
.drawing-panel__button,
:slotted(.drawing-panel__button) {
  min-height: 24px;
  padding: 0 var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: transparent;
  color: inherit;
  font: inherit;
  cursor: pointer;
}
.drawing-panel__toggle {
  min-width: 24px;
  padding: 0;
}
.drawing-panel__button:hover,
:slotted(.drawing-panel__button:hover) {
  background: var(--eui-hover);
}
.drawing-panel__button:focus-visible,
:slotted(.drawing-panel__button:focus-visible) {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
</style>

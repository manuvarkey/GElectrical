<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Card over the drawing area (ADR 0067): a title, actions of the header and
     a collapse button. The mode panel and the results panel use it. -->
<template>
  <section class="drawing-panel" :aria-label="title" @pointerdown.stop>
    <header class="drawing-panel__head">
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
defineProps<{ title: string }>();
const open = defineModel<boolean>("open", { default: true });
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

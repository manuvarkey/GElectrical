<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Two panes side by side with a draggable, keyboard-operable splitter.
     The first pane starts at `fraction` of the width and keeps its share
     when the dialog is resized. `collapsed` hides the second pane. -->
<template>
  <div ref="root" class="split" :style="{ gridTemplateColumns: columns }">
    <div class="split__pane"><slot name="start" /></div>
    <EuiSplitter
      v-if="!collapsed"
      orientation="vertical"
      :label="label"
      :model-value="share * width"
      :min="minStart"
      :max="Math.max(minStart, width - minEnd)"
      :direction="1"
      @update:model-value="resize"
    />
    <div v-show="!collapsed" class="split__pane"><slot name="end" /></div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { EuiSplitter } from "@kavilgroup/engineering-ui/workspace";

const props = withDefaults(
  defineProps<{ fraction: number; label: string; minStart?: number; minEnd?: number; collapsed?: boolean }>(),
  { minStart: 160, minEnd: 200, collapsed: false },
);

const root = ref<HTMLElement | null>(null);
const width = ref(0);
const share = ref(props.fraction);
const columns = computed(() =>
  props.collapsed
    ? "minmax(0, 1fr)"
    : width.value
      ? `${Math.round(share.value * width.value)}px var(--eui-splitter-size) minmax(0, 1fr)`
      : `minmax(0, ${props.fraction}fr) var(--eui-splitter-size) minmax(0, ${1 - props.fraction}fr)`,
);

function resize(value: number) {
  if (width.value) share.value = value / width.value;
}

let observer: ResizeObserver | null = null;
onMounted(() => {
  const el = root.value;
  if (!el) return;
  const measure = () => (width.value = el.clientWidth);
  measure();
  observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
  observer?.observe(el);
});
onBeforeUnmount(() => observer?.disconnect());
</script>

<style scoped>
.split {
  display: grid;
  column-gap: var(--eui-space-2);
  min-height: 0;
}
.split__pane {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  min-width: 0;
  min-height: 0;
}
</style>

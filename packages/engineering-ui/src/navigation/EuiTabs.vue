<!--
  SPDX-License-Identifier: MIT
  Copyright (c) 2026 Manu Varkey
  Adapted from GEstimator modern/src/components/SettingsTabs.vue at b658e6d4
  Styles adapted from GEstimator modern/src/style.css (.settings-tabs) at b658e6d4

  Tab strip without animation: one tab stop, arrow keys, Home and End move
  and select (automatic activation). The selected tab has an accent
  underline. The host shows the matching panel. A strip wider than its box
  scrolls horizontally and keeps the selected tab in view.
-->
<template>
  <div ref="list" class="eui-tabs" role="tablist" :aria-label="label">
    <button
      v-for="tab in tabs"
      :id="`${uid}-${tab.id}`"
      :key="tab.id"
      type="button"
      role="tab"
      class="eui-plain-button eui-tabs__tab"
      :tabindex="tab.id === modelValue ? 0 : -1"
      :aria-selected="tab.id === modelValue"
      :data-testid="tab.testid"
      :disabled="disabled"
      @click="select(tab.id)"
      @keydown="keydown"
    >
      {{ tab.label }}
    </button>
  </div>
</template>

<script setup lang="ts">
import { nextTick, ref, useId, watch } from "vue";
import { moveRovingFocus } from "../composables/rovingFocus";

export interface EuiTab {
  id: string;
  label: string;
  /** `data-testid` of the tab button. */
  testid?: string;
}

export interface EuiTabsProps {
  tabs: EuiTab[];
  /** Accessible name of the tab strip. */
  label: string;
  disabled?: boolean;
}

const props = withDefaults(defineProps<EuiTabsProps>(), { disabled: false });
const modelValue = defineModel<string>({ required: true });

const uid = useId();
const list = ref<HTMLElement>();

function select(id: string) {
  modelValue.value = id;
}

function keydown(event: KeyboardEvent) {
  const items = Array.from(list.value?.querySelectorAll<HTMLElement>('[role="tab"]') ?? []);
  const index = moveRovingFocus(event, items, "horizontal");
  if (index >= 0) select(props.tabs[index]!.id);
}

watch(
  modelValue,
  async (id) => {
    await nextTick();
    const tab = list.value?.querySelector<HTMLElement>(`#${CSS.escape(`${uid}-${id}`)}`);
    tab?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  },
  { immediate: true },
);
</script>

<style scoped>
.eui-tabs {
  display: flex;
  flex: none;
  gap: var(--eui-space-1);
  padding: 0 var(--eui-space-2);
  overflow-x: auto;
  scrollbar-width: none;
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
  background: var(--eui-panel);
}
.eui-tabs::-webkit-scrollbar {
  display: none;
}
.eui-tabs__tab {
  flex: none;
  padding: var(--eui-space-3) var(--eui-space-4);
  border-bottom: 2px solid transparent;
  color: var(--eui-text-muted);
  white-space: nowrap;
}
.eui-tabs__tab:not(:disabled):hover {
  color: var(--eui-text);
}
.eui-tabs__tab[aria-selected="true"] {
  color: var(--eui-accent);
  border-bottom-color: var(--eui-accent);
}
.eui-tabs__tab:focus-visible {
  outline-offset: -2px;
}
</style>

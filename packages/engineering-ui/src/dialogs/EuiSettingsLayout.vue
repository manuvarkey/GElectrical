<!--
  SPDX-License-Identifier: MIT
  Copyright (c) 2026 Manu Varkey

  Layout of a settings dialog: a rail of pages (icon, label and the number
  of changed settings) on the left; a search field and a "Changed" filter
  above the scrolling settings on the right. While a search or the filter
  is active no page is current: the host shows matches from every page.
  The host renders the settings in the default slot; `toolbar-end` adds
  actions after the filter. Keyboard: arrow keys, Home and End move in the
  rail; Ctrl+F (or / outside text fields) focuses the search; Escape in a
  non-empty search clears it. Layout pattern from Open Planner Studio's
  settings dialog; written for EngineeringUI.
-->
<template>
  <div ref="root" class="eui-settings" :aria-label="label" role="group">
    <nav class="eui-settings__rail" :aria-label="`${label} pages`">
      <button
        v-for="(item, index) in pages"
        :key="item.id"
        ref="railItems"
        type="button"
        class="eui-settings__page"
        :class="{ 'eui-settings__page--active': !filtering && item.id === page }"
        :aria-current="!filtering && item.id === page ? 'page' : undefined"
        :tabindex="index === railIndex ? 0 : -1"
        :data-page="item.id"
        @click="choose(item.id)"
        @keydown="railKeydown"
      >
        <EuiIcon v-if="item.icon" :name="item.icon" :size="16" />
        <span class="eui-settings__page-label">{{ item.label }}</span>
        <span v-if="item.changed" class="eui-settings__count" :aria-label="`${item.changed} ${changedLabel}`">{{
          item.changed
        }}</span>
      </button>
    </nav>
    <div class="eui-settings__main">
      <div class="eui-settings__toolbar">
        <div class="eui-search eui-settings__search">
          <label :for="`${uid}-search`" class="eui-visually-hidden">{{ searchLabel }}</label>
          <EuiIcon name="search" :size="14" />
          <input
            :id="`${uid}-search`"
            ref="search"
            class="eui-settings__search-input"
            type="search"
            :value="query"
            :placeholder="searchLabel"
            autocomplete="off"
            data-testid="settings-search"
            @input="emit('update:query', ($event.target as HTMLInputElement).value)"
            @keydown.esc="clearSearch"
          />
        </div>
        <button
          type="button"
          class="eui-settings__filter"
          :class="{ 'eui-settings__filter--active': changedOnly }"
          :aria-pressed="changedOnly"
          :disabled="!changedCount && !changedOnly"
          data-testid="settings-changed"
          @click="emit('update:changedOnly', !changedOnly)"
        >
          {{ changedLabel }} ({{ changedCount }})
        </button>
        <slot name="toolbar-end" />
      </div>
      <div class="eui-settings__body">
        <p v-if="empty" class="eui-settings__empty" role="status">
          {{ query.trim() ? `${noMatchLabel} “${query.trim()}”` : noChangesLabel }}
        </p>
        <slot v-else />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useId } from "vue";
import EuiIcon from "../icons/EuiIcon.vue";
import type { EuiIconName } from "../icons/iconPaths";
import { moveRovingFocus } from "../composables/rovingFocus";

export interface EuiSettingsPage {
  id: string;
  label: string;
  icon?: EuiIconName;
  /** Number of changed settings on the page (shown as a badge when > 0). */
  changed?: number;
}

export interface EuiSettingsLayoutProps {
  pages: EuiSettingsPage[];
  /** Current page (v-model:page). */
  page: string;
  /** Search text (v-model:query). */
  query?: string;
  /** Show changed settings only (v-model:changed-only). */
  changedOnly?: boolean;
  /** Changed settings in all pages. */
  changedCount?: number;
  /** No setting matches the search or the filter (the host decides). */
  empty?: boolean;
  label?: string;
  searchLabel?: string;
  changedLabel?: string;
  noMatchLabel?: string;
  noChangesLabel?: string;
}

const props = withDefaults(defineProps<EuiSettingsLayoutProps>(), {
  query: "",
  changedOnly: false,
  changedCount: 0,
  empty: false,
  label: "Settings",
  searchLabel: "Search settings",
  changedLabel: "Changed",
  noMatchLabel: "No settings match",
  noChangesLabel: "No changed settings",
});
const emit = defineEmits<{
  "update:page": [page: string];
  "update:query": [query: string];
  "update:changedOnly": [value: boolean];
}>();

const uid = useId();
const root = ref<HTMLElement | null>(null);
const search = ref<HTMLInputElement | null>(null);
const railItems = ref<HTMLButtonElement[]>([]);
const filtering = computed(() => !!props.query.trim() || props.changedOnly);
const railIndex = computed(() =>
  Math.max(
    0,
    props.pages.findIndex((item) => item.id === props.page),
  ),
);

function choose(id: string) {
  if (props.query) emit("update:query", "");
  if (props.changedOnly) emit("update:changedOnly", false);
  if (id !== props.page) emit("update:page", id);
}

function railKeydown(event: KeyboardEvent) {
  const index = moveRovingFocus(event, railItems.value, "vertical");
  if (index >= 0) choose(props.pages[index]!.id);
}

function clearSearch(event: KeyboardEvent) {
  if (!props.query) return;
  event.stopPropagation();
  emit("update:query", "");
}

function isTextEntry(target: EventTarget | null) {
  return (
    target instanceof HTMLElement &&
    (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName))
  );
}

function globalKeydown(event: KeyboardEvent) {
  if (event.defaultPrevented || !root.value || !(event.target instanceof Node)) return;
  if (!root.value.closest('[role="dialog"]')?.contains(event.target) && !root.value.contains(event.target)) return;
  const find = event.key.toLowerCase() === "f" && (event.ctrlKey || event.metaKey) && !event.altKey;
  const slash = event.key === "/" && !event.ctrlKey && !event.metaKey && !isTextEntry(event.target);
  if (!find && !slash) return;
  event.preventDefault();
  search.value?.focus();
  search.value?.select();
}

onMounted(() => document.addEventListener("keydown", globalKeydown));
onBeforeUnmount(() => document.removeEventListener("keydown", globalKeydown));

defineExpose({ focusSearch: () => search.value?.focus() });
</script>

<style scoped>
.eui-settings {
  display: flex;
  height: 100%;
  min-height: 0;
  color: var(--eui-text);
}
.eui-settings__rail {
  display: flex;
  flex: none;
  flex-direction: column;
  gap: 2px;
  width: 168px;
  padding: var(--eui-space-3) var(--eui-space-2);
  overflow-y: auto;
  border-inline-end: var(--eui-border-width) solid var(--eui-border-soft);
  background: var(--eui-frame);
}
.eui-settings__page {
  display: flex;
  align-items: center;
  gap: var(--eui-space-3);
  min-height: var(--eui-row-height);
  padding: var(--eui-space-2) var(--eui-space-3);
  border: 0;
  border-radius: var(--eui-radius);
  background: transparent;
  color: var(--eui-text-muted);
  font: inherit;
  font-weight: 500;
  text-align: start;
  cursor: pointer;
}
.eui-settings__page:hover {
  background: var(--eui-hover);
  color: var(--eui-text);
}
.eui-settings__page:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: -2px;
}
.eui-settings__page--active {
  background: var(--eui-accent-soft);
  color: var(--eui-text);
  font-weight: 600;
  box-shadow: inset 3px 0 0 var(--eui-accent);
}
.eui-settings__page--active :deep(svg) {
  color: var(--eui-icon-accent);
}
.eui-settings__page-label {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
.eui-settings__count {
  min-width: 18px;
  padding: 0 var(--eui-space-1);
  border-radius: 999px;
  background: var(--eui-accent-fill);
  color: var(--eui-on-accent);
  font-size: var(--eui-font-size-caption);
  font-weight: 600;
  line-height: 18px;
  text-align: center;
}
.eui-settings__main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  background: var(--eui-panel);
}
.eui-settings__toolbar {
  display: flex;
  flex: none;
  align-items: center;
  gap: var(--eui-space-3);
  padding: var(--eui-space-3) var(--eui-space-4);
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
}
.eui-settings__search {
  flex: 1;
  min-width: 0;
}
.eui-settings__search-input {
  flex: 1;
  min-width: 0;
}
.eui-settings__filter {
  flex: none;
  min-height: var(--eui-control-height);
  padding: 0 var(--eui-space-4);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: transparent;
  color: var(--eui-text);
  font: inherit;
  white-space: nowrap;
  cursor: pointer;
}
.eui-settings__filter:hover:not(:disabled) {
  background: var(--eui-hover);
}
.eui-settings__filter:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: 1px;
}
.eui-settings__filter--active {
  border-color: var(--eui-accent);
  background: var(--eui-accent-soft);
  font-weight: 600;
}
.eui-settings__filter:disabled {
  color: var(--eui-text-disabled);
  cursor: default;
}
.eui-settings__body {
  /* Containing block of absolutely positioned content (visually hidden
     labels): without it they overflow the dialog instead of this body */
  position: relative;
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}
.eui-settings__empty {
  margin: var(--eui-space-6) var(--eui-space-4);
  color: var(--eui-text-muted);
  text-align: center;
}
</style>

<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Component palette (B01): element types of the backend catalogue in palette
     order and groups, with the legacy icons and tooltips and a search filter.
     Advanced elements show with advanced mode (A14, a program setting). -->
<template>
  <section class="palette" aria-label="Elements">
    <div class="palette__search">
      <EuiIcon name="search" :size="16" />
      <input
        v-model="query"
        type="search"
        class="palette__input"
        placeholder="Search elements"
        aria-label="Search elements"
        data-testid="palette-search"
      />
    </div>
    <p v-if="!catalog" class="palette__empty">Loading elements…</p>
    <p v-else-if="!groups.length" class="palette__empty">No element matches “{{ query }}”.</p>
    <div v-for="group in groups" :key="group.name" class="palette__group" role="group" :aria-label="group.name">
      <h3 class="palette__heading">{{ group.name }}</h3>
      <ul class="palette__list">
        <li v-for="type in group.types" :key="type.code">
          <button
            type="button"
            class="palette__item"
            :class="{ 'palette__item--active': type.code === activeCode }"
            :aria-pressed="type.code === activeCode"
            :title="type.tooltip || type.name"
            :data-code="type.code"
            @click="emit('insert', type.code)"
          >
            <img v-if="iconUrl(type.icon)" class="palette__icon" :src="iconUrl(type.icon)!" alt="" />
            <span v-else class="palette__icon" />
            <span class="palette__name">{{ type.name }}</span>
          </button>
        </li>
      </ul>
    </div>
    <label class="palette__advanced">
      <input
        type="checkbox"
        :checked="advanced"
        data-testid="advanced-mode"
        @change="emit('advanced', ($event.target as HTMLInputElement).checked)"
      />
      Advanced elements
    </label>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import type { ElementCatalog, ElementType } from "../services/types";

const props = defineProps<{
  catalog: ElementCatalog | null;
  icons: Record<string, string>;
  advanced: boolean;
  activeCode: string | null;
}>();
const emit = defineEmits<{ insert: [code: string]; advanced: [value: boolean] }>();

const query = ref("");
const urls = computed(
  () =>
    new Map(
      Object.entries(props.icons).map(([name, svg]) => [
        name,
        `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`,
      ]),
    ),
);

function iconUrl(name: string | null): string | null {
  return name ? (urls.value.get(name) ?? null) : null;
}

const groups = computed(() => {
  const catalog = props.catalog;
  if (!catalog) return [];
  const needle = query.value.trim().toLowerCase();
  const match = (type: ElementType) =>
    !needle || type.name.toLowerCase().includes(needle) || (type.group ?? "").toLowerCase().includes(needle);
  return catalog.groups
    .map((name) => ({ name, types: catalog.types.filter((t) => t.group === name && match(t)) }))
    .filter((group) => group.types.length);
});
</script>

<style scoped>
.palette {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  padding: var(--eui-space-2);
}
.palette__search {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  padding: 0 var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-field);
  color: var(--eui-text-muted);
}
.palette__input {
  flex: 1;
  min-width: 0;
  min-height: var(--eui-row-height);
  border: 0;
  background: transparent;
  color: var(--eui-text);
  font: inherit;
  outline: none;
}
.palette__search:focus-within {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.palette__heading {
  margin: var(--eui-space-2) var(--eui-space-1) var(--eui-space-1);
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
  font-weight: 600;
}
.palette__list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.palette__item {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  width: 100%;
  min-height: var(--eui-row-height);
  padding: 2px var(--eui-space-2);
  border: 0;
  border-radius: var(--eui-radius);
  background: transparent;
  color: var(--eui-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.palette__item:hover {
  background: var(--eui-hover);
}
.palette__item--active {
  background: var(--eui-selection);
}
.palette__item:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.palette__icon {
  flex: none;
  width: 24px;
  height: 24px;
}

:global([data-theme="dark"]) .palette__icon {
  filter: invert(0.9);
}
.palette__name {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.palette__empty {
  margin: var(--eui-space-2);
  color: var(--eui-text-muted);
}
.palette__advanced {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  margin-top: var(--eui-space-2);
  padding: 0 var(--eui-space-1);
}
</style>

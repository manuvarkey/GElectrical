<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Blocks panel (ADR 0085): the bundled and the user's reusable blocks by
     category. A click takes a block to the drawing, where it is placed like a
     paste. Only blocks of the user can be deleted, after a question. -->
<template>
  <section class="blocks" aria-label="Blocks">
    <div class="eui-search">
      <EuiIcon name="search" :size="16" />
      <input
        v-model="query"
        type="search"
        placeholder="Search blocks"
        aria-label="Search blocks"
        data-testid="blocks-search"
      />
    </div>
    <p v-if="!blocks" class="eui-empty blocks__empty">Loading blocks…</p>
    <p v-else-if="!groups.length" class="eui-empty blocks__empty">No block matches “{{ query }}”.</p>
    <!-- A search opens every category that has a match -->
    <details
      v-for="group in groups"
      :key="group.name"
      class="blocks__group"
      :open="!!query.trim() || opened.has(group.name)"
      @toggle="onToggle(group.name, ($event.target as HTMLDetailsElement).open)"
    >
      <summary class="blocks__heading"><EuiIcon name="chevron" :size="14" />{{ group.name }}</summary>
      <ul class="blocks__list">
        <li v-for="block in group.blocks" :key="`${block.source}:${block.id}`" class="blocks__row">
          <button
            type="button"
            class="blocks__item"
            :class="{ 'blocks__item--active': isActive(block) }"
            :aria-pressed="isActive(block)"
            :disabled="!!block.error || disabled"
            :data-tooltip="block.error ?? tooltip(block)"
            :data-block="block.id"
            @click="emit('insert', block)"
          >
            <span class="blocks__name">{{ block.name }}</span>
            <span v-if="block.error" class="blocks__error">Cannot be used: {{ block.error }}</span>
          </button>
          <button
            v-if="block.source === 'user'"
            type="button"
            class="blocks__delete"
            :aria-label="`Delete block ${block.name}`"
            data-tooltip="Delete this block from your library"
            @click="toDelete = block"
          >
            <EuiIcon name="trash" :size="16" />
          </button>
        </li>
      </ul>
    </details>
    <p class="eui-hint blocks__hint">
      To add a block, select elements on the drawing and choose Save as block on the Home tab.
    </p>
    <EuiDialog
      :model-value="!!toDelete"
      title="Delete block"
      apply-label="Delete"
      :width="420"
      @apply="confirmDelete"
      @cancel="toDelete = null"
    >
      <p>Delete “{{ toDelete?.name }}” from your library? This cannot be undone. Elements placed from it stay.</p>
    </EuiDialog>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import type { BlockEntry } from "../services/types";

const props = defineProps<{
  blocks: BlockEntry[] | null;
  /** `source:id` of the block being placed. */
  active: string | null;
  disabled?: boolean;
}>();
const emit = defineEmits<{ insert: [block: BlockEntry]; delete: [block: BlockEntry] }>();

const query = ref("");
const opened = ref(new Set<string>());
const toDelete = ref<BlockEntry | null>(null);

function onToggle(name: string, open: boolean) {
  // Categories opened by a search close again with it
  if (query.value.trim()) return;
  if (open) opened.value.add(name);
  else opened.value.delete(name);
}

function isActive(block: BlockEntry) {
  return props.active === `${block.source}:${block.id}`;
}

function tooltip(block: BlockEntry) {
  return block.description || block.name;
}

function confirmDelete() {
  if (toDelete.value) emit("delete", toDelete.value);
  toDelete.value = null;
}

/** Categories in the order of the list; each word of the search has to match. */
const groups = computed(() => {
  const words = query.value.toLowerCase().split(/\s+/).filter(Boolean);
  const byName = new Map<string, BlockEntry[]>();
  for (const block of props.blocks ?? []) {
    const text = `${block.name} ${block.category} ${block.description}`.toLowerCase();
    if (!words.every((word) => text.includes(word))) continue;
    const name = block.category || "Other files";
    byName.set(name, [...(byName.get(name) ?? []), block]);
  }
  return [...byName].map(([name, blocks]) => ({ name, blocks }));
});
</script>

<style scoped>
.blocks {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  padding: var(--eui-space-2);
}
.blocks__heading {
  display: flex;
  align-items: center;
  gap: var(--eui-space-1);
  padding: var(--eui-space-1);
  border-radius: var(--eui-radius);
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
  font-weight: 600;
  cursor: pointer;
}
/* The chevron points down when the category is open */
.blocks__group[open] > .blocks__heading > :deep(svg) {
  transform: rotate(90deg);
}
.blocks__heading:hover {
  background: var(--eui-hover);
}
.blocks__list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.blocks__row {
  display: flex;
  align-items: center;
}
.blocks__item {
  display: flex;
  flex: 1;
  flex-direction: column;
  justify-content: center;
  min-width: 0;
  min-height: var(--eui-row-height);
  padding: var(--eui-space-1) var(--eui-space-2);
  border: 0;
  border-radius: var(--eui-radius);
  background: transparent;
  color: var(--eui-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.blocks__item:disabled {
  color: var(--eui-text-muted);
  cursor: default;
}
.blocks__item:hover:not(:disabled) {
  background: var(--eui-hover);
}
.blocks__item--active {
  background: var(--eui-selection);
}
.blocks__item:focus-visible,
.blocks__delete:focus-visible,
.blocks__heading:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.blocks__error {
  font-size: var(--eui-font-size-small);
}
.blocks__delete {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: var(--eui-row-height);
  height: var(--eui-row-height);
  padding: 0;
  border: 0;
  border-radius: var(--eui-radius);
  background: transparent;
  color: var(--eui-text-muted);
  cursor: pointer;
}
.blocks__delete:hover {
  background: var(--eui-hover);
  color: var(--eui-danger);
}
.blocks__empty,
.blocks__hint {
  margin: var(--eui-space-2);
}
</style>

<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Blocks panel (ADR 0085): the bundled and the user's reusable blocks by
     category, the variants of a family as one item. A click takes a block to the
     drawing, where it is placed like a paste and the options can be changed. Only blocks of the user can be deleted, after a question. -->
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
        <li v-for="item in group.items" :key="item.key" class="blocks__row">
          <button
            type="button"
            class="blocks__item"
            :class="{ 'blocks__item--active': isActive(item) }"
            :aria-pressed="isActive(item)"
            :disabled="!!item.selected.error || disabled"
            :data-tooltip="tooltip(item)"
            :data-block="item.selected.id"
            @click="emit('insert', item.selected)"
          >
            <span class="blocks__name">{{ item.name }}</span>
            <span v-if="item.selected.error" class="blocks__detail">Cannot be used: {{ item.selected.error }}</span>
            <span v-else-if="item.selected.note" class="blocks__detail">{{ item.selected.note }}</span>
            <span v-else-if="item.variants.length > 1" class="blocks__detail">{{ optionNames(item) }}</span>
          </button>
          <button
            v-if="item.selected.source === 'user'"
            type="button"
            class="blocks__delete"
            :aria-label="`Delete block ${item.name}`"
            data-tooltip="Delete this block from your library"
            @click="toDelete = placed(item) ?? item.selected"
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
      <p>
        Delete “{{ toDelete && variantLabel(toDelete) }}” from your library? This cannot be undone. Elements placed from
        it stay.
      </p>
    </EuiDialog>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import { blockItems, blockKey, variantLabel, type BlockItem } from "../blocks";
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

/** The variant of the item that is being placed. */
function placed(item: BlockItem) {
  return item.variants.find((block) => blockKey(block) === props.active);
}

function isActive(item: BlockItem) {
  return !!placed(item);
}

function optionNames(item: BlockItem) {
  return `Options: ${Object.keys(item.selected.options).join(", ")}`;
}

function tooltip({ selected }: BlockItem) {
  return selected.error ?? (selected.description || selected.name);
}

function confirmDelete() {
  if (toDelete.value) emit("delete", toDelete.value);
  toDelete.value = null;
}

/** Categories in the order of the list. */
const groups = computed(() => {
  const byName = new Map<string, BlockItem[]>();
  for (const item of blockItems(props.blocks ?? [], query.value)) {
    const name = item.category || "Other files";
    byName.set(name, [...(byName.get(name) ?? []), item]);
  }
  return [...byName].map(([name, items]) => ({ name, items }));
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
.blocks__detail {
  color: var(--eui-text-muted);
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

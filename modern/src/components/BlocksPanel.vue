<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Blocks panel (ADR 0085): the blocks of the user on top, then the standard
     library, each by category. A click takes a block to the drawing, where it is
     placed like a paste and its options can be changed. -->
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
    <template v-else>
      <section
        v-for="library in libraries"
        :key="library.source"
        class="blocks__library"
        :class="`blocks__library--${library.source}`"
        :aria-label="library.title"
      >
        <h3 class="blocks__title">{{ library.title }}</h3>
        <!-- A search opens every category that has a match -->
        <details
          v-for="category in library.categories"
          :key="category.name"
          class="blocks__category"
          :open="searching || isOpen(library.source, category.name)"
          @toggle="onToggle(library.source, category.name, ($event.target as HTMLDetailsElement).open)"
        >
          <summary class="blocks__heading"><EuiIcon name="chevron" :size="14" />{{ category.name }}</summary>
          <ul class="blocks__list">
            <li v-for="block in category.blocks" :key="block.item.variants[0]!.id" class="blocks__row">
              <button
                type="button"
                class="blocks__item"
                :class="{ 'blocks__item--active': isPlaced(block) }"
                :aria-pressed="isPlaced(block)"
                :disabled="!!block.item.error || disabled"
                :data-tooltip="block.item.error ?? (block.variant.description || block.item.name)"
                :data-block="block.variant.id"
                @click="emit('insert', block)"
              >
                <span class="blocks__name">{{ block.item.name }}</span>
                <span v-if="detail(block)" class="blocks__detail">{{ detail(block) }}</span>
              </button>
              <button
                v-if="library.source === 'user'"
                type="button"
                class="blocks__delete"
                :aria-label="`Delete block ${block.item.name}`"
                data-tooltip="Delete this block from your library"
                @click="toDelete = isPlaced(block) ? placed : block"
              >
                <EuiIcon name="trash" :size="16" />
              </button>
            </li>
          </ul>
        </details>
        <p v-if="library.source === 'user' && !library.categories.length" class="eui-hint blocks__empty">
          Select elements on the drawing and choose Save as block on the Home tab.
        </p>
      </section>
      <p v-if="!libraries.length" class="eui-empty blocks__empty">No block matches “{{ query }}”.</p>
    </template>
    <EuiDialog
      :model-value="!!toDelete"
      title="Delete block"
      apply-label="Delete"
      :width="420"
      @apply="confirmDelete"
      @cancel="toDelete = null"
    >
      <p>
        Delete “{{ toDelete && blockLabel(toDelete) }}” from your library? This cannot be undone. Elements placed from
        it stay.
      </p>
    </EuiDialog>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import { blockLabel, findBlocks } from "../composables/useBlocks";
import type { PlacedBlock } from "../schematic/tools";
import type { BlockItem } from "../services/types";

const props = defineProps<{
  blocks: BlockItem[] | null;
  /** The block being placed. */
  placed: PlacedBlock | null;
  disabled?: boolean;
}>();
const emit = defineEmits<{ insert: [block: PlacedBlock]; delete: [block: PlacedBlock] }>();

const TITLES = { user: "My blocks", bundled: "Standard blocks" };
const query = ref("");
const searching = computed(() => !!query.value.trim());
const toDelete = ref<PlacedBlock | null>(null);
/** Categories opened or closed by the user. At first only the user's own are open. */
const toggled = ref(new Map<string, boolean>());

function isOpen(source: string, category: string) {
  return toggled.value.get(`${source}:${category}`) ?? source === "user";
}

function onToggle(source: string, category: string, open: boolean) {
  // Categories opened by a search close again with it
  if (!searching.value) toggled.value.set(`${source}:${category}`, open);
}

/** Whether a variant of the block is being placed. The list may have been read again since. */
function isPlaced({ item }: PlacedBlock) {
  const placed = props.placed;
  return item.source === placed?.item.source && item.variants.some((variant) => variant.id === placed.variant.id);
}

function detail({ item }: PlacedBlock) {
  if (item.error) return `Cannot be used: ${item.error}`;
  return item.variants.length > 1 ? `Options: ${Object.keys(item.variants[0]!.options).join(", ")}` : "";
}

function confirmDelete() {
  if (toDelete.value) emit("delete", toDelete.value);
  toDelete.value = null;
}

/** The libraries with their categories, in the order of the list. A search leaves out a library without a match. */
const libraries = computed(() => {
  const found = findBlocks(props.blocks ?? [], query.value);
  return (["user", "bundled"] as const)
    .map((source) => {
      const blocks = found.filter((block) => block.item.source === source);
      const names = [...new Set(blocks.map((block) => block.item.category))];
      const categories = names.map((name) => ({
        name: name || "Files with errors",
        blocks: blocks.filter((block) => block.item.category === name),
      }));
      return { source, title: TITLES[source], categories };
    })
    .filter((library) => library.categories.length || !searching.value);
});
</script>

<style scoped>
.blocks {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  padding: var(--eui-space-2);
}
.blocks__library {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-1);
}
/* The user's own blocks stand out from the standard ones */
.blocks__library--user {
  margin-bottom: var(--eui-space-1);
  padding: var(--eui-space-1) var(--eui-space-2);
  border-left: 3px solid var(--eui-accent);
}
.blocks__library--user > .blocks__title {
  color: var(--eui-accent);
}
.blocks__title {
  margin: 0;
  font-size: inherit;
  font-weight: 600;
  line-height: var(--eui-line-height);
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
.blocks__category[open] > .blocks__heading > :deep(svg) {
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
.blocks__empty {
  margin: var(--eui-space-2);
}
</style>

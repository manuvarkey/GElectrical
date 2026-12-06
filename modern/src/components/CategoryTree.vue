<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Library tree shared by the database dialog and the load profile library:
     categories as bold rows with a count, their items indented under them
     with tree guide lines, search matches highlighted. Categories are
     collapsed unless there is only one or a search is active; Up/Down move,
     Right/Left open and close, Enter or a double click activates an item.
     The host filters `categories`; keys are `category \0 item`. -->
<template>
  <ul ref="tree" class="tree" role="tree" :aria-label="label" @keydown="onKey">
    <li
      v-for="group in categories"
      :key="group.category"
      role="treeitem"
      :aria-expanded="isOpen(group.category)"
      :aria-selected="false"
      :aria-label="`${group.category} (${group.items.length})`"
      class="tree__category"
      :tabindex="focusKey === categoryKey(group.category) ? 0 : -1"
      :data-key="categoryKey(group.category)"
      @focus.self="focusKey = categoryKey(group.category)"
    >
      <div class="tree__row tree__row--category" @click="toggle(group.category)">
        <EuiIcon
          name="chevron"
          :size="14"
          class="tree__chevron"
          :class="{ 'tree__chevron--open': isOpen(group.category) }"
        />
        <span class="tree__category-name"
          ><template v-for="(part, i) in highlight(group.category)" :key="i"
            ><mark v-if="part.match">{{ part.text }}</mark
            ><template v-else>{{ part.text }}</template></template
          ></span
        >
        <span class="tree__count">{{ group.items.length }}</span>
      </div>
      <ul v-if="isOpen(group.category)" role="group">
        <li
          v-for="item in group.items"
          :key="item"
          role="treeitem"
          :aria-selected="selected === itemKey(group.category, item)"
          class="tree__row tree__row--item"
          :class="{ 'tree__row--selected': selected === itemKey(group.category, item) }"
          :tabindex="focusKey === itemKey(group.category, item) ? 0 : -1"
          :data-key="itemKey(group.category, item)"
          :data-item="item"
          @click="selected = itemKey(group.category, item)"
          @dblclick="emit('activate', group.category, item)"
          @focus="focusKey = itemKey(group.category, item)"
        >
          <template v-for="(part, i) in highlight(item)" :key="i"
            ><mark v-if="part.match">{{ part.text }}</mark
            ><template v-else>{{ part.text }}</template></template
          >
        </li>
      </ul>
    </li>
  </ul>
</template>

<script setup lang="ts">
import { nextTick, ref, watch } from "vue";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";

export interface TreeCategory {
  category: string;
  items: string[];
}

const props = defineProps<{ categories: TreeCategory[]; search?: string; label: string }>();
const emit = defineEmits<{ activate: [category: string, item: string] }>();
/** Chosen item key (`category \0 item`), or "". */
const selected = defineModel<string>("selected", { default: "" });
/** Categories opened by the user. */
const opened = defineModel<Set<string>>("opened", { default: () => new Set() });

const tree = ref<HTMLElement | null>(null);
const focusKey = ref("");

const categoryKey = (category: string) => `c\u0000${category}`;
const itemKey = (category: string, item: string) => `${category}\u0000${item}`;

/** Text split around the search text (case-insensitive) for highlighting. */
function highlight(text: string): { text: string; match: boolean }[] {
  const key = (props.search ?? "").trim().toLowerCase();
  if (!key) return [{ text, match: false }];
  const parts: { text: string; match: boolean }[] = [];
  const lower = text.toLowerCase();
  let start = 0;
  for (let at = lower.indexOf(key); at >= 0; at = lower.indexOf(key, at + key.length)) {
    if (at > start) parts.push({ text: text.slice(start, at), match: false });
    parts.push({ text: text.slice(at, at + key.length), match: true });
    start = at + key.length;
  }
  if (start < text.length) parts.push({ text: text.slice(start), match: false });
  return parts;
}

function isOpen(category: string) {
  return props.categories.length === 1 || !!(props.search ?? "").trim() || opened.value.has(category);
}

function toggle(category: string, open = !isOpen(category)) {
  const next = new Set(opened.value);
  if (open) next.add(category);
  else next.delete(category);
  opened.value = next;
}

/** Visible rows of the tree in order. */
function rows(): HTMLElement[] {
  return Array.from(tree.value?.querySelectorAll<HTMLElement>("[data-key]") ?? []);
}

function onKey(event: KeyboardEvent) {
  const list = rows();
  const index = list.findIndex((row) => row.dataset.key === focusKey.value);
  const row = list[index];
  const key = focusKey.value;
  const category = key.startsWith("c\u0000") ? key.slice(2) : null;
  let next = -1;
  if (event.key === "ArrowDown") next = Math.min(list.length - 1, index + 1);
  else if (event.key === "ArrowUp") next = Math.max(0, index - 1);
  else if (event.key === "Home") next = 0;
  else if (event.key === "End") next = list.length - 1;
  else if (event.key === "ArrowRight" && category) toggle(category, true);
  else if (event.key === "ArrowLeft") {
    if (category) toggle(category, false);
    else {
      // From an item to its category
      const parent = row?.parentElement?.closest<HTMLElement>(".tree__category");
      if (parent) next = list.indexOf(parent);
    }
  } else if (event.key === "Enter" || event.key === " ") {
    if (category) toggle(category);
    else if (key) {
      if (event.key === "Enter" && selected.value === key) {
        const [group, item] = key.split("\u0000") as [string, string];
        emit("activate", group, item);
      }
      selected.value = key;
    }
  } else return;
  event.preventDefault();
  event.stopPropagation();
  if (next >= 0 && list[next]) {
    focusKey.value = list[next]!.dataset.key ?? "";
    list[next]!.focus();
    if (!focusKey.value.startsWith("c\u0000")) selected.value = focusKey.value;
  }
}

/** Selects and scrolls to an item key if it is shown (returns whether it was). */
async function reveal(key: string): Promise<boolean> {
  await nextTick();
  const row = rows().find((item) => item.dataset.key === key);
  if (!row) return false;
  selected.value = key;
  focusKey.value = key;
  row.scrollIntoView({ block: "center" });
  return true;
}

// One tab stop: the first row until the user moves
watch(
  () => props.categories,
  async () => {
    await nextTick();
    if (!rows().some((row) => row.dataset.key === focusKey.value)) focusKey.value = rows()[0]?.dataset.key ?? "";
  },
  { immediate: true },
);

defineExpose({ reveal });
</script>

<style scoped>
.tree {
  flex: 1;
  min-height: 160px;
  margin: 0;
  padding: var(--eui-space-1) 0;
  overflow: auto;
  list-style: none;
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-field);
}
.tree ul {
  margin: 0;
  padding: 0;
  list-style: none;
}
.tree__row {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  min-height: var(--eui-row-height);
  padding: 0 var(--eui-space-4);
  cursor: pointer;
  white-space: nowrap;
}
.tree__row:hover {
  background: var(--eui-hover);
}
.tree__category:focus {
  outline: none;
}
.tree__category:focus-visible > .tree__row--category,
.tree__row:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: calc(-1 * var(--eui-focus-width));
}
.tree__chevron {
  flex: none;
  color: var(--eui-icon);
}
.tree__chevron--open {
  transform: rotate(90deg);
}
.tree__row--category {
  font-weight: 600;
}
.tree__category-name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
}
.tree__count {
  color: var(--eui-text-muted);
  font-weight: normal;
  font-size: var(--eui-font-size-small);
}
/* Items indented under their category with tree guide lines: a vertical
   line from the chevron and a short connector to each item */
.tree ul[role="group"] {
  margin-left: calc(var(--eui-space-4) + 7px);
}
.tree__row--item {
  position: relative;
  padding-left: calc(14px + var(--eui-space-4));
  overflow: hidden;
  text-overflow: ellipsis;
}
.tree__row--item::before,
.tree__row--item::after {
  content: "";
  position: absolute;
  left: 0;
  border-color: var(--eui-border);
  pointer-events: none;
}
.tree__row--item::before {
  top: 0;
  bottom: 0;
  border-left: var(--eui-border-width) solid var(--eui-border);
}
.tree__row--item:last-child::before {
  bottom: 50%;
}
.tree__row--item::after {
  top: 50%;
  width: 10px;
  border-top: var(--eui-border-width) solid var(--eui-border);
}
.tree__row--selected,
.tree__row--selected:hover {
  background: var(--eui-selection);
}
.tree mark {
  background: var(--eui-accent-soft);
  color: inherit;
  border-radius: 2px;
}
</style>

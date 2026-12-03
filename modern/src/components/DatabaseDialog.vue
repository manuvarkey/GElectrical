<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Load values from database (C07): searchable list of the element's
     equipment library (user library first, C08) grouped by category, with the
     values of the chosen item. Enter or a double click applies; Python
     converts and applies the values (library.apply, one undo entry). -->
<template>
  <EuiDialog
    :model-value="!!request"
    :title="`Load from database – ${request?.name ?? ''}`"
    apply-label="Apply"
    :apply-disabled="!selected"
    :width="size[0]"
    :height="size[1]"
    resizable
    @resize="(w, h) => setView('database_dialog', [w, h])"
    @update:model-value="(open) => !open && emit('cancel')"
    @apply="apply"
  >
    <template #description>{{ catalogue?.database ?? "Loading…" }}</template>
    <div class="database">
      <div class="database__list">
        <label class="eui-visually-hidden" :for="`${uid}-search`">Search the database</label>
        <input
          :id="`${uid}-search`"
          v-model="search"
          class="eui-input eui-input--block"
          type="search"
          placeholder="Search"
          autocomplete="off"
          data-testid="database-search"
        />
        <!-- Categories as a tree: collapsed unless there is only one category
             or a search is active; Up/Down move, Right/Left open and close,
             Enter applies an item (double click as well) -->
        <ul
          ref="tree"
          class="database__items"
          role="tree"
          aria-label="Database items"
          data-testid="database-items"
          @keydown="onTreeKey"
        >
          <li
            v-for="group in catalogue?.categories ?? []"
            :key="group.category"
            role="treeitem"
            :aria-expanded="isOpen(group.category)"
            :aria-selected="false"
            :aria-label="`${group.category} (${group.items.length})`"
            class="database__category"
            :tabindex="focusKey === categoryKey(group.category) ? 0 : -1"
            :data-key="categoryKey(group.category)"
            @focus.self="focusKey = categoryKey(group.category)"
          >
            <div class="database__row database__row--category" @click="toggle(group.category)">
              <EuiIcon
                name="chevron"
                :size="14"
                class="database__chevron"
                :class="{ 'database__chevron--open': isOpen(group.category) }"
              />
              <span class="database__category-name"
                ><template v-for="(part, i) in highlight(group.category)" :key="i"
                  ><mark v-if="part.match">{{ part.text }}</mark
                  ><template v-else>{{ part.text }}</template></template
                ></span
              >
              <span class="database__count">{{ group.items.length }}</span>
            </div>
            <ul v-if="isOpen(group.category)" role="group">
              <li
                v-for="item in group.items"
                :key="item"
                role="treeitem"
                :aria-selected="selected === itemKey(group.category, item)"
                class="database__row database__row--item"
                :class="{ 'database__row--selected': selected === itemKey(group.category, item) }"
                :tabindex="focusKey === itemKey(group.category, item) ? 0 : -1"
                :data-key="itemKey(group.category, item)"
                :data-item="item"
                @click="selected = itemKey(group.category, item)"
                @dblclick="apply"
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
        <p v-if="catalogue && !catalogue.categories.length" class="eui-empty">No matching items.</p>
      </div>
      <table v-if="values" class="eui-table database__values" aria-label="Item values" data-testid="database-values">
        <tbody>
          <tr v-for="row in valueRows" :key="row.code" :data-code="row.code">
            <th scope="row">{{ row.caption }}</th>
            <td>
              {{ row.value }}<span v-if="row.unit && row.value !== ''" class="database__unit"> {{ row.unit }}</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else class="eui-empty">Choose an item to see its values.</p>
    </div>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, shallowRef, useId, watch } from "vue";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import { setView, viewBox } from "../viewState";
import type { FieldSchema, LibraryCatalogue } from "../services/types";

export interface DatabaseRequest {
  /** Element whose database is listed (the first of several). */
  uid: string;
  uids: string[];
  name: string;
}

const props = defineProps<{
  request: DatabaseRequest | null;
  load: (uid: string, search: string) => Promise<LibraryCatalogue>;
  item: (uid: string, category: string, item: string) => Promise<Record<string, string>>;
  /** Fields of the element: captions and units of the database columns. */
  fields?: FieldSchema[];
}>();
const emit = defineEmits<{ cancel: []; apply: [category: string, item: string] }>();

const uid = useId();
const search = ref("");
const selected = ref("");
const catalogue = shallowRef<LibraryCatalogue | null>(null);
const values = shallowRef<Record<string, string> | null>(null);
const opened = ref(new Set<string>());
const focusKey = ref("");
const tree = ref<HTMLElement | null>(null);
let token = 0;
let restore = "";
/** Open categories and the chosen item per element type, while the app runs. */
const remembered = new Map<string, { opened: Set<string>; selected: string }>();
/** Item values with the captions and units of the element's fields (column code otherwise). */
const valueRows = computed(() => {
  const schema = new Map((props.fields ?? []).map((field) => [field.code, field]));
  return Object.entries(values.value ?? {}).map(([code, value]) => {
    const field = schema.get(code);
    return { code, caption: field?.caption || code, unit: field?.unit ?? "", value: String(value ?? "") };
  });
});

/** Text split around the search text (case-insensitive) for highlighting. */
function highlight(text: string): { text: string; match: boolean }[] {
  const key = search.value.trim().toLowerCase();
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

/** Saved dialog size (read when the dialog opens). */
const size = computed<[number, number]>(() => (props.request ? viewBox("database_dialog", [960, 620]) : [960, 620]));

const categoryKey = (category: string) => `c\u0000${category}`;
const itemKey = (category: string, item: string) => `${category}\u0000${item}`;

function isOpen(category: string) {
  const groups = catalogue.value?.categories ?? [];
  return groups.length === 1 || !!search.value.trim() || opened.value.has(category);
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

function onTreeKey(event: KeyboardEvent) {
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
      const parent = row?.parentElement?.closest<HTMLElement>(".database__category");
      if (parent) next = list.indexOf(parent);
    }
  } else if (event.key === "Enter" || event.key === " ") {
    if (category) toggle(category);
    else if (key) {
      if (event.key === "Enter" && selected.value === key) apply();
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

async function refresh() {
  const request = props.request;
  if (!request) return;
  const current = ++token;
  const result = await props.load(request.uid, search.value).catch(() => null);
  if (current !== token) return;
  catalogue.value = result;
  await nextTick();
  // The item chosen last time for this element type
  if (restore) {
    const key = restore;
    restore = "";
    const row = rows().find((item) => item.dataset.key === key);
    if (row) {
      selected.value = key;
      focusKey.value = key;
      row.scrollIntoView({ block: "center" });
    }
  }
  // One tab stop: the first row until the user moves
  if (!rows().some((row) => row.dataset.key === focusKey.value)) focusKey.value = rows()[0]?.dataset.key ?? "";
}

watch(
  () => props.request,
  (request) => {
    search.value = "";
    selected.value = "";
    const last = request ? remembered.get(request.name) : undefined;
    opened.value = new Set(last?.opened ?? []);
    // The category of the remembered item opens with it
    if (last?.selected) opened.value.add(last.selected.split("\u0000")[0]!);
    focusKey.value = "";
    restore = last?.selected ?? "";
    values.value = null;
    catalogue.value = null;
    if (request) void refresh();
  },
);
watch(search, () => void refresh());
watch(selected, async (key) => {
  const request = props.request;
  values.value = null;
  if (!request || !key) return;
  const [category, item] = key.split("\u0000") as [string, string];
  values.value = await props.item(request.uid, category, item).catch(() => null);
});

watch([opened, selected], () => {
  if (props.request) remembered.set(props.request.name, { opened: new Set(opened.value), selected: selected.value });
});

function apply() {
  if (!selected.value) return;
  const [category, item] = selected.value.split("\u0000") as [string, string];
  emit("apply", category, item);
}
</script>

<style scoped>
.database {
  display: grid;
  grid-template-columns: minmax(0, 3fr) minmax(0, 2fr);
  gap: var(--eui-space-5);
  height: 100%;
  min-height: 280px;
}
.database__list {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  min-width: 0;
}
.database__items {
  flex: 1;
  min-height: 200px;
  margin: 0;
  padding: var(--eui-space-1) 0;
  overflow: auto;
  list-style: none;
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-field);
}
.database__items ul {
  margin: 0;
  padding: 0;
  list-style: none;
}
.database__row {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  min-height: var(--eui-row-height);
  padding: 0 var(--eui-space-4);
  cursor: pointer;
  white-space: nowrap;
}
.database__row:hover {
  background: var(--eui-hover);
}
.database__category:focus {
  outline: none;
}
.database__category:focus-visible > .database__row--category,
.database__row:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: calc(-1 * var(--eui-focus-width));
}
.database__chevron {
  flex: none;
  color: var(--eui-icon);
  transition: transform 0.1s;
}
.database__chevron--open {
  transform: rotate(90deg);
}
.database__row--category {
  font-weight: 600;
}
.database__category-name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
}
.database__count {
  color: var(--eui-text-muted);
  font-weight: normal;
  font-size: var(--eui-font-size-small);
}
/* Items indented under their category with tree guide lines: a vertical
   line from the chevron and a short connector to each item */
.database__items ul[role="group"] {
  margin-left: calc(var(--eui-space-4) + 7px);
}
.database__row--item {
  position: relative;
  padding-left: calc(14px + var(--eui-space-4));
  overflow: hidden;
  text-overflow: ellipsis;
}
.database__row--item::before,
.database__row--item::after {
  content: "";
  position: absolute;
  left: 0;
  border-color: var(--eui-border);
  pointer-events: none;
}
.database__row--item::before {
  top: 0;
  bottom: 0;
  border-left: var(--eui-border-width) solid var(--eui-border);
}
.database__row--item:last-child::before {
  bottom: 50%;
}
.database__row--item::after {
  top: 50%;
  width: 10px;
  border-top: var(--eui-border-width) solid var(--eui-border);
}
.database__row--selected,
.database__row--selected:hover {
  background: var(--eui-selection);
}
.database__items mark {
  background: var(--eui-accent-soft);
  color: inherit;
  border-radius: 2px;
}
.database__unit {
  margin-left: 0.3em;
  color: var(--eui-text-muted);
}
.database__values th {
  white-space: normal;
}
.database__values {
  align-self: start;
  overflow: auto;
  max-height: 100%;
}
</style>

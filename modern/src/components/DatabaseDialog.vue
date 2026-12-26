<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Load values from database (C07): searchable list of the element's
     equipment library (with the items of the user library, C08) grouped by category, with the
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
        <CategoryTree
          ref="tree"
          v-model:selected="selected"
          v-model:opened="opened"
          :categories="catalogue?.categories ?? []"
          :search="search"
          label="Database items"
          data-testid="database-items"
          @activate="apply"
        />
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
import CategoryTree from "./CategoryTree.vue";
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
const tree = ref<InstanceType<typeof CategoryTree> | null>(null);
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

/** Saved dialog size (read when the dialog opens). */
const size = computed<[number, number]>(() => (props.request ? viewBox("database_dialog", [960, 620]) : [960, 620]));

async function refresh() {
  const request = props.request;
  if (!request) return;
  const current = ++token;
  const result = await props.load(request.uid, search.value).catch(() => null);
  if (current !== token) return;
  catalogue.value = result;
  // The item chosen last time for this element type
  if (restore) {
    const key = restore;
    restore = "";
    await nextTick();
    await tree.value?.reveal(key);
  }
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
.database__unit {
  margin-left: 0.3em;
  color: var(--eui-text-muted);
}
/* Fixed columns: a long value such as the source must not squeeze the
   captions, which wrap between words (as in the property inspector) */
.database__values th {
  width: 42%;
  padding-right: var(--eui-space-4);
  white-space: normal;
  overflow-wrap: break-word;
}
.database__values {
  table-layout: fixed;
  align-self: start;
  overflow: auto;
  max-height: 100%;
}
</style>

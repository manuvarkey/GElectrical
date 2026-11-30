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
    :width="720"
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
          class="database__search"
          type="search"
          placeholder="Search"
          autocomplete="off"
          data-testid="database-search"
        />
        <select
          v-model="selected"
          class="database__items"
          size="14"
          aria-label="Database items"
          data-testid="database-items"
          @dblclick="apply"
        >
          <optgroup v-for="group in catalogue?.categories ?? []" :key="group.category" :label="group.category">
            <option v-for="item in group.items" :key="item" :value="`${group.category}\u0000${item}`">
              {{ item }}
            </option>
          </optgroup>
        </select>
        <p v-if="catalogue && !catalogue.categories.length" class="database__empty">No matching items.</p>
      </div>
      <table v-if="values" class="database__values" aria-label="Item values" data-testid="database-values">
        <tbody>
          <tr v-for="(value, code) in values" :key="code">
            <th scope="row">{{ code }}</th>
            <td>{{ value }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="database__empty">Choose an item to see its values.</p>
    </div>
  </EuiDialog>
</template>

<script setup lang="ts">
import { ref, shallowRef, useId, watch } from "vue";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import type { LibraryCatalogue } from "../services/types";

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
}>();
const emit = defineEmits<{ cancel: []; apply: [category: string, item: string] }>();

const uid = useId();
const search = ref("");
const selected = ref("");
const catalogue = shallowRef<LibraryCatalogue | null>(null);
const values = shallowRef<Record<string, string> | null>(null);
let token = 0;

async function refresh() {
  const request = props.request;
  if (!request) return;
  const current = ++token;
  const result = await props.load(request.uid, search.value).catch(() => null);
  if (current === token) catalogue.value = result;
}

watch(
  () => props.request,
  (request) => {
    search.value = "";
    selected.value = "";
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

function apply() {
  if (!selected.value) return;
  const [category, item] = selected.value.split("\u0000") as [string, string];
  emit("apply", category, item);
}
</script>

<style scoped>
.database {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: var(--eui-space-4);
  min-height: 320px;
}
.database__list {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  min-width: 0;
}
.database__search,
.database__items {
  width: 100%;
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-field);
  color: var(--eui-text);
  font: inherit;
}
.database__search {
  height: var(--eui-control-height);
  padding: 0 var(--eui-space-3);
}
.database__items {
  flex: 1;
  min-height: 280px;
}
.database__items:focus-visible,
.database__search:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: -1px;
}
.database__values {
  align-self: start;
  width: 100%;
  border-collapse: collapse;
  font-variant-numeric: tabular-nums;
}
.database__values th,
.database__values td {
  padding: var(--eui-space-1) var(--eui-space-2);
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
  text-align: left;
  font-weight: normal;
  overflow-wrap: anywhere;
}
.database__values th {
  color: var(--eui-text-muted);
}
.database__empty {
  color: var(--eui-text-muted);
}
</style>

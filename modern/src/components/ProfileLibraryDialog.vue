<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Load profile library (load_profiles.csv) for the load profile editor:
     search and the category tree of the database dialog (CategoryTree), with
     a preview of the chosen profile, what its value 1.0 stands for and its source. Add (or a double click / Enter) adds a
     copy of it to the editor's draft. -->
<template>
  <EuiDialog
    :model-value="modelValue"
    title="Add load profile from library"
    apply-label="Add"
    :apply-disabled="selectedIndex < 0"
    :width="760"
    @update:model-value="emit('update:modelValue', $event)"
    @apply="add"
  >
    <div class="library">
      <div class="library__list">
        <label class="eui-visually-hidden" :for="`${uid}-search`">Search the library</label>
        <input
          :id="`${uid}-search`"
          v-model="search"
          class="eui-input eui-input--block"
          type="search"
          placeholder="Search"
          autocomplete="off"
          data-testid="profile-library-search"
        />
        <CategoryTree
          v-model:selected="selected"
          v-model:opened="opened"
          :categories="categories"
          :search="search"
          label="Library load profiles"
          data-testid="profile-library"
          @activate="add"
        />
        <p v-if="!categories.length" class="eui-empty">
          {{ library.length ? "No matching profiles." : "The library is unavailable." }}
        </p>
      </div>
      <div class="library__preview">
        <EuiCurveEditor
          v-if="previewPoints.length"
          :points="previewPoints"
          :label="`Library profile ${selectedProfile?.item ?? ''}`"
          :x="axes.x"
          :y="axes.y"
          :x-step="axes.xStep"
          :y-step="axes.yStep"
          mode="profile"
          readonly
        />
        <p v-else class="eui-empty">Choose a profile to see it.</p>
        <dl
          v-if="selectedProfile && (selectedProfile.basis || selectedProfile.source)"
          class="library__about"
          data-testid="profile-about"
        >
          <template v-if="selectedProfile.basis">
            <dt>Basis: {{ selectedProfile.basis.toLowerCase() }}</dt>
            <dd>{{ selectedProfile.basis_help }}</dd>
          </template>
          <template v-if="selectedProfile.source">
            <dt>Source</dt>
            <dd>{{ selectedProfile.source }}</dd>
          </template>
        </dl>
      </div>
    </div>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, ref, useId, watch } from "vue";
import { EuiCurveEditor, type EuiPoint } from "@kavilgroup/engineering-ui/charts";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import CategoryTree, { type TreeCategory } from "./CategoryTree.vue";
import { modelPoints, profileAxes } from "../charts";
import type { LibraryProfile } from "../services/types";

const props = defineProps<{ modelValue: boolean; library: LibraryProfile[] }>();
const emit = defineEmits<{ "update:modelValue": [value: boolean]; add: [index: number] }>();

const uid = useId();
const axes = profileAxes();
const search = ref("");
const selected = ref("");
const opened = ref(new Set<string>());

const key = (entry: LibraryProfile) => `${entry.category}\u0000${entry.item}`;

/** Categories with the items matching the search (category or item text). */
const categories = computed<TreeCategory[]>(() => {
  const text = search.value.trim().toLowerCase();
  const out: TreeCategory[] = [];
  for (const entry of props.library) {
    const category = entry.category.toLowerCase();
    if (text && !category.includes(text) && !entry.item.toLowerCase().includes(text)) continue;
    let group = out.find((g) => g.category === entry.category);
    if (!group) out.push((group = { category: entry.category, items: [] }));
    group.items.push(entry.item);
  }
  return out;
});

const selectedIndex = computed(() => props.library.findIndex((entry) => key(entry) === selected.value));
const selectedProfile = computed(() => props.library[selectedIndex.value]);
const previewPoints = computed<EuiPoint[]>(() => {
  const model = selectedProfile.value?.profile[1][0];
  return model ? modelPoints(model) : [];
});

watch(
  () => props.modelValue,
  (open) => {
    if (open) search.value = "";
  },
);

function add() {
  if (selectedIndex.value < 0) return;
  emit("add", selectedIndex.value);
  emit("update:modelValue", false);
}
</script>

<style scoped>
.library {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: var(--eui-space-5);
  height: min(65vh, 500px);
}
.library__list {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  min-width: 0;
  min-height: 0;
}
.library__preview {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-3);
  min-width: 0;
  min-height: 0;
}
.library__preview > :first-child {
  flex: 1;
  min-height: 0;
}
/* Long texts scroll and leave the chart its room */
.library__about {
  flex: none;
  max-height: 45%;
  overflow: auto;
  margin: 0;
}
.library__about dt {
  font-weight: 600;
}
.library__about dd {
  margin: 0 0 var(--eui-space-2);
  color: var(--eui-text-muted);
}
</style>

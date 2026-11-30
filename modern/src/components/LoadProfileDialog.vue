<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Load profile editor (D01): add, delete, rename and edit the project's
     daily load profiles, import profiles from the library
     (load_profiles.csv). Changes stay in the dialog until Apply, which sends
     them as one change (loadprofiles.set, one undo entry, as the legacy
     editor); Python validates them. -->
<template>
  <EuiDialog
    :model-value="!!profiles"
    title="Load profiles"
    :width="900"
    @update:model-value="(open) => !open && emit('close')"
  >
    <div v-if="draft" class="profiles">
      <div class="profiles__list">
        <label class="eui-visually-hidden" :for="`${uid}-list`">Load profiles</label>
        <select :id="`${uid}-list`" v-model="current" class="profiles__select" size="10" data-testid="profile-list">
          <option v-for="(entry, key) in draft" :key="key" :value="key">{{ entry[0] || "(untitled)" }}</option>
        </select>
        <div class="profiles__buttons">
          <QBtn class="eui-compact" flat no-caps label="Add" data-testid="profile-add" @click="add" />
          <QBtn
            class="eui-compact"
            flat
            no-caps
            label="Delete"
            :disable="Object.keys(draft).length < 2"
            data-testid="profile-delete"
            @click="remove"
          />
        </div>
        <label class="profiles__caption" :for="`${uid}-library`">Add from library</label>
        <select
          :id="`${uid}-library`"
          class="profiles__select"
          data-testid="profile-library"
          v-model="libraryChoice"
          :disabled="!library.length"
        >
          <option value="">{{ library.length ? "Choose a library profile…" : "Library unavailable" }}</option>
          <optgroup v-for="group in libraryGroups" :key="group.category" :label="group.category">
            <option v-for="entry in group.items" :key="entry.index" :value="entry.index">{{ entry.item }}</option>
          </optgroup>
        </select>
      </div>
      <div v-if="entry" class="profiles__edit">
        <label class="profiles__caption" :for="`${uid}-title`">Title</label>
        <input
          :id="`${uid}-title`"
          class="profiles__title"
          :value="entry[0]"
          data-testid="profile-title"
          @change="rename(($event.target as HTMLInputElement).value)"
        />
        <div class="profiles__chart">
          <EuiCurveEditor
            :points="points"
            :label="`Load profile ${entry[0]}`"
            :x="axes.x"
            :y="axes.y"
            :x-step="axes.xStep"
            :y-step="axes.yStep"
            :min-points="2"
            :error="error"
            mode="profile"
            @change="setPoints"
          />
        </div>
      </div>
    </div>
    <template #actions>
      <QBtn flat no-caps label="Cancel" @click="emit('close')" />
      <QBtn
        unelevated
        no-caps
        color="primary"
        label="Apply"
        :disable="!changed"
        data-testid="profiles-apply"
        @click="draft && emit('apply', draft)"
      />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, ref, useId, watch } from "vue";
import { QBtn } from "quasar";
import type { EuiPoint } from "@kavilgroup/engineering-ui/charts";
import { EuiCurveEditor } from "@kavilgroup/engineering-ui/charts";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { GRAPH_MODE, modelPoints, profileAxes } from "../charts";
import type { LibraryProfile, LoadProfiles } from "../services/types";

const props = defineProps<{ profiles: LoadProfiles | null; library: LibraryProfile[]; error?: string }>();
const emit = defineEmits<{ close: []; apply: [profiles: LoadProfiles] }>();

const uid = useId();
const draft = ref<LoadProfiles | null>(null);
const current = ref("");
const changed = ref(false);
const libraryChoice = ref("");
const axes = profileAxes();

watch(
  () => props.profiles,
  (profiles) => {
    draft.value = profiles ? clone(profiles) : null;
    current.value = profiles ? (Object.keys(profiles)[0] ?? "") : "";
    changed.value = false;
  },
  { immediate: true },
);

const entry = computed(() => (draft.value && current.value ? draft.value[current.value] : undefined));
const points = computed<EuiPoint[]>(() => {
  const model = entry.value?.[1][0];
  return model ? modelPoints(model) : [];
});

const libraryGroups = computed(() => {
  const groups: { category: string; items: { index: number; item: string }[] }[] = [];
  props.library.forEach((entry, index) => {
    let group = groups.find((g) => g.category === entry.category);
    if (!group) groups.push((group = { category: entry.category, items: [] }));
    group.items.push({ index, item: entry.item });
  });
  return groups;
});

/** Deep copy of plain JSON data (also of reactive proxies, which structuredClone refuses). */
function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function newKey(): string {
  return crypto.randomUUID();
}

function update(mutate: (profiles: LoadProfiles) => void) {
  if (!draft.value) return;
  const next = clone(draft.value);
  mutate(next);
  draft.value = next;
  changed.value = true;
}

/** Legacy Add: a copy of the current profile titled "Untitled". */
function add() {
  const source = entry.value;
  const key = newKey();
  update((profiles) => {
    profiles[key] = ["Untitled", source ? clone(source[1]) : []];
  });
  current.value = key;
}

function remove() {
  const keys = Object.keys(draft.value ?? {});
  const index = keys.indexOf(current.value);
  if (index < 0 || keys.length < 2) return;
  update((profiles) => {
    delete profiles[current.value];
  });
  current.value = keys[index > 0 ? index - 1 : 1]!;
}

function rename(title: string) {
  const key = current.value;
  update((profiles) => {
    if (profiles[key]) profiles[key][0] = title;
  });
}

function setPoints(next: EuiPoint[]) {
  const key = current.value;
  update((profiles) => {
    const model = profiles[key]?.[1][0];
    if (!profiles[key]) return;
    const updated = {
      mode: model?.mode ?? GRAPH_MODE.profile,
      title: model?.title ?? "",
      xval: next.map((p) => p[0]),
      yval: next.map((p) => p[1]),
    };
    profiles[key][1] = [updated, ...profiles[key][1].slice(1)];
  });
}

watch(libraryChoice, (value) => {
  if (value === "") return;
  libraryChoice.value = "";
  importProfile(Number(value));
});

function importProfile(index: number) {
  const item = props.library[index];
  if (!item) return;
  const key = newKey();
  update((profiles) => {
    profiles[key] = clone(item.profile);
  });
  current.value = key;
}
</script>

<style scoped>
.profiles {
  display: grid;
  grid-template-columns: minmax(200px, 1fr) minmax(0, 3fr);
  gap: var(--eui-space-4);
  height: min(60vh, 480px);
}
.profiles__list,
.profiles__edit {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  min-width: 0;
  min-height: 0;
}
.profiles__select,
.profiles__title {
  width: 100%;
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-field);
  color: var(--eui-text);
  font: inherit;
}
.profiles__title {
  height: var(--eui-control-height);
  padding: 0 var(--eui-space-3);
}
.profiles__select:focus-visible,
.profiles__title:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: -1px;
}
.profiles__buttons {
  display: flex;
  gap: var(--eui-space-2);
}
.profiles__buttons :deep(.q-btn) {
  color: var(--eui-accent);
}
.profiles__caption {
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
}
.profiles__chart {
  flex: 1;
  min-height: 0;
}
</style>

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
    <SplitPane v-if="draft" class="profiles" :fraction="1 / 3" label="Resize the profile list">
      <template #start>
        <div class="profiles__list">
          <!-- Profile list: rows in the style of the library trees; Up/Down,
               Home and End move the choice -->
          <ul
            ref="list"
            class="profiles__items"
            role="listbox"
            aria-label="Load profiles"
            tabindex="0"
            :aria-activedescendant="current ? `${uid}-p-${current}` : undefined"
            data-testid="profile-list"
            @keydown="onListKey"
          >
            <li
              v-for="(item, key) in draft"
              :id="`${uid}-p-${key}`"
              :key="key"
              role="option"
              class="profiles__item"
              :class="{ 'profiles__item--selected': key === current }"
              :aria-selected="key === current"
              :data-key="key"
              @click="current = String(key)"
            >
              {{ item[0] || "(untitled)" }}
            </li>
          </ul>
          <div class="profiles__buttons">
            <QBtn class="eui-compact" flat no-caps color="accent" label="Add" data-testid="profile-add" @click="add" />
            <QBtn
              class="eui-compact"
              flat
              no-caps
              color="accent"
              label="Delete"
              :disable="Object.keys(draft).length < 2"
              data-testid="profile-delete"
              @click="remove"
            />
            <QBtn
              class="eui-compact"
              flat
              no-caps
              color="accent"
              label="From library…"
              :disable="!library.length"
              data-testid="profile-from-library"
              @click="libraryOpen = true"
            />
          </div>
        </div>
      </template>
      <template #end>
        <div v-if="entry" class="profiles__edit">
          <label class="eui-visually-hidden" :for="`${uid}-title`">Title</label>
          <input
            :id="`${uid}-title`"
            class="eui-input eui-input--block"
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
      </template>
    </SplitPane>
    <ProfileLibraryDialog v-model="libraryOpen" :library="library" @add="importProfile" />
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
import { computed, nextTick, ref, useId, watch } from "vue";
import { QBtn } from "quasar";
import type { EuiPoint } from "@kavilgroup/engineering-ui/charts";
import { EuiCurveEditor } from "@kavilgroup/engineering-ui/charts";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { GRAPH_MODE, modelPoints, profileAxes } from "../charts";
import type { LibraryProfile, LoadProfiles } from "../services/types";
import ProfileLibraryDialog from "./ProfileLibraryDialog.vue";
import SplitPane from "./SplitPane.vue";

const props = defineProps<{
  profiles: LoadProfiles | null;
  library: LibraryProfile[];
  error?: string;
  /** Profile shown first (a load profile field's value); the first profile when missing. */
  start?: string;
}>();
const emit = defineEmits<{ close: []; apply: [profiles: LoadProfiles] }>();

const uid = useId();
const draft = ref<LoadProfiles | null>(null);
const current = ref("");
const changed = ref(false);
const libraryOpen = ref(false);
const list = ref<HTMLElement | null>(null);
const axes = profileAxes();

watch(
  () => props.profiles,
  (profiles) => {
    draft.value = profiles ? clone(profiles) : null;
    current.value = !profiles
      ? ""
      : props.start && props.start in profiles
        ? props.start
        : (Object.keys(profiles)[0] ?? "");
    changed.value = false;
  },
  { immediate: true },
);

const entry = computed(() => (draft.value && current.value ? draft.value[current.value] : undefined));
const points = computed<EuiPoint[]>(() => {
  const model = entry.value?.[1][0];
  return model ? modelPoints(model) : [];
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

/** Keyboard of the profile list: Up/Down, Home and End move the choice. */
function onListKey(event: KeyboardEvent) {
  const keys = Object.keys(draft.value ?? {});
  const index = keys.indexOf(current.value);
  let next = -1;
  if (event.key === "ArrowDown") next = Math.min(keys.length - 1, index + 1);
  else if (event.key === "ArrowUp") next = Math.max(0, index - 1);
  else if (event.key === "Home") next = 0;
  else if (event.key === "End") next = keys.length - 1;
  else return;
  event.preventDefault();
  if (keys[next]) current.value = keys[next]!;
}

// Keep the chosen profile in view
watch(current, async (key) => {
  await nextTick();
  list.value?.querySelector(`[data-key="${CSS.escape(key)}"]`)?.scrollIntoView({ block: "nearest" });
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
  height: min(60vh, 480px);
}
.profiles__list,
.profiles__edit {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: var(--eui-space-2);
  min-width: 0;
  min-height: 0;
}
.profiles__buttons {
  display: flex;
  flex-wrap: wrap;
  gap: var(--eui-space-2);
}
/* Same surface and rows as the library trees (CategoryTree) */
.profiles__items {
  flex: 1;
  min-height: 0;
  margin: 0;
  padding: var(--eui-space-1) 0;
  overflow: auto;
  list-style: none;
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-field);
}
.profiles__items:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: calc(-1 * var(--eui-focus-width));
}
.profiles__item {
  display: flex;
  align-items: center;
  min-height: var(--eui-row-height);
  padding: 0 var(--eui-space-4);
  overflow: hidden;
  cursor: pointer;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.profiles__item:hover {
  background: var(--eui-hover);
}
.profiles__item--selected,
.profiles__item--selected:hover {
  background: var(--eui-selection);
}
.profiles__chart {
  flex: 1;
  min-height: 0;
}
</style>

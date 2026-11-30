<!--
  SPDX-License-Identifier: MIT
  Copyright (c) 2026 Manu Varkey

  Font field used by the property inspector: a family chosen from the host's
  list (typing filters it; any typed family is accepted) and a size in
  points. The value is the text "<family> <size>" (for example "osifont 7");
  a change of either part commits the whole value. Families are previewed in
  their own font where the browser has it. With `defaultLabel` the list starts
  with that entry (for example "System font"), which stands for no family:
  the value is then the size alone, or empty.
-->
<template>
  <div class="eui-font-field" :title="tooltip">
    <QSelect
      class="eui-compact eui-font-field__family"
      dense
      outlined
      options-dense
      hide-bottom-space
      use-input
      fill-input
      hide-selected
      input-debounce="0"
      new-value-mode="add-unique"
      :for="id"
      :model-value="mixed ? null : shownFamily"
      :options="shown"
      :placeholder="mixed ? mixedPlaceholder : undefined"
      :readonly="readonly"
      :error="!!error"
      :error-message="error"
      :aria-label="familyLabel"
      @filter="filter"
      @update:model-value="commit(familyOf($event), parsed.size)"
      @new-value="(value: string, done: (v: string) => void) => done(value)"
    >
      <template #option="scope">
        <QItem v-bind="scope.itemProps">
          <QItemSection
            :class="{ 'eui-font-field__default': isDefault(scope.opt) }"
            :style="isDefault(scope.opt) ? undefined : { fontFamily: `'${scope.opt}'` }"
            >{{ scope.opt }}</QItemSection
          >
        </QItem>
      </template>
    </QSelect>
    <input
      class="eui-font-field__size"
      type="number"
      min="1"
      max="96"
      step="1"
      :value="mixed ? '' : (parsed.size ?? '')"
      :readonly="readonly"
      :aria-label="sizeLabel"
      @change="commit(parsed.family, Number(($event.target as HTMLInputElement).value) || null)"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { QItem, QItemSection, QSelect } from "quasar";
import { formatFontValue, parseFontValue } from "./fontValue";

const props = withDefaults(
  defineProps<{
    id: string;
    modelValue: string;
    families: string[];
    readonly?: boolean;
    error?: string;
    mixed?: boolean;
    mixedPlaceholder: string;
    tooltip?: string;
    familyLabel?: string;
    sizeLabel?: string;
    /** First entry of the list, meaning no family (host default font). */
    defaultLabel?: string;
  }>(),
  { familyLabel: "Font family", sizeLabel: "Font size (pt)" },
);
const emit = defineEmits<{ commit: [value: string] }>();

const parsed = computed(() => parseFontValue(props.modelValue));
const query = ref("");
const options = computed(() => (props.defaultLabel ? [props.defaultLabel, ...props.families] : props.families));
const shown = computed(() => {
  const needle = query.value.toLowerCase();
  return needle ? options.value.filter((f) => f.toLowerCase().includes(needle)) : options.value;
});
const shownFamily = computed(() => parsed.value.family || props.defaultLabel || "");

function isDefault(option: unknown): boolean {
  return !!props.defaultLabel && option === props.defaultLabel;
}

function familyOf(option: unknown): string {
  return isDefault(option) ? "" : String(option ?? "");
}

function filter(value: string, update: (fn: () => void) => void) {
  update(() => {
    query.value = value;
  });
}

function commit(family: string, size: number | null) {
  if (props.readonly || (!family && !props.defaultLabel)) return;
  const value = formatFontValue({ family, size });
  if (value !== props.modelValue || props.mixed) emit("commit", value);
}
</script>

<style scoped>
.eui-font-field {
  display: flex;
  gap: var(--eui-space-2);
  min-width: 0;
}
.eui-font-field__family {
  flex: 1;
  min-width: 0;
}
.eui-font-field__default {
  font-style: italic;
}
.eui-font-field__size {
  width: 4.5rem;
  height: var(--eui-control-height);
  padding: 0 var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-field);
  color: var(--eui-text);
  font: inherit;
}
.eui-font-field__size:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: -1px;
}
</style>

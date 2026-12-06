<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Report font (ADR 0032): family and size as two matching lists. The
     value is "<family> <size>"; the first entry of each list is the program
     setting (empty part). Families are shown in their own font where the
     window has it; a size not in the list can be typed. -->
<template>
  <div class="report-font">
    <QSelect
      :model-value="parsed.family || defaultFamilyLabel"
      :for="id"
      class="eui-compact report-font__family"
      dense
      outlined
      options-dense
      use-input
      fill-input
      hide-selected
      input-debounce="0"
      new-value-mode="add-unique"
      :options="familyOptions"
      :aria-label="`${label} family`"
      :data-testid="testid ? `${testid}-family` : undefined"
      @filter="filterFamilies"
      @update:model-value="commit($event === defaultFamilyLabel ? '' : String($event ?? ''), parsed.size)"
    >
      <template #option="scope">
        <QItem v-bind="scope.itemProps">
          <QItemSection
            :class="{ 'report-font__default': scope.opt === defaultFamilyLabel }"
            :style="scope.opt === defaultFamilyLabel ? undefined : { fontFamily: `'${scope.opt}'` }"
            >{{ scope.opt }}</QItemSection
          >
        </QItem>
      </template>
    </QSelect>
    <QSelect
      :model-value="sizeLabel(parsed.size)"
      class="eui-compact report-font__size"
      dense
      outlined
      options-dense
      use-input
      fill-input
      hide-selected
      input-debounce="0"
      new-value-mode="add-unique"
      :options="sizeOptions"
      :aria-label="`${label} size (pt)`"
      :data-testid="testid ? `${testid}-size` : undefined"
      @new-value="addSize"
      @update:model-value="commit(parsed.family, sizeOf($event))"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { QItem, QItemSection, QSelect } from "quasar";
import { formatFontValue, parseFontValue } from "@kavilgroup/engineering-ui/inspectors";

const props = defineProps<{
  id: string;
  /** Accessible name of the field, for example "Report font". */
  label: string;
  /** Program setting ("<family> <size>"), used for empty parts. */
  defaultFont: string;
  families: string[];
  /** Smallest and largest size (pt). */
  limits: [number, number];
  testid?: string;
}>();
const value = defineModel<string>({ required: true });

const SIZES = [6, 7, 8, 9, 10, 11, 12, 14, 16, 18, 20, 24];

const parsed = computed(() => parseFontValue(value.value ?? ""));
const fallback = computed(() => parseFontValue(props.defaultFont));
const defaultFamilyLabel = computed(() => `Program setting (${fallback.value.family})`);
const defaultSizeLabel = computed(() => `Default (${fallback.value.size ?? ""} pt)`);
const query = ref("");
const familyOptions = computed(() => {
  const all = [defaultFamilyLabel.value, ...props.families];
  const needle = query.value.toLowerCase();
  return needle ? all.filter((family) => family.toLowerCase().includes(needle)) : all;
});
const sizeOptions = computed(() => {
  const sizes = new Set(SIZES.filter((size) => size >= props.limits[0] && size <= props.limits[1]));
  if (parsed.value.size) sizes.add(parsed.value.size);
  return [defaultSizeLabel.value, ...[...sizes].sort((a, b) => a - b).map((size) => `${size} pt`)];
});

function sizeLabel(size: number | null) {
  return size ? `${size} pt` : defaultSizeLabel.value;
}

function sizeOf(option: unknown): number | null {
  const size = Number.parseFloat(String(option ?? ""));
  return Number.isFinite(size) && size >= props.limits[0] && size <= props.limits[1] ? size : null;
}

function addSize(text: string, done: (value?: string) => void) {
  const size = sizeOf(text);
  done(size ? `${size} pt` : undefined);
}

function filterFamilies(text: string, update: (fn: () => void) => void) {
  update(() => {
    query.value = text;
  });
}

function commit(family: string, size: number | null) {
  value.value = formatFontValue({ family, size });
}
</script>

<style scoped>
.report-font {
  display: flex;
  gap: var(--eui-space-2);
  min-width: 0;
}
.report-font__family {
  flex: 1;
  min-width: 0;
}
.report-font__size {
  flex: none;
  width: 9rem;
}
.report-font__default {
  font-style: italic;
}
</style>

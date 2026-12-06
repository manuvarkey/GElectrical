<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Columns of one report table (ADR 0032), after GEstimator's
     ReportSectionLayout: `null` keeps the default columns; "Customize
     columns" starts from them, and the list then includes, excludes and
     orders columns (selected ones first, in their order). At least one
     column stays selected; Python validates the selection. -->
<template>
  <div class="report-columns" :data-table="tableKey">
    <div class="report-columns__head">
      <label class="eui-check report-columns__name">
        <input v-model="enabled" type="checkbox" :aria-label="`Include ${label} table`" />{{ label }}
      </label>
      <label class="eui-check report-columns__custom">
        <input
          type="checkbox"
          :checked="columns !== null"
          :disabled="!enabled"
          :aria-label="`Customize ${label} columns`"
          @change="customize(($event.target as HTMLInputElement).checked)"
        />Customize columns
      </label>
    </div>
    <ol v-if="enabled && columns !== null" class="report-columns__list" :aria-label="`${label} columns`">
      <li v-for="choice in ordered" :key="choice.key" :data-column="choice.key">
        <label class="eui-check report-columns__choice">
          <input
            type="checkbox"
            :checked="columns.includes(choice.key)"
            :disabled="columns.length === 1 && columns.includes(choice.key)"
            :aria-label="`Include ${label} ${choice.label} column`"
            @change="toggle(choice.key)"
          />{{ choice.label }}
        </label>
        <button
          type="button"
          class="eui-plain-button report-columns__tool"
          :disabled="!columns.includes(choice.key) || columns.indexOf(choice.key) === 0"
          :aria-label="`Move ${label} ${choice.label} column up`"
          data-tooltip="Move up"
          @click="move(choice.key, -1)"
        >
          <EuiIcon name="up" :size="14" />
        </button>
        <button
          type="button"
          class="eui-plain-button report-columns__tool"
          :disabled="!columns.includes(choice.key) || columns.indexOf(choice.key) === columns.length - 1"
          :aria-label="`Move ${label} ${choice.label} column down`"
          data-tooltip="Move down"
          @click="move(choice.key, 1)"
        >
          <EuiIcon name="down" :size="14" />
        </button>
      </li>
    </ol>
    <p v-else-if="enabled" class="eui-hint report-columns__summary">{{ summary }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";

const props = defineProps<{
  tableKey: string;
  label: string;
  /** Available columns in default order. */
  choices: { key: string; label: string }[];
}>();
const enabled = defineModel<boolean>("enabled", { required: true });
const columns = defineModel<string[] | null>("columns", { required: true });

const ordered = computed(() => {
  const selected = columns.value ?? [];
  return [
    ...selected.flatMap((key) => props.choices.filter((choice) => choice.key === key)),
    ...props.choices.filter((choice) => !selected.includes(choice.key)),
  ];
});
const summary = computed(() => `Default columns: ${props.choices.map((choice) => choice.label).join(", ")}`);

function customize(on: boolean) {
  columns.value = on ? props.choices.map((choice) => choice.key) : null;
}

function toggle(key: string) {
  if (!columns.value) return;
  if (columns.value.includes(key)) {
    if (columns.value.length > 1) columns.value = columns.value.filter((value) => value !== key);
  } else {
    columns.value = [...columns.value, key];
  }
}

function move(key: string, step: number) {
  if (!columns.value) return;
  const list = [...columns.value];
  const index = list.indexOf(key);
  const target = index + step;
  if (index < 0 || target < 0 || target >= list.length) return;
  [list[index], list[target]] = [list[target]!, list[index]!];
  columns.value = list;
}
</script>

<style scoped>
.report-columns {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-1);
  padding: var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
}
.report-columns__head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--eui-space-2);
}
.report-columns__name {
  font-weight: 600;
}
.report-columns__custom {
  color: var(--eui-text-muted);
}
.report-columns__list {
  display: flex;
  flex-direction: column;
  margin: 0;
  padding: 0 0 0 var(--eui-space-4);
  list-style: none;
}
.report-columns__list li {
  display: flex;
  align-items: center;
  gap: var(--eui-space-1);
}
.report-columns__choice {
  flex: 1;
  min-width: 0;
}
.report-columns__tool {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border-radius: var(--eui-radius);
  color: var(--eui-text-muted);
}
.report-columns__tool:hover:not(:disabled) {
  background: var(--eui-hover);
  color: var(--eui-text);
}
.report-columns__summary {
  margin: 0;
  padding-left: var(--eui-space-4);
}
</style>

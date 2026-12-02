<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Sheets of the active project (B18): show, add (copies the active sheet's
     fields), delete (not the first sheet, as in the legacy app), reorder by
     drag or with the move buttons. Every change is one undoable command. -->
<template>
  <nav class="sheets" aria-label="Sheets">
    <div class="sheets__tools">
      <QBtn flat dense no-caps size="sm" label="New sheet" data-testid="sheet-add" @click="emit('add')">
        <template #default><EuiIcon name="plus" :size="16" /></template>
      </QBtn>
    </div>
    <ol class="sheets__list">
      <li
        v-for="(sheet, index) in sheets"
        :key="sheet.uid"
        class="sheets__row"
        :class="{ 'sheets__row--target': dropIndex === index && dragIndex !== index }"
        draggable="true"
        @dragstart="onDragStart($event, index)"
        @dragover.prevent="dropIndex = index"
        @dragleave="dropIndex = dropIndex === index ? null : dropIndex"
        @drop.prevent="onDrop(index)"
        @dragend="dragIndex = dropIndex = null"
      >
        <button
          type="button"
          class="sheets__item"
          :class="{ 'sheets__item--active': sheet.uid === modelValue }"
          :aria-current="sheet.uid === modelValue ? 'page' : undefined"
          @click="emit('update:modelValue', sheet.uid)"
        >
          <EuiIcon name="sheet" :size="16" />
          <span class="sheets__name">{{ sheet.name || `Sheet ${index + 1}` }}</span>
          <span v-if="sheet.sheet_no" class="sheets__no">{{ sheet.sheet_no }}</span>
        </button>
        <span class="sheets__actions">
          <button
            type="button"
            class="sheets__action"
            :aria-label="`Move ${label(sheet, index)} up`"
            :disabled="index === 0"
            @click="emit('reorder', sheet.uid, index - 1)"
          >
            <EuiIcon name="up" :size="14" />
          </button>
          <button
            type="button"
            class="sheets__action"
            :aria-label="`Move ${label(sheet, index)} down`"
            :disabled="index === sheets.length - 1"
            @click="emit('reorder', sheet.uid, index + 1)"
          >
            <EuiIcon name="down" :size="14" />
          </button>
          <button
            type="button"
            class="sheets__action"
            :aria-label="`Delete ${label(sheet, index)}`"
            :disabled="index === 0"
            :data-tooltip="index === 0 ? 'The first sheet cannot be deleted' : undefined"
            @click="emit('remove', sheet.uid)"
          >
            <EuiIcon name="trash" :size="14" />
          </button>
        </span>
      </li>
    </ol>
  </nav>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { QBtn } from "quasar";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import type { SheetSummary } from "../services/types";

const props = defineProps<{ sheets: SheetSummary[]; modelValue: string }>();
const emit = defineEmits<{
  "update:modelValue": [uid: string];
  add: [];
  remove: [uid: string];
  reorder: [uid: string, index: number];
}>();

const dragIndex = ref<number | null>(null);
const dropIndex = ref<number | null>(null);

function label(sheet: SheetSummary, index: number): string {
  return sheet.name || `Sheet ${index + 1}`;
}

function onDragStart(event: DragEvent, index: number) {
  dragIndex.value = index;
  event.dataTransfer?.setData("text/plain", props.sheets[index]?.uid ?? "");
  if (event.dataTransfer) event.dataTransfer.effectAllowed = "move";
}

function onDrop(index: number) {
  const from = dragIndex.value;
  dragIndex.value = dropIndex.value = null;
  const sheet = from === null ? undefined : props.sheets[from];
  if (sheet && from !== index) emit("reorder", sheet.uid, index);
}
</script>

<style scoped>
.sheets {
  padding: var(--eui-space-2);
}
.sheets__tools {
  display: flex;
  justify-content: flex-end;
  margin-bottom: var(--eui-space-1);
}
.sheets__list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.sheets__row {
  display: flex;
  align-items: center;
  border-radius: var(--eui-radius);
}
.sheets__row--target {
  box-shadow: inset 0 2px 0 var(--eui-accent);
}
.sheets__item {
  display: flex;
  flex: 1;
  min-width: 0;
  align-items: center;
  gap: var(--eui-space-2);
  min-height: var(--eui-row-height);
  padding: 0 var(--eui-space-2);
  border: 0;
  border-radius: var(--eui-radius);
  background: transparent;
  color: var(--eui-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.sheets__item:hover {
  background: var(--eui-hover);
}
.sheets__item--active {
  background: var(--eui-selection);
}
.sheets__item:focus-visible,
.sheets__action:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.sheets__name {
  flex: 1;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.sheets__no {
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
}
.sheets__actions {
  display: flex;
  opacity: 0.35;
}
.sheets__row:hover .sheets__actions,
.sheets__row:focus-within .sheets__actions {
  opacity: 1;
}
.sheets__action {
  display: inline-grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border: 0;
  border-radius: var(--eui-radius);
  background: transparent;
  color: var(--eui-text);
  cursor: pointer;
}
.sheets__action:hover:not(:disabled) {
  background: var(--eui-hover);
}
.sheets__action:disabled {
  color: var(--eui-text-muted);
  cursor: default;
}
</style>

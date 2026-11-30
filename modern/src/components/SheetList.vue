<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Sheets of the active project (navigator, left panel). -->
<template>
  <nav class="sheets" aria-label="Sheets">
    <ol class="sheets__list">
      <li v-for="(sheet, index) in sheets" :key="sheet.uid">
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
      </li>
    </ol>
  </nav>
</template>

<script setup lang="ts">
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import type { SheetSummary } from "../services/types";

defineProps<{ sheets: SheetSummary[]; modelValue: string }>();
const emit = defineEmits<{ "update:modelValue": [uid: string] }>();
</script>

<style scoped>
.sheets {
  padding: var(--eui-space-2);
}
.sheets__list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.sheets__item {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  width: 100%;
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
.sheets__item:focus-visible {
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
</style>

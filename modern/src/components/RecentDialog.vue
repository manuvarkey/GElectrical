<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Recent projects (A04) and "Other projects…" (A02). -->
<template>
  <EuiDialog
    :model-value="modelValue"
    title="Open project"
    :width="560"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <p v-if="!items.length" class="recent__empty">No recent projects.</p>
    <ul v-else class="recent__list" aria-label="Recent projects">
      <li v-for="item in items" :key="item.path" class="recent__row">
        <button
          type="button"
          class="recent__item"
          :disabled="!item.exists"
          :data-tooltip="item.exists ? item.path : `${item.path} (not found)`"
          @click="emit('open', item.path)"
        >
          <span class="recent__name">{{ item.name }}</span>
          <span class="recent__path">{{ item.exists ? item.path : "File not found" }}</span>
        </button>
        <button
          type="button"
          class="recent__remove"
          :aria-label="`Remove ${item.name} from the list`"
          @click="emit('remove', item.path)"
        >
          <EuiIcon name="close" :size="14" />
        </button>
      </li>
    </ul>
    <template #actions>
      <QBtn flat no-caps label="Cancel" @click="emit('update:modelValue', false)" />
      <QBtn unelevated no-caps color="primary" label="Other projects…" @click="emit('browse')" />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { QBtn } from "quasar";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import type { RecentProject } from "../services/types";

defineProps<{ modelValue: boolean; items: RecentProject[] }>();
const emit = defineEmits<{
  "update:modelValue": [value: boolean];
  open: [path: string];
  remove: [path: string];
  browse: [];
}>();
</script>

<style scoped>
.recent__empty {
  color: var(--eui-text-muted);
}
.recent__list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.recent__row {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
}
.recent__item {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  padding: var(--eui-space-2);
  border: 0;
  border-radius: var(--eui-radius);
  background: transparent;
  color: var(--eui-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.recent__item:not(:disabled):hover {
  background: var(--eui-hover);
}
.recent__item:disabled {
  color: var(--eui-text-disabled);
  cursor: default;
}
.recent__item:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.recent__remove {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: var(--eui-radius);
  background: transparent;
  color: var(--eui-text-muted);
  cursor: pointer;
}
.recent__remove:hover {
  background: var(--eui-hover);
}
.recent__remove:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.recent__path {
  overflow: hidden;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
  white-space: nowrap;
  text-overflow: ellipsis;
}
</style>

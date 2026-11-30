<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Changes made by AI assistants through MCP since the last review (M13,
     mcp.md §4). Selecting an entry selects its elements in the warning colour;
     every entry is an ordinary undo step. -->
<template>
  <section class="ai-changes" aria-label="AI changes">
    <header class="ai-changes__header">
      <span class="ai-changes__summary">{{ summary }}</span>
      <QBtn
        flat
        dense
        no-caps
        size="sm"
        label="Mark as reviewed"
        :disabled="!changes.length"
        data-testid="ai-review"
        @click="emit('review')"
      />
    </header>
    <ul v-if="changes.length" class="ai-changes__list">
      <li v-for="change in ordered" :key="change.revision">
        <button
          type="button"
          class="ai-changes__item"
          :disabled="!change.uids.length"
          @click="emit('reveal', change.uids)"
        >
          <EuiIcon name="edit" :size="16" />
          <span class="ai-changes__label">{{ change.label }}</span>
          <span class="ai-changes__meta">{{ meta(change) }}</span>
        </button>
      </li>
    </ul>
    <p v-else class="ai-changes__empty">
      No AI changes to review. Changes made by AI assistants through the MCP server appear here.
    </p>
  </section>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { QBtn } from "quasar";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import type { AiChange } from "../composables/useWorkspace";

const props = defineProps<{ changes: AiChange[] }>();
const emit = defineEmits<{ reveal: [uids: string[]]; review: [] }>();

const ordered = computed(() => [...props.changes].reverse());
const summary = computed(() =>
  props.changes.length === 1 ? "1 change to review" : `${props.changes.length} changes to review`,
);

function meta(change: AiChange) {
  const parts = [change.time];
  if (change.uids.length) parts.push(change.uids.length === 1 ? "1 element" : `${change.uids.length} elements`);
  if (change.removed) parts.push(`${change.removed} removed`);
  return parts.join(" · ");
}
</script>

<style scoped>
.ai-changes {
  padding: var(--eui-space-2) var(--eui-space-4);
}
.ai-changes__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--eui-space-3);
}
.ai-changes__summary,
.ai-changes__empty {
  color: var(--eui-text-muted);
}
.ai-changes__empty {
  margin: var(--eui-space-2) 0;
}
.ai-changes__list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.ai-changes__item {
  display: flex;
  align-items: center;
  gap: var(--eui-space-3);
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
.ai-changes__item:disabled {
  cursor: default;
}
.ai-changes__item:not(:disabled):hover {
  background: var(--eui-hover);
}
.ai-changes__item:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.ai-changes__label {
  flex: 1;
}
.ai-changes__meta {
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
  white-space: nowrap;
}
</style>

<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Diagnostics and rules-check messages of the active project (C06, E02,
     E11). Every message has the same layout: icon, category, text, count.
     The icon and category carry the severity colour: errors and failed
     rules red, warnings amber, passed rules green, information and rules
     not checked (missing data) neutral.
     Selecting a message selects its elements, the elements at its nodes and
     the node markers in the warning colour (B26). -->
<template>
  <section class="messages" aria-label="Messages">
    <p v-if="!groups.length" class="messages__empty">{{ emptyText }}</p>
    <template v-for="group in groups" :key="group.title">
      <h3 class="messages__heading">{{ group.title }}</h3>
      <ul class="messages__list">
        <li v-for="(message, index) in group.items" :key="index">
          <button
            type="button"
            class="messages__item"
            :class="`messages__item--${tone(message.severity)}`"
            :disabled="!message.uids.length && !message.nodes.length"
            @click="emit('reveal', message.uids, message.nodes, message.node_uids ?? [])"
          >
            <EuiIcon :name="icon(message.severity)" :size="16" />
            <span class="messages__category">{{ message.category }}</span>
            <span class="messages__text">{{ message.text }}</span>
            <span v-if="message.uids.length + message.nodes.length" class="messages__count">
              {{ countText(message) }}
            </span>
          </button>
        </li>
      </ul>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import type { AnalysisMessage, AnalysisResults } from "../services/types";

const props = defineProps<{ results: AnalysisResults | null; stale: boolean }>();
const emit = defineEmits<{ reveal: [uids: string[], nodes: string[], nodeUids: string[]] }>();

const groups = computed(() => {
  const results = props.results;
  if (!results) return [];
  const out: { title: string; items: AnalysisMessage[] }[] = [];
  if (results.diagnostics.length) out.push({ title: "Diagnostics", items: results.diagnostics });
  if (results.rules?.length) out.push({ title: "Rules check", items: results.rules });
  return out;
});

const emptyText = computed(() => {
  if (!props.results) return "No analysis results. Run an analysis to see diagnostics and rules-check messages.";
  return props.stale ? "Results are out of date; run the analysis again." : "No messages.";
});

function tone(severity: string) {
  if (severity === "error" || severity === "critical") return "error";
  if (severity === "warning") return "warning";
  if (severity === "success") return "success";
  return "info";
}

const ICONS = { error: "error", warning: "warning", success: "check", info: "info" } as const;

function icon(severity: string) {
  return ICONS[tone(severity)];
}

function countText(message: AnalysisMessage) {
  const parts = [];
  if (message.uids.length) parts.push(`${message.uids.length} element${message.uids.length === 1 ? "" : "s"}`);
  if (message.nodes.length) parts.push(`${message.nodes.length} node${message.nodes.length === 1 ? "" : "s"}`);
  return parts.join(", ");
}
</script>

<style scoped>
.messages {
  padding: 0 var(--eui-space-4) var(--eui-space-2);
}
.messages__empty {
  margin: var(--eui-space-2) 0;
  color: var(--eui-text-muted);
}
.messages__heading {
  margin: var(--eui-space-2) 0 0;
  font-size: var(--eui-font-size-small);
  line-height: var(--eui-line-height);
  font-weight: 600;
  color: var(--eui-text-muted);
  text-transform: uppercase;
}
.messages__list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.messages__item {
  display: flex;
  align-items: center;
  gap: var(--eui-space-3);
  width: 100%;
  min-height: 22px;
  padding: 0 var(--eui-space-2);
  border: 0;
  border-radius: var(--eui-radius);
  background: transparent;
  color: var(--eui-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.messages__item:disabled {
  cursor: default;
}
.messages__item:not(:disabled):hover {
  background: var(--eui-hover);
}
.messages__item:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.messages__category {
  color: var(--eui-text-muted);
  white-space: nowrap;
}
/* Severity colour on the icon and category; the text keeps the normal colour */
.messages__item--error :is(.eui-icon, .messages__category) {
  color: var(--eui-danger);
}
.messages__item--warning :is(.eui-icon, .messages__category) {
  color: var(--eui-warning);
}
.messages__item--success :is(.eui-icon, .messages__category) {
  color: var(--eui-success);
}
.messages__text {
  flex: 1;
}
.messages__count {
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
  white-space: nowrap;
}
</style>

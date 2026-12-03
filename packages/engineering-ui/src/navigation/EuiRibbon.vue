<!--
  SPDX-License-Identifier: MIT
  Copyright (c) 2026 Manu Varkey
  Adapted from GEstimator modern/src/components/RibbonToolbar.vue at e4e4fb295899feda5253ba216613c70c1f256d4e
  Styles adapted from GEstimator modern/src/style.css at e4e4fb295899feda5253ba216613c70c1f256d4e

  Data-driven ribbon: a tab strip (one tab stop, arrow keys switch tabs) and
  a command toolbar for the active tab (one tab stop, arrow keys move between
  commands). Commands are reported by id; the host decides what they do.
  With `window-drag` the tab strip is also the window title bar.
  `v-model:compact` switches between captioned commands and one row of
  icons (the button at the end of the tab strip); `small` commands are icon
  buttons with the caption beside them, stacked three high in a column.
-->
<template>
  <div class="eui-ribbon" :class="{ 'eui-ribbon--busy': busy, 'eui-ribbon--compact': compact }">
    <div class="eui-ribbon__strip" :data-tauri-drag-region="windowDrag || undefined">
      <div
        ref="tabList"
        class="eui-ribbon__tabs"
        role="tablist"
        :aria-label="label"
        :data-tauri-drag-region="windowDrag || undefined"
      >
        <button
          v-for="tab in tabs"
          :id="`${uid}-tab-${tab.id}`"
          :key="tab.id"
          class="eui-ribbon__tab eui-plain-button"
          :class="{ 'eui-ribbon__tab--contextual': tab.contextual }"
          type="button"
          role="tab"
          :aria-selected="tab.id === active?.id"
          :aria-controls="`${uid}-panel`"
          :tabindex="tab.id === active?.id ? 0 : -1"
          @click="select(tab.id)"
          @keydown="tabKeydown"
        >
          {{ tab.label }}
        </button>
      </div>
      <div v-if="$slots.end" class="eui-ribbon__end" :data-tauri-drag-region="windowDrag || undefined">
        <slot name="end" />
      </div>
      <div v-if="compactToggle" class="eui-ribbon__mode">
        <button
          class="eui-ribbon__mode-button eui-plain-button"
          type="button"
          :aria-controls="`${uid}-panel`"
          :aria-label="compact ? 'Expand ribbon' : 'Compact ribbon'"
          :data-tooltip="
            compact ? 'Show command and group captions' : 'Use one row of icons to make more room for the workspace'
          "
          @click="compact = !compact"
        >
          <EuiIcon :name="compact ? 'down' : 'up'" />
        </button>
      </div>
    </div>
    <div
      v-if="active"
      :id="`${uid}-panel`"
      ref="panel"
      class="eui-ribbon__panel"
      role="tabpanel"
      :aria-labelledby="`${uid}-tab-${active.id}`"
    >
      <div
        class="eui-ribbon__toolbar"
        role="toolbar"
        :aria-label="`${active.label} commands`"
        @keydown="commandKeydown"
      >
        <div
          v-for="group in active.groups"
          :key="group.id"
          class="eui-ribbon__group"
          role="group"
          :aria-label="group.label"
        >
          <div class="eui-ribbon__commands">
            <button
              v-for="command in group.commands"
              :key="command.id"
              class="eui-ribbon__command eui-plain-button"
              :class="{
                'eui-ribbon__command--danger': command.danger,
                'eui-ribbon__command--small': command.small,
              }"
              type="button"
              :data-command="command.id"
              :data-keep-label="command.keepLabel || command.danger || undefined"
              :aria-label="command.label"
              :aria-pressed="command.pressed === undefined ? undefined : command.pressed"
              :aria-keyshortcuts="ariaShortcut(command.shortcut)"
              :data-tooltip="tooltip(command)"
              :disabled="blocked(command)"
              :tabindex="command.id === focusId ? 0 : -1"
              @click="run(command)"
              @focus="focusId = command.id"
            >
              <EuiIcon :name="command.icon" :size="command.small || compact ? 20 : 24" />
              <span class="eui-ribbon__label" aria-hidden="true">{{ command.label }}</span>
            </button>
          </div>
          <div class="eui-ribbon__group-label" aria-hidden="true">{{ group.label }}</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useId, watch } from "vue";
import EuiIcon from "../icons/EuiIcon.vue";
import { moveRovingFocus } from "../composables/rovingFocus";
import { fitRibbon } from "./ribbonFit";
import type { EuiRibbonCommand, EuiRibbonTab } from "./types";

export interface EuiRibbonProps {
  tabs: EuiRibbonTab[];
  /** Accessible name of the tab strip. */
  label?: string;
  /** Disables every command, except `whileBusy` ones, while a long operation runs. */
  busy?: boolean;
  /**
   * Client-side title bar: the empty parts of the tab strip move the window
   * (`data-tauri-drag-region`; double click maximises). Put the window
   * buttons in the `end` slot.
   */
  windowDrag?: boolean;
  /** Shows the compact ribbon switch at the end of the tab strip. */
  compactToggle?: boolean;
}

const props = withDefaults(defineProps<EuiRibbonProps>(), {
  label: "Ribbon",
  busy: false,
  windowDrag: false,
  compactToggle: true,
});
const activeId = defineModel<string>({ default: "" });
/** One row of icon-only commands without group captions. */
const compact = defineModel<boolean>("compact", { default: false });
const emit = defineEmits<{ command: [id: string] }>();

const uid = useId();
const tabList = ref<HTMLElement>();
const panel = ref<HTMLElement>();
const active = computed(() => props.tabs.find((tab) => tab.id === activeId.value) ?? props.tabs[0]);
const enabledCommands = computed(() =>
  (active.value?.groups ?? []).flatMap((group) => group.commands).filter((command) => !command.disabled),
);
const focusId = ref<string>();

watch(
  enabledCommands,
  (commands) => {
    if (!commands.some((command) => command.id === focusId.value)) focusId.value = commands[0]?.id;
  },
  { immediate: true },
);

function select(id: string) {
  activeId.value = id;
}

function tabKeydown(event: KeyboardEvent) {
  const items = Array.from(tabList.value?.querySelectorAll<HTMLElement>('[role="tab"]') ?? []);
  const index = moveRovingFocus(event, items, "horizontal");
  // Automatic activation: moving focus selects the tab.
  if (index >= 0) select(props.tabs[index]!.id);
}

function commandKeydown(event: KeyboardEvent) {
  const items = Array.from(panel.value?.querySelectorAll<HTMLElement>(".eui-ribbon__command:not(:disabled)") ?? []);
  moveRovingFocus(event, items, "horizontal");
}

/** Disabled, or held while busy (commands marked `whileBusy`, such as Cancel, stay available). */
function blocked(command: EuiRibbonCommand) {
  return !!command.disabled || (props.busy && !command.whileBusy);
}

function run(command: EuiRibbonCommand) {
  if (!blocked(command)) emit("command", command.id);
}

/** Tooltip detail below the command name: its help text and shortcut, without repeating the name. */
function tooltip(command: EuiRibbonCommand) {
  const text = command.tooltip && command.tooltip !== command.label ? command.tooltip : "";
  if (!command.shortcut) return text || command.label;
  return text ? `${text} (${command.shortcut})` : command.shortcut;
}

function ariaShortcut(shortcut?: string) {
  return shortcut ? shortcut.replace(/Ctrl/g, "Control") : undefined;
}

let resize: ResizeObserver | undefined;
let frame = 0;
function fit() {
  cancelAnimationFrame(frame);
  frame = requestAnimationFrame(() => {
    if (panel.value) fitRibbon(panel.value, compact.value);
  });
}

watch(
  () => [active.value, props.tabs, compact.value],
  () => nextTick(fit),
  { deep: true },
);

onMounted(() => {
  if (typeof ResizeObserver === "function" && panel.value) {
    resize = new ResizeObserver(fit);
    resize.observe(panel.value);
  }
  document.fonts?.addEventListener?.("loadingdone", fit);
  fit();
});

onBeforeUnmount(() => {
  resize?.disconnect();
  document.fonts?.removeEventListener?.("loadingdone", fit);
  cancelAnimationFrame(frame);
});

defineExpose({ fit });
</script>

<style scoped>
.eui-ribbon {
  display: flex;
  flex-direction: column;
  background: var(--eui-panel);
  color: var(--eui-text);
  border-bottom: var(--eui-border-width) solid var(--eui-border);
  min-width: 0;
}
.eui-ribbon__strip {
  display: flex;
  align-items: stretch;
  gap: 3px;
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
  min-height: max(30px, calc(1lh + 8px));
  padding: 0 17px;
}
.eui-ribbon__tabs {
  display: flex;
  gap: 3px;
  margin-inline-end: auto;
  overflow: hidden;
}
.eui-ribbon__tab {
  padding: 0 11px;
  border-bottom: 2px solid transparent;
  color: var(--eui-text-muted);
  white-space: nowrap;
}
.eui-ribbon__tab:hover {
  background: var(--eui-hover);
}
.eui-ribbon__tab[aria-selected="true"] {
  color: var(--eui-accent);
  border-bottom-color: var(--eui-accent);
}
.eui-ribbon__tab--contextual {
  color: var(--eui-icon-accent);
  font-weight: 600;
}
.eui-ribbon__tab:focus-visible {
  outline-offset: -4px;
}
.eui-ribbon__end {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
}
.eui-ribbon__mode {
  display: flex;
  align-items: center;
}
.eui-ribbon__mode-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 29px;
  height: 29px;
  border-radius: var(--eui-radius);
  color: var(--eui-icon);
}
.eui-ribbon__mode-button:hover {
  background: var(--eui-accent-soft);
  color: var(--eui-accent);
}
.eui-ribbon__mode-button:focus-visible {
  outline-offset: -2px;
}
.eui-ribbon__panel {
  height: calc(56px + 2.1em);
  padding: var(--eui-space-2) var(--eui-space-3);
  overflow: hidden;
}
.eui-ribbon__toolbar {
  display: flex;
  align-items: stretch;
  height: 100%;
}
.eui-ribbon__group {
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  gap: var(--eui-space-1);
  padding: 0 5px;
  border-right: var(--eui-border-width) solid var(--eui-border);
}
.eui-ribbon__group:last-child {
  border-right: 0;
}
.eui-ribbon__commands {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  grid-template-rows: repeat(3, calc((32px + 2.1em) / 3));
  align-content: start;
  flex: 1;
  gap: 1px 3px;
}
.eui-ribbon__group-label {
  font-size: 0.72em;
  color: var(--eui-text-hint);
  text-align: center;
  text-transform: uppercase;
  letter-spacing: 0;
  line-height: 1;
}
/* Large commands: icon at the top, a two-line caption below. */
.eui-ribbon__command {
  grid-row: span 3;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-start;
  gap: 3px;
  width: var(--eui-ribbon-button-width, auto);
  min-width: 52px;
  max-width: 96px;
  padding: 5px var(--eui-space-2) var(--eui-space-1);
  /* Square, inset hover outline keeps hit areas and caption layout stable (GEstimator). */
  border-radius: 0;
  text-align: center;
  color: var(--eui-text);
}
.eui-ribbon__command .eui-icon {
  color: var(--eui-icon);
}
.eui-ribbon__command:hover:not(:disabled),
.eui-ribbon__command[aria-pressed="true"] {
  background: var(--eui-accent-soft);
  box-shadow: inset 0 0 0 1px var(--eui-ribbon-hover-border, var(--eui-accent));
  color: var(--eui-accent);
}
.eui-ribbon__command--danger {
  --eui-ribbon-hover-border: var(--eui-danger);
  color: var(--eui-danger);
}
.eui-ribbon__command--danger:hover:not(:disabled) {
  background: color-mix(in srgb, var(--eui-danger) 12%, transparent);
  color: var(--eui-danger);
}
.eui-ribbon__command--danger .eui-icon {
  color: var(--eui-danger);
}
/* Disabled commands fade as a whole, keeping their colours (GEstimator). */
.eui-ribbon__command:disabled {
  opacity: 0.38;
}
.eui-ribbon__label {
  display: -webkit-box;
  flex: 0 0 auto;
  overflow: hidden;
  font-size: 0.95em;
  white-space: normal;
  overflow-wrap: break-word;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-height: 1.05;
  height: 2.1em;
  max-width: var(--eui-ribbon-caption-width, 86px);
}
/* Small commands: icon and caption in a row, three stacked in a column. */
.eui-ribbon__command--small {
  grid-row: auto;
  flex-direction: row;
  align-items: center;
  justify-content: flex-start;
  width: auto;
  min-width: 30px;
  max-width: 140px;
  padding: 0 var(--eui-space-2);
  text-align: start;
}
.eui-ribbon__command--small .eui-ribbon__label {
  display: block;
  height: auto;
  max-width: none;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
/* Icon-only commands: collapsed when space runs out, or the compact ribbon. */
.eui-ribbon__command[data-mini],
.eui-ribbon--compact .eui-ribbon__command {
  grid-row: auto;
  flex-direction: row;
  align-items: center;
  justify-content: center;
  width: 30px;
  min-width: 30px;
  max-width: 30px;
  padding: 0 var(--eui-space-2);
}
.eui-ribbon__command[data-mini] .eui-icon {
  width: 20px;
  height: 20px;
}
.eui-ribbon__command[data-mini] .eui-ribbon__label,
.eui-ribbon--compact .eui-ribbon__label {
  display: none;
}
.eui-ribbon--compact .eui-ribbon__panel {
  height: auto;
  padding-block: var(--eui-space-1);
  overflow-x: auto;
}
.eui-ribbon--compact .eui-ribbon__commands {
  grid-template-rows: minmax(30px, auto);
  align-content: center;
}
.eui-ribbon--compact .eui-ribbon__group-label {
  display: none;
}
</style>

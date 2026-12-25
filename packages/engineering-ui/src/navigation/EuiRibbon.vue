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
            <template v-for="command in group.commands" :key="command.id">
              <span
                v-if="command.status"
                class="eui-ribbon__status"
                :class="[`eui-ribbon__status--${command.status}`, { 'eui-ribbon__status--small': command.small }]"
                role="status"
                :data-command="command.id"
                :data-tooltip="tooltip(command)"
              >
                <span class="eui-ribbon__status-state">
                  <span class="eui-ribbon__status-dot" aria-hidden="true"></span>
                  <span class="eui-ribbon__status-label">{{ command.label }}</span>
                </span>
                <span
                  v-for="(line, index) in compact || command.small ? [] : (command.details ?? [])"
                  :key="index"
                  class="eui-ribbon__status-detail"
                  >{{ line }}</span
                >
              </span>
              <button
                v-else
                class="eui-ribbon__command eui-plain-button"
                :class="{
                  'eui-ribbon__command--danger': command.danger,
                  'eui-ribbon__command--primary': command.primary,
                  'eui-ribbon__command--small': command.small,
                  'eui-ribbon__command--choice': !!command.options,
                  'eui-ribbon__command--switch': command.choice === 'switch',
                  'eui-ribbon__command--add': command.choice === 'add',
                }"
                type="button"
                :data-command="command.id"
                :data-keep-label="command.keepLabel || command.danger || command.choice === 'switch' || undefined"
                :aria-label="
                  command.options && command.choice !== 'add'
                    ? `${command.label}: ${optionLabel(command)}`
                    : command.label
                "
                :aria-haspopup="command.options ? 'menu' : undefined"
                :aria-pressed="command.pressed === undefined ? undefined : command.pressed"
                :aria-keyshortcuts="ariaShortcut(command.shortcut)"
                :data-tooltip="tooltip(command)"
                :disabled="blocked(command)"
                :tabindex="command.id === focusId ? 0 : -1"
                @click="run(command, $event)"
                @keydown.alt.down.prevent="command.options && openMenu(command, $event)"
                @focus="focusId = command.id"
              >
                <template v-if="command.choice === 'switch'">
                  <EuiIcon :name="chosen(command)?.icon ?? command.icon" :size="compact ? 20 : 26" />
                  <span class="eui-ribbon__switch" aria-hidden="true">
                    <span class="eui-ribbon__switch-caption">{{ command.label }}</span>{{ " " }}
                    <span class="eui-ribbon__switch-value">{{ chosen(command)?.label ?? "None" }}</span>
                  </span>
                  <EuiIcon class="eui-ribbon__switch-chevron" name="collapse" :size="16" />
                </template>
                <template v-else>
                  <EuiIcon :name="command.icon" :size="command.small || compact ? 20 : 24" />
                  <span class="eui-ribbon__label" aria-hidden="true"
                    >{{ command.options && command.choice !== "add" ? optionLabel(command) : command.label
                    }}<EuiIcon v-if="command.options" class="eui-ribbon__chevron" name="down" :size="11"
                  /></span>
                </template>
              </button>
              <RibbonOptionMenu
                v-if="command.options"
                :ref="(menu) => setMenu(command.id, menu)"
                :options="command.options"
                :value="command.value"
                :label="command.label"
                @choose="emit('select', command.id, $event)"
              />
            </template>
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
import RibbonOptionMenu from "./RibbonOptionMenu.vue";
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
const emit = defineEmits<{ command: [id: string]; select: [id: string, value: string] }>();

const uid = useId();
const tabList = ref<HTMLElement>();
const panel = ref<HTMLElement>();
const active = computed(() => props.tabs.find((tab) => tab.id === activeId.value) ?? props.tabs[0]);
const enabledCommands = computed(() =>
  (active.value?.groups ?? [])
    .flatMap((group) => group.commands)
    .filter((command) => !command.disabled && !command.status),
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

type OptionMenu = InstanceType<typeof RibbonOptionMenu>;
const menus = new Map<string, OptionMenu>();

function setMenu(id: string, menu: unknown) {
  if (menu) menus.set(id, menu as OptionMenu);
  else menus.delete(id);
}

function openMenu(command: EuiRibbonCommand, event: Event) {
  if (!blocked(command)) void menus.get(command.id)?.show(event.currentTarget as HTMLElement);
}

function run(command: EuiRibbonCommand, event?: Event) {
  if (blocked(command)) return;
  if (command.options) menus.get(command.id)?.toggle(event?.currentTarget as HTMLElement);
  else emit("command", command.id);
}

function chosen(command: EuiRibbonCommand) {
  return command.options?.find((option) => option.value === command.value);
}

function optionLabel(command: EuiRibbonCommand) {
  return chosen(command)?.label ?? command.label;
}

/** Tooltip detail below the command name: its help text and shortcut, without repeating the name. */
function tooltip(command: EuiRibbonCommand) {
  if (command.options && !command.tooltip) return command.label;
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
  background: var(--eui-hover-fill);
  color: var(--eui-hover-text);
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
  /* One width for all large buttons (ribbonFit UNIFORM_WIDTH); long captions grow it. */
  width: var(--eui-ribbon-button-width, 68px);
  min-width: 68px;
  max-width: 96px;
  padding: 5px var(--eui-space-2) var(--eui-space-1);
  /* Inset hover outline keeps hit areas and caption layout stable (GEstimator);
     rounded like KDE's tool buttons (--eui-tool-radius). */
  border-radius: var(--eui-tool-radius);
  text-align: center;
  color: var(--eui-text);
}
.eui-ribbon__command .eui-icon {
  color: var(--eui-icon);
}
/* Hover and pressed states of the theme style (see EuiHeaderBar). */
.eui-ribbon__command:hover:not(:disabled) {
  background: var(--eui-hover-fill);
  box-shadow: inset 0 0 0 1px var(--eui-ribbon-hover-border, var(--eui-hover-outline));
  color: var(--eui-hover-text);
}
.eui-ribbon__command[aria-pressed="true"] {
  background: var(--eui-pressed-fill);
  box-shadow: inset 0 0 0 1px var(--eui-ribbon-hover-border, var(--eui-pressed-outline));
  color: var(--eui-pressed-text);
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
/* The main command of a tab, in the colours of a filled button. */
.eui-ribbon__command--primary,
.eui-ribbon__command--primary:hover:not(:disabled) {
  background: var(--eui-accent-fill);
  color: var(--eui-on-accent);
}
.eui-ribbon__command--primary:hover:not(:disabled) {
  background: color-mix(in srgb, var(--eui-accent-fill) 88%, var(--eui-on-accent));
}
.eui-ribbon__command--primary .eui-icon {
  color: var(--eui-on-accent);
  /* The accent strokes of the icon would vanish on the fill */
  --eui-icon-accent: var(--eui-on-accent);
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
/* Small commands share one width too (longer labels grow up to the maximum). */
.eui-ribbon__command--small {
  grid-row: auto;
  flex-direction: row;
  align-items: center;
  justify-content: flex-start;
  width: auto;
  min-width: 112px;
  max-width: 160px;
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
/* Choice commands: the chosen option with a chevron. */
.eui-ribbon__chevron {
  margin-inline-start: 2px;
  vertical-align: middle;
}
/* Switchers: a framed field with the icon, the caption and what is open now. */
.eui-ribbon__command--switch {
  align-self: center;
  flex-direction: row;
  justify-content: flex-start;
  gap: var(--eui-space-2);
  width: auto;
  min-width: 132px;
  max-width: 220px;
  height: calc(100% - 4px);
  margin: 0 var(--eui-space-1);
  padding: 0 var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-raised);
  text-align: start;
}
.eui-ribbon__command--switch > .eui-icon:first-child {
  color: var(--eui-accent);
}
.eui-ribbon__switch {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
}
.eui-ribbon__switch-caption {
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
}
.eui-ribbon__switch-value {
  overflow: hidden;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.eui-ribbon__switch-chevron {
  flex: none;
}
/* Lists of things to add: a dashed frame. */
.eui-ribbon__command--add {
  border: var(--eui-border-width) dashed var(--eui-border);
}
/* Status items: a tinted read-out panel with a tone dot, not a button
   (default cursor, no hover, focus or press state). */
.eui-ribbon__status {
  grid-row: span 3;
  align-self: center;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 2px;
  min-width: 96px;
  max-width: 160px;
  margin: 0 var(--eui-space-1);
  padding: var(--eui-space-1) var(--eui-space-3);
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
  background: var(--eui-raised);
  color: var(--eui-text);
  cursor: default;
  user-select: none;
  --eui-ribbon-status-dot: var(--eui-text-muted);
}
.eui-ribbon__status-state {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  font-weight: 600;
  white-space: nowrap;
}
.eui-ribbon__status-dot {
  flex: none;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--eui-ribbon-status-dot);
}
.eui-ribbon__status-label,
.eui-ribbon__status-detail {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.eui-ribbon__status-detail {
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
}
.eui-ribbon__status--info {
  background: var(--eui-info-soft);
  --eui-ribbon-status-dot: var(--eui-icon-accent);
}
.eui-ribbon__status--success {
  background: var(--eui-success-soft);
  --eui-ribbon-status-dot: var(--eui-success);
}
.eui-ribbon__status--warning {
  background: var(--eui-warning-soft);
  --eui-ribbon-status-dot: var(--eui-warning);
}
.eui-ribbon__status--danger {
  background: var(--eui-danger-soft);
  --eui-ribbon-status-dot: var(--eui-danger);
}
.eui-ribbon__status--small,
.eui-ribbon--compact .eui-ribbon__status {
  grid-row: auto;
  min-width: 0;
  max-width: 200px;
  padding: 1px var(--eui-space-2);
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
.eui-ribbon--compact .eui-ribbon__command--switch {
  width: auto;
  max-width: 200px;
  justify-content: flex-start;
}
.eui-ribbon--compact .eui-ribbon__switch-caption {
  display: none;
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

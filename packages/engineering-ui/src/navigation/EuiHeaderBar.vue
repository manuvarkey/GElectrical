<!--
  SPDX-License-Identifier: MIT
  Copyright (c) 2026 Manu Varkey
  Adapted from GEstimator modern/src/App.vue (title bar) at e4e4fb295899feda5253ba216613c70c1f256d4e
  Styles adapted from GEstimator modern/src/style.css at e4e4fb295899feda5253ba216613c70c1f256d4e

  Header bar of an application window: the application menu, a toolbar of
  common actions, the document title with an unsaved mark, end actions and
  an `end` slot (window buttons). With `window-drag` the empty parts and the
  title move the window (client-side title bar; double click maximises).
  Commands of the menu and both toolbars are reported by id.
-->
<template>
  <div class="eui-header-bar" :data-tauri-drag-region="windowDrag || undefined">
    <EuiApplicationMenu
      :items="menu"
      :name="name"
      :mark="mark"
      :mark-suffix="markSuffix"
      :label="menuLabel"
      @command="emit('command', $event)"
    />
    <div v-if="actions.length" class="eui-header-bar__actions" role="toolbar" :aria-label="actionsLabel">
      <template v-for="(segment, index) in segments(actions)" :key="index">
        <span v-if="segment === 'separator'" class="eui-header-bar__separator" aria-hidden="true" />
        <div
          v-else
          class="eui-header-bar__group"
          :role="segment.label ? 'group' : undefined"
          :aria-label="segment.label"
        >
          <button
            v-for="action in segment.actions"
            :key="action.id"
            type="button"
            class="eui-header-bar__button eui-plain-button"
            :class="{ 'eui-header-bar__button--pressed': action.pressed }"
            :data-command="action.id"
            :aria-label="action.label"
            :aria-pressed="action.pressed === undefined ? undefined : action.pressed"
            :aria-keyshortcuts="shortcutKeys(action)"
            :data-tooltip="tooltip(action)"
            :disabled="busy || action.disabled"
            @click="emit('command', action.id)"
          >
            <EuiIcon :name="action.icon" :size="18" />
          </button>
        </div>
      </template>
    </div>
    <div class="eui-header-bar__title" :data-tauri-drag-region="windowDrag || undefined" :title="title">
      <EuiIcon v-if="titleIcon" :name="titleIcon" :size="15" />
      <span class="eui-header-bar__title-text">{{ title }}</span>
      <span v-if="dirty" class="eui-header-bar__dirty" role="img" aria-label="Unsaved changes" />
    </div>
    <div v-if="endActions.length" class="eui-header-bar__end-actions" role="toolbar" :aria-label="endActionsLabel">
      <template v-for="(segment, index) in segments(endActions)" :key="index">
        <span v-if="segment === 'separator'" class="eui-header-bar__separator" aria-hidden="true" />
        <div
          v-else
          class="eui-header-bar__group"
          :role="segment.label ? 'group' : undefined"
          :aria-label="segment.label"
        >
          <button
            v-for="action in segment.actions"
            :key="action.id"
            type="button"
            class="eui-header-bar__button eui-plain-button"
            :class="{ 'eui-header-bar__button--pressed': action.pressed }"
            :data-command="action.id"
            :aria-label="action.label"
            :aria-pressed="action.pressed === undefined ? undefined : action.pressed"
            :aria-keyshortcuts="shortcutKeys(action)"
            :data-tooltip="tooltip(action)"
            :disabled="action.disabled"
            @click="emit('command', action.id)"
          >
            <EuiIcon :name="action.icon" :size="18" />
          </button>
        </div>
      </template>
    </div>
    <div v-if="$slots.end" class="eui-header-bar__end">
      <slot name="end" />
    </div>
  </div>
</template>

<script setup lang="ts">
import EuiIcon from "../icons/EuiIcon.vue";
import type { EuiIconName } from "../icons/iconPaths";
import EuiApplicationMenu from "./EuiApplicationMenu.vue";
import type { EuiHeaderAction, EuiMenuEntry } from "./types";

export interface EuiHeaderBarProps {
  /** Application name of the menu button. */
  name: string;
  /** Items of the application menu. */
  menu: EuiMenuEntry[];
  /** Common actions after the menu (for example New, Open, Save, Undo, Redo). */
  actions?: EuiHeaderAction[];
  /** Actions before the end slot (for example theme and help). Not disabled while busy. */
  endActions?: EuiHeaderAction[];
  /** Document title. */
  title?: string;
  titleIcon?: EuiIconName | "";
  /** Shows the unsaved changes mark after the title. */
  dirty?: boolean;
  mark?: string;
  markSuffix?: string;
  menuLabel?: string;
  actionsLabel?: string;
  endActionsLabel?: string;
  /** Disables the common actions while a long operation runs. */
  busy?: boolean;
  /** Client-side title bar: the empty parts and the title move the window. */
  windowDrag?: boolean;
}

withDefaults(defineProps<EuiHeaderBarProps>(), {
  actions: () => [],
  endActions: () => [],
  title: "",
  titleIcon: "folder",
  dirty: false,
  mark: "",
  markSuffix: "",
  menuLabel: "Application menu",
  actionsLabel: "Common actions",
  endActionsLabel: "Application actions",
  busy: false,
  windowDrag: false,
});
const emit = defineEmits<{ command: [id: string] }>();

type Button = Exclude<EuiHeaderAction, "separator">;
/** A run of buttons: one button, or consecutive buttons of one group. */
interface Segment {
  label?: string;
  actions: Button[];
}

function segments(list: EuiHeaderAction[]): (Segment | "separator")[] {
  const out: (Segment | "separator")[] = [];
  for (const action of list) {
    const last = out[out.length - 1];
    if (action === "separator") out.push(action);
    else if (action.group && last !== "separator" && last?.label === action.group) last.actions.push(action);
    else out.push({ label: action.group, actions: [action] });
  }
  return out;
}

function shortcutKeys(action: Button) {
  return action.shortcut ? action.shortcut.replace(/Ctrl/g, "Control") : undefined;
}

function tooltip(action: Button) {
  const text = action.tooltip || action.label;
  return action.shortcut ? `${text} (${action.shortcut})` : text;
}
</script>

<style scoped>
.eui-header-bar {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 10px;
  height: max(36px, calc(1lh + 8px));
  padding: 0 8px;
  border-bottom: var(--eui-border-width) solid var(--eui-header-border);
  background: var(--eui-header-background);
  color: var(--eui-text);
  user-select: none;
  min-width: 0;
}
.eui-header-bar__actions,
.eui-header-bar__end-actions {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 3px;
}
.eui-header-bar__end-actions {
  margin-inline-start: auto;
}
.eui-header-bar__separator {
  width: 1px;
  height: 19px;
  margin: 0 5px;
  background: var(--eui-border);
}
.eui-header-bar__group {
  display: flex;
  align-items: center;
}
/* A labelled group: joined buttons in one frame. */
.eui-header-bar__group[role="group"] {
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  overflow: hidden;
}
.eui-header-bar__group[role="group"] > .eui-header-bar__button {
  height: 27px;
  border-radius: 0;
}
/* The group's rounded frame clips its square buttons, which cut the corners
   off the first and last buttons' hover and pressed outline; round their
   outer corners to the frame's inner radius instead. */
.eui-header-bar__group[role="group"] > .eui-header-bar__button:first-child {
  border-start-start-radius: calc(var(--eui-radius) - var(--eui-border-width));
  border-end-start-radius: calc(var(--eui-radius) - var(--eui-border-width));
}
.eui-header-bar__group[role="group"] > .eui-header-bar__button:last-child {
  border-start-end-radius: calc(var(--eui-radius) - var(--eui-border-width));
  border-end-end-radius: calc(var(--eui-radius) - var(--eui-border-width));
}
.eui-header-bar__group[role="group"] > .eui-header-bar__button + .eui-header-bar__button {
  border-inline-start: var(--eui-border-width) solid var(--eui-border-soft);
}
/* Pressed buttons of a group: the fill alone; the outline marks hover. */
.eui-header-bar__group[role="group"] > .eui-header-bar__button--pressed:not(:hover) {
  box-shadow: none;
}
.eui-header-bar__button {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  width: 29px;
  height: 29px;
  border-radius: var(--eui-tool-radius);
  color: var(--eui-icon);
}
/* Hover and pressed states come from the theme style (tokens.css): an amber
   tint and outline by default, the desktop's own fills otherwise. Pressed
   comes last so a hovered pressed button still shows that it is pressed. */
.eui-header-bar__button:hover:not(:disabled) {
  background: var(--eui-hover-fill);
  box-shadow: inset 0 0 0 1px var(--eui-hover-outline);
  color: var(--eui-hover-text);
}
.eui-header-bar__button--pressed {
  background: var(--eui-pressed-fill);
  box-shadow: inset 0 0 0 1px var(--eui-pressed-outline);
  color: var(--eui-pressed-text);
}
.eui-header-bar__button:disabled {
  opacity: 0.38;
}
.eui-header-bar__button:focus-visible {
  outline-offset: -2px;
}
.eui-header-bar__title {
  display: flex;
  flex: 1;
  align-items: center;
  align-self: stretch;
  gap: 9px;
  /* Centred in the GNOME and KDE styles, as their title bars are. */
  justify-content: var(--eui-header-title-justify);
  min-width: 20px;
  overflow: hidden;
  color: var(--eui-text-muted);
  white-space: nowrap;
}
/* The title drags the window: its children let the pointer through. */
.eui-header-bar__title > * {
  pointer-events: none;
}
.eui-header-bar__title-text {
  overflow: hidden;
  text-overflow: ellipsis;
}
.eui-header-bar__dirty {
  flex-shrink: 0;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--eui-warning);
}
.eui-header-bar__title + .eui-header-bar__end {
  margin-inline-start: auto;
}
.eui-header-bar__end {
  display: flex;
  align-items: center;
  align-self: stretch;
}
</style>

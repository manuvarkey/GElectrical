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
      <template v-for="(action, index) in actions" :key="index">
        <span v-if="action === 'separator'" class="eui-header-bar__separator" aria-hidden="true" />
        <button
          v-else
          type="button"
          class="eui-header-bar__button eui-plain-button"
          :class="{ 'eui-header-bar__button--pressed': action.pressed }"
          :data-command="action.id"
          :aria-label="action.label"
          :aria-pressed="action.pressed === undefined ? undefined : action.pressed"
          :aria-keyshortcuts="action.shortcut ? action.shortcut.replace(/Ctrl/g, 'Control') : undefined"
          :data-tooltip="tooltip(action)"
          :disabled="busy || action.disabled"
          @click="emit('command', action.id)"
        >
          <EuiIcon :name="action.icon" :size="18" />
        </button>
      </template>
    </div>
    <div class="eui-header-bar__title" :data-tauri-drag-region="windowDrag || undefined" :title="title">
      <EuiIcon v-if="titleIcon" :name="titleIcon" :size="15" />
      <span class="eui-header-bar__title-text">{{ title }}</span>
      <span v-if="dirty" class="eui-header-bar__dirty" role="img" aria-label="Unsaved changes" />
    </div>
    <div v-if="endActions.length" class="eui-header-bar__end-actions" role="toolbar" :aria-label="endActionsLabel">
      <template v-for="(action, index) in endActions" :key="index">
        <span v-if="action === 'separator'" class="eui-header-bar__separator" aria-hidden="true" />
        <button
          v-else
          type="button"
          class="eui-header-bar__button eui-plain-button"
          :class="{ 'eui-header-bar__button--pressed': action.pressed }"
          :data-command="action.id"
          :aria-label="action.label"
          :aria-pressed="action.pressed === undefined ? undefined : action.pressed"
          :data-tooltip="tooltip(action)"
          :disabled="action.disabled"
          @click="emit('command', action.id)"
        >
          <EuiIcon :name="action.icon" :size="18" />
        </button>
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

function tooltip(action: Exclude<EuiHeaderAction, "separator">) {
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
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
  background: var(--eui-panel);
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
.eui-header-bar__button {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  width: 29px;
  height: 29px;
  color: var(--eui-icon);
}
.eui-header-bar__button:hover:not(:disabled),
.eui-header-bar__button--pressed {
  background: var(--eui-accent-soft);
  box-shadow: inset 0 0 0 1px var(--eui-accent);
  color: var(--eui-accent);
}
.eui-header-bar__button:disabled {
  color: var(--eui-text-disabled);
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

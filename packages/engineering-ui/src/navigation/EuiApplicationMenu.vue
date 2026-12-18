<!--
  SPDX-License-Identifier: MIT
  Copyright (c) 2026 Manu Varkey
  Adapted from GEstimator modern/src/components/ApplicationMenu.vue at e4e4fb295899feda5253ba216613c70c1f256d4e
  Styles adapted from GEstimator modern/src/style.css at e4e4fb295899feda5253ba216613c70c1f256d4e

  Application menu of the header bar: a brand button (application mark and
  name) that opens a menu of application commands. Arrow keys, Home and End
  move between the enabled items, Enter or Space runs one, Escape and Tab
  close the menu (Escape returns focus to the button). Commands are
  reported by id; the host decides what they do.
-->
<template>
  <button
    ref="button"
    type="button"
    class="eui-app-menu__button eui-plain-button"
    aria-haspopup="menu"
    :aria-expanded="open"
    :aria-controls="open ? menuId : undefined"
    :aria-label="buttonLabel"
    :data-tooltip="label"
    @click="toggle"
    @keydown.down.prevent="show(0)"
    @keydown.up.prevent="show(-1)"
  >
    <!-- Generated content: the mark is decoration, not part of the name -->
    <span class="eui-app-menu__mark" aria-hidden="true" :data-mark="mark" :data-suffix="markSuffix" />
    <span class="eui-app-menu__name">{{ name }}</span>
    <EuiIcon name="down" :size="13" />
  </button>
  <Teleport to="body">
    <div
      v-if="open"
      :id="menuId"
      ref="menu"
      class="eui-app-menu"
      role="menu"
      :aria-label="label"
      :style="placement"
      @keydown="menuKeydown"
      @focusout="focusOut"
    >
      <template v-for="(item, index) in items" :key="index">
        <div v-if="item === 'separator'" class="eui-app-menu__separator" role="separator" />
        <button
          v-else
          type="button"
          role="menuitem"
          class="eui-app-menu__item eui-plain-button"
          :class="{ 'eui-app-menu__item--danger': item.danger }"
          :data-menu-command="item.id"
          :aria-disabled="item.disabled || undefined"
          :aria-keyshortcuts="item.shortcut ? item.shortcut.replace(/Ctrl/g, 'Control') : undefined"
          tabindex="-1"
          @click="run(item)"
          @mousemove="!item.disabled && ($event.currentTarget as HTMLElement).focus()"
        >
          <EuiIcon v-if="item.icon" :name="item.icon" :size="17" />
          <span v-else class="eui-app-menu__icon-space" />
          <span class="eui-app-menu__label">{{ item.label }}</span>
          <span v-if="item.shortcut" class="eui-app-menu__shortcut" aria-hidden="true">{{ item.shortcut }}</span>
        </button>
      </template>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, useId } from "vue";
import EuiIcon from "../icons/EuiIcon.vue";
import type { EuiMenuEntry, EuiMenuItem } from "./types";

export interface EuiApplicationMenuProps {
  items: EuiMenuEntry[];
  /** Application name next to the mark. */
  name: string;
  /** Letter(s) of the application mark. */
  mark?: string;
  /** Small glyph at the lower right of the mark. */
  markSuffix?: string;
  /** Accessible name of the button and the menu. */
  label?: string;
}

const props = withDefaults(defineProps<EuiApplicationMenuProps>(), {
  mark: "",
  markSuffix: "",
  label: "Application menu",
});
const emit = defineEmits<{ command: [id: string] }>();

const menuId = `eui-app-menu-${useId()}`;
const button = ref<HTMLButtonElement>();
const menu = ref<HTMLElement>();
const open = ref(false);
const anchor = ref({ left: 0, top: 0 });
const mark = computed(() => props.mark || props.name.slice(0, 1));
/** Accessible name of the button: starts with its visible text (the application name). */
const buttonLabel = computed(() => `${props.name}: ${props.label}`);
const placement = computed(() => ({ left: `${anchor.value.left}px`, top: `${anchor.value.top}px` }));

function enabledItems(): HTMLElement[] {
  return Array.from(menu.value?.querySelectorAll<HTMLElement>('[role="menuitem"]:not([aria-disabled])') ?? []);
}

/** Opens the menu and focuses the enabled item at `index` (negative: from the end). */
async function show(index = 0) {
  const box = button.value?.getBoundingClientRect();
  anchor.value = { left: Math.max(0, box?.left ?? 0), top: box?.bottom ?? 0 };
  open.value = true;
  document.addEventListener("pointerdown", outside, true);
  await nextTick();
  const items = enabledItems();
  items.at(index < 0 ? items.length + index : index)?.focus();
}

function close(returnFocus = false) {
  if (!open.value) return;
  open.value = false;
  document.removeEventListener("pointerdown", outside, true);
  if (returnFocus) button.value?.focus();
}

function toggle() {
  if (open.value) close();
  else void show(0);
}

function outside(event: PointerEvent) {
  const target = event.target as Node;
  if (!menu.value?.contains(target) && !button.value?.contains(target)) close();
}

function focusOut(event: FocusEvent) {
  const next = event.relatedTarget as Node | null;
  if (next && !menu.value?.contains(next) && !button.value?.contains(next)) close();
}

function run(item: EuiMenuItem) {
  if (item.disabled) return;
  close(true);
  emit("command", item.id);
}

function menuKeydown(event: KeyboardEvent) {
  const items = enabledItems();
  const index = items.indexOf(document.activeElement as HTMLElement);
  let next = -1;
  switch (event.key) {
    case "ArrowDown":
      next = (index + 1) % items.length;
      break;
    case "ArrowUp":
      next = (index - 1 + items.length) % items.length;
      break;
    case "Home":
      next = 0;
      break;
    case "End":
      next = items.length - 1;
      break;
    case "Escape":
      event.preventDefault();
      close(true);
      return;
    case "Tab":
      close();
      return;
    default:
      return;
  }
  event.preventDefault();
  items[next]?.focus();
}

onBeforeUnmount(() => document.removeEventListener("pointerdown", outside, true));

defineExpose({ show, close });
</script>

<style scoped>
.eui-app-menu__button {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  align-self: center;
  gap: 9px;
  padding: 3px 7px 3px 0;
  color: var(--eui-text);
  font-size: var(--eui-font-size-heading);
  font-weight: 650;
  letter-spacing: -0.5px;
  white-space: nowrap;
}
.eui-app-menu__button:hover,
.eui-app-menu__button[aria-expanded="true"] {
  /* Hover fill and outline of the theme style; the default style shows
     only the amber outline here, as before. */
  background: var(--eui-app-menu-hover-fill, transparent);
  box-shadow: inset 0 0 0 1px var(--eui-hover-outline);
}
:root[data-theme-style="adwaita"] .eui-app-menu__button,
:root[data-theme-style="breeze"] .eui-app-menu__button,
:root[data-theme-style="fluent"] .eui-app-menu__button {
  --eui-app-menu-hover-fill: var(--eui-hover-fill);
  border-radius: var(--eui-tool-radius);
}
.eui-app-menu__button:focus-visible {
  outline-offset: -2px;
}
.eui-app-menu__button .eui-icon {
  color: var(--eui-icon);
}
.eui-app-menu__mark {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: var(--eui-radius);
  background: var(--eui-accent-fill);
  box-shadow: inset 0 1px 1px #ffffff30;
  color: #fff;
  font-size: 1.15rem;
  font-weight: 650;
  letter-spacing: 0;
}
.eui-app-menu__mark::before {
  content: attr(data-mark);
}
.eui-app-menu__mark::after {
  content: attr(data-suffix);
  position: absolute;
  right: 2px;
  bottom: 1px;
  color: #badaff;
  font-size: 0.68rem;
  line-height: 1;
}
.eui-app-menu {
  position: fixed;
  z-index: var(--eui-z-popup);
  display: flex;
  flex-direction: column;
  min-width: 255px;
  max-height: calc(100vh - 48px);
  overflow-y: auto;
  padding: var(--eui-space-1) 0;
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-panel);
  box-shadow: var(--eui-shadow);
  color: var(--eui-text);
}
.eui-app-menu__item {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 7px 12px;
  color: var(--eui-text);
  text-align: start;
  white-space: nowrap;
}
.eui-app-menu__item .eui-icon {
  color: var(--eui-icon);
}
.eui-app-menu__item:focus {
  outline: none;
}
.eui-app-menu__item:not([aria-disabled]):focus,
.eui-app-menu__item:not([aria-disabled]):focus .eui-icon {
  background: var(--eui-menu-hover-fill);
  color: var(--eui-menu-hover-text);
}
.eui-app-menu__item:focus-visible {
  box-shadow: inset 0 0 0 var(--eui-focus-width) var(--eui-focus-ring);
}
.eui-app-menu__item[aria-disabled] {
  opacity: 0.45;
  cursor: default;
}
.eui-app-menu__item--danger:not([aria-disabled]) .eui-icon {
  color: var(--eui-danger);
}
.eui-app-menu__icon-space {
  width: 17px;
}
.eui-app-menu__label {
  flex: 1;
}
.eui-app-menu__shortcut {
  margin-inline-start: var(--eui-space-5);
  color: var(--eui-text-hint);
  font-size: var(--eui-font-size-small);
}
.eui-app-menu__separator {
  margin: 5px;
  border-top: var(--eui-border-width) solid var(--eui-border);
}
</style>

<!--
  SPDX-License-Identifier: MIT
  Copyright (c) 2026 Manu Varkey

  Choice list of a ribbon command with `options` (internal to EuiRibbon):
  a menu of radio items under the command button. Opens on the button's
  click or Alt+Down; arrow keys, Home and End move, Enter or Space chooses,
  Escape closes and returns focus to the button, Tab closes.
-->
<template>
  <Teleport to="body">
    <div
      v-if="open"
      ref="menu"
      class="eui-ribbon-menu"
      role="menu"
      :aria-label="label"
      :style="{ left: `${anchor.left}px`, top: `${anchor.top}px` }"
      @keydown="keydown"
      @focusout="focusOut"
    >
      <button
        v-for="option in options"
        :key="option.value"
        type="button"
        role="menuitemradio"
        class="eui-ribbon-menu__item eui-plain-button"
        :aria-checked="option.value === value"
        :aria-disabled="option.disabled || undefined"
        :data-value="option.value"
        tabindex="-1"
        @click="choose(option)"
        @mousemove="!option.disabled && ($event.currentTarget as HTMLElement).focus()"
      >
        <span class="eui-ribbon-menu__mark" aria-hidden="true">
          <EuiIcon v-if="option.value === value" name="check" :size="14" />
        </span>
        <EuiIcon v-if="option.icon" class="eui-ribbon-menu__icon" :name="option.icon" :size="20" />
        <span class="eui-ribbon-menu__label">
          {{ option.label }}
          <span v-if="option.detail" class="eui-ribbon-menu__detail">{{ option.detail }}</span>
        </span>
      </button>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref } from "vue";
import EuiIcon from "../icons/EuiIcon.vue";
import type { EuiRibbonOption } from "./types";

const props = defineProps<{ options: EuiRibbonOption[]; value?: string; label: string }>();
const emit = defineEmits<{ choose: [value: string] }>();

const menu = ref<HTMLElement>();
const open = ref(false);
const anchor = ref({ left: 0, top: 0 });
let owner: HTMLElement | null = null;

function items(): HTMLElement[] {
  return Array.from(menu.value?.querySelectorAll<HTMLElement>('[role="menuitemradio"]:not([aria-disabled])') ?? []);
}

async function show(button: HTMLElement) {
  owner = button;
  const box = button.getBoundingClientRect();
  anchor.value = { left: Math.max(0, box.left), top: box.bottom };
  open.value = true;
  document.addEventListener("pointerdown", outside, true);
  await nextTick();
  const list = items();
  (list.find((item) => item.dataset.value === props.value) ?? list[0])?.focus();
}

function close(returnFocus = false) {
  if (!open.value) return;
  open.value = false;
  document.removeEventListener("pointerdown", outside, true);
  if (returnFocus) owner?.focus();
}

function toggle(button: HTMLElement) {
  if (open.value) close();
  else void show(button);
}

function outside(event: PointerEvent) {
  const target = event.target as Node;
  if (!menu.value?.contains(target) && !owner?.contains(target)) close();
}

function focusOut(event: FocusEvent) {
  const next = event.relatedTarget as Node | null;
  if (next && !menu.value?.contains(next) && !owner?.contains(next)) close();
}

function choose(option: EuiRibbonOption) {
  if (option.disabled) return;
  close(true);
  if (option.value !== props.value) emit("choose", option.value);
}

function keydown(event: KeyboardEvent) {
  const list = items();
  const index = list.indexOf(document.activeElement as HTMLElement);
  let next = -1;
  switch (event.key) {
    case "ArrowDown":
      next = (index + 1) % list.length;
      break;
    case "ArrowUp":
      next = (index - 1 + list.length) % list.length;
      break;
    case "Home":
      next = 0;
      break;
    case "End":
      next = list.length - 1;
      break;
    case "Escape":
      event.preventDefault();
      event.stopPropagation();
      close(true);
      return;
    case "Tab":
      close();
      return;
    default:
      return;
  }
  event.preventDefault();
  list[next]?.focus();
}

onBeforeUnmount(() => document.removeEventListener("pointerdown", outside, true));

defineExpose({ show, close, toggle, isOpen: () => open.value });
</script>

<style scoped>
.eui-ribbon-menu {
  position: fixed;
  z-index: var(--eui-z-popup);
  display: flex;
  flex-direction: column;
  min-width: 180px;
  max-height: calc(100vh - 48px);
  overflow-y: auto;
  padding: var(--eui-space-1) 0;
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-panel);
  box-shadow: var(--eui-shadow);
  color: var(--eui-text);
}
.eui-ribbon-menu__item {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  padding: 6px 12px 6px 8px;
  color: var(--eui-text);
  text-align: start;
  white-space: nowrap;
}
.eui-ribbon-menu__item:focus {
  outline: none;
  background: var(--eui-menu-hover-fill);
  color: var(--eui-menu-hover-text);
}
.eui-ribbon-menu__item[aria-disabled] {
  opacity: 0.38;
}
.eui-ribbon-menu__icon {
  flex: none;
}
.eui-ribbon-menu__label {
  display: flex;
  flex-direction: column;
}
.eui-ribbon-menu__detail {
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
}
.eui-ribbon-menu__mark {
  display: inline-flex;
  width: 14px;
  color: var(--eui-accent);
}
</style>

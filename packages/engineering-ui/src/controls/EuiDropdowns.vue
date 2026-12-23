<!--
  SPDX-License-Identifier: MIT
  Copyright (c) 2026 Manu Varkey
  Adapted from GEstimator modern/src/components/ThemedDropdowns.vue at 09cc2b88a86b01581351f46b16125d6a0495360f

  Themed value lists for native single-value selects. Mount it once near the
  root. Bindings stay on the original <select>; only its popup is replaced by
  an anchored, field-width listbox drawn with theme tokens instead of the
  platform's unthemed popup. The options of an <optgroup> are indented below
  its bold heading. Keeps option groups, disabled options, arrows,
  Home/End, type-to-select, Enter/Space, Escape and Tab. List boxes
  (`size` > 1) and multiple selects keep their native behaviour.
-->
<template>
  <Teleport to="body">
    <div
      v-if="target"
      :id="listId"
      ref="panel"
      class="eui-dropdown"
      role="listbox"
      :aria-label="listLabel"
      :style="placement"
      @mousedown.prevent
    >
      <template v-for="(option, index) in options" :key="index">
        <div
          v-if="option.group && (index === 0 || option.group !== options[index - 1]?.group)"
          class="eui-dropdown__group"
          role="presentation"
        >
          {{ option.group }}
        </div>
        <div
          :id="`${listId}-${index}`"
          role="option"
          class="eui-dropdown__option"
          :class="{
            'eui-dropdown__option--grouped': !!option.group,
            'eui-dropdown__option--active': index === active,
            'eui-dropdown__option--disabled': option.disabled,
          }"
          :aria-selected="option.value === target.value"
          :aria-disabled="option.disabled || undefined"
          @mousemove="!option.disabled && (active = index)"
          @click="choose(index)"
        >
          {{ option.label }}
        </div>
      </template>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useId } from "vue";

export interface EuiDropdownsProps {
  /** Selects to enhance; others keep the platform popup. */
  selector?: string;
}

const props = withDefaults(defineProps<EuiDropdownsProps>(), { selector: "select.eui-input" });

interface Choice {
  label: string;
  value: string;
  disabled: boolean;
  group: string;
}

const listId = `eui-dropdown-${useId()}`;
const target = ref<HTMLSelectElement>();
const options = ref<Choice[]>([]);
const active = ref(-1);
const panel = ref<HTMLElement>();
const placement = ref<Record<string, string>>({});
let prefix = "";
let typedAt = 0;

const listLabel = computed(() => {
  const select = target.value;
  if (!select) return "";
  return (
    select.getAttribute("aria-label") || select.labels?.[0]?.textContent?.replace(/\s+/g, " ").trim() || "Choose option"
  );
});

// Tag checks rather than instanceof, which fails across window globals.
function isSelect(element: unknown): element is HTMLSelectElement {
  return (element as Element | null)?.nodeType === 1 && (element as Element).tagName === "SELECT";
}

function enhanced(element: EventTarget | null): element is HTMLSelectElement {
  return (
    isSelect(element) &&
    !element.disabled &&
    !element.multiple &&
    (element.size || 0) <= 1 &&
    element.matches(props.selector)
  );
}

function close() {
  target.value?.setAttribute("aria-expanded", "false");
  target.value?.removeAttribute("aria-controls");
  target.value?.removeAttribute("aria-activedescendant");
  target.value = undefined;
}

function position() {
  if (!target.value || !panel.value) return;
  const rect = target.value.getBoundingClientRect();
  const below = window.innerHeight - rect.bottom - 8;
  const above = rect.top - 8;
  const upward = below < 180 && above > below;
  const height = Math.min(320, Math.max(60, upward ? above : below));
  const width = Math.min(rect.width, window.innerWidth - 16);
  placement.value = {
    width: `${width}px`,
    left: `${Math.max(8, Math.min(rect.left, window.innerWidth - width - 8))}px`,
    top: `${upward ? Math.max(8, rect.top - Math.min(panel.value.scrollHeight, height) - 3) : rect.bottom + 3}px`,
    maxHeight: `${height}px`,
  };
}

async function show(select: HTMLSelectElement) {
  if (target.value === select) return close();
  close();
  prefix = "";
  typedAt = 0;
  target.value = select;
  options.value = Array.from(select.options)
    .filter((option) => !option.hidden)
    .map((option) => {
      const parent = option.parentElement;
      const group = parent?.tagName === "OPTGROUP" ? (parent as HTMLOptGroupElement) : undefined;
      return {
        label: option.label || option.text,
        value: option.value,
        disabled: option.disabled || !!group?.disabled,
        group: group?.label ?? "",
      };
    });
  active.value = options.value.findIndex((option) => option.value === select.value && !option.disabled);
  select.setAttribute("aria-expanded", "true");
  select.setAttribute("aria-controls", listId);
  select.focus();
  await nextTick();
  position();
  reveal();
}

function reveal() {
  if (active.value < 0) return;
  target.value?.setAttribute("aria-activedescendant", `${listId}-${active.value}`);
  document.getElementById(`${listId}-${active.value}`)?.scrollIntoView?.({ block: "nearest" });
}

function move(delta: number) {
  for (let i = active.value + delta; i >= 0 && i < options.value.length; i += delta) {
    if (!options.value[i]!.disabled) {
      active.value = i;
      void nextTick(reveal);
      return;
    }
  }
}

function choose(index: number) {
  const select = target.value;
  const option = options.value[index];
  if (!select || !option || option.disabled) return;
  const changed = select.value !== option.value;
  select.value = option.value;
  if (changed) {
    select.dispatchEvent(new Event("input", { bubbles: true }));
    select.dispatchEvent(new Event("change", { bubbles: true }));
  }
  close();
  select.focus();
}

function pointer(event: MouseEvent) {
  if (event.button !== 0) return;
  if (enhanced(event.target)) {
    event.preventDefault();
    void show(event.target);
  } else if (!panel.value?.contains(event.target as Node | null)) close();
}

const navigation = ["ArrowDown", "ArrowUp", "Home", "End", "Enter", " ", "Escape"];

function keyboard(event: KeyboardEvent) {
  if (!enhanced(event.target) || event.ctrlKey || event.metaKey || event.altKey) return;
  if (!target.value) {
    if (["ArrowDown", "ArrowUp", "Enter", " "].includes(event.key)) {
      event.preventDefault();
      event.stopPropagation();
      void show(event.target);
    }
    return;
  }
  if (event.key === "Tab") return close();
  if (!navigation.includes(event.key) && event.key.length !== 1) return;
  // Consumed here, so an enclosing dialog does not also act on Escape or Enter.
  event.preventDefault();
  event.stopPropagation();
  if (event.key === "Escape") close();
  else if (event.key === "Enter" || event.key === " ") choose(active.value);
  else if (event.key === "ArrowDown") move(1);
  else if (event.key === "ArrowUp") move(-1);
  else if (event.key === "Home") {
    active.value = -1;
    move(1);
  } else if (event.key === "End") {
    active.value = options.value.length;
    move(-1);
  } else {
    prefix = (Date.now() - typedAt > 700 ? "" : prefix) + event.key.toLocaleLowerCase();
    typedAt = Date.now();
    const index = options.value.findIndex(
      (option) => !option.disabled && option.label.toLocaleLowerCase().startsWith(prefix),
    );
    if (index >= 0) {
      active.value = index;
      void nextTick(reveal);
    }
  }
}

function blur(event: FocusEvent) {
  if (event.target === target.value) close();
}

onMounted(() => {
  document.addEventListener("mousedown", pointer, true);
  document.addEventListener("keydown", keyboard, true);
  document.addEventListener("focusout", blur, true);
  window.addEventListener("resize", close);
  document.addEventListener("scroll", position, true);
});
onBeforeUnmount(() => {
  close();
  document.removeEventListener("mousedown", pointer, true);
  document.removeEventListener("keydown", keyboard, true);
  document.removeEventListener("focusout", blur, true);
  window.removeEventListener("resize", close);
  document.removeEventListener("scroll", position, true);
});
</script>

<style>
.eui-dropdown {
  position: fixed;
  z-index: var(--eui-z-popup);
  box-sizing: border-box;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: var(--eui-space-1);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-raised);
  color: var(--eui-text);
  box-shadow: var(--eui-shadow);
  font-family: var(--eui-font-family);
  font-size: var(--eui-font-size);
  line-height: var(--eui-line-height);
}
.eui-dropdown__option {
  min-height: var(--eui-row-height);
  padding: var(--eui-space-1) var(--eui-space-3);
  border-radius: var(--eui-radius);
  cursor: pointer;
  overflow-wrap: anywhere;
}
/* Below the heading of its option group: indented, so the two read apart */
.eui-dropdown__option--grouped {
  padding-left: calc(var(--eui-space-3) * 3);
}
.eui-dropdown__option[aria-selected="true"] {
  color: var(--eui-accent);
  font-weight: 600;
}
.eui-dropdown__option--active {
  background: var(--eui-menu-hover-fill);
  outline: var(--eui-border-width) solid var(--eui-menu-hover-outline);
  outline-offset: -1px;
}
.eui-dropdown__option--disabled {
  color: var(--eui-text-disabled);
  cursor: default;
}
.eui-dropdown__group {
  padding: var(--eui-space-3) var(--eui-space-3) var(--eui-space-1);
  font-weight: 700;
}
</style>

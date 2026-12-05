<!--
  SPDX-License-Identifier: MIT
  Copyright (c) 2026 Manu Varkey

  One choice from a few options shown as cards with a small picture (the
  `visual` slot) above the label, for settings whose options are easier to
  recognise than to read (theme, paper size, page orientation). A radio
  group: one tab stop, arrow keys, Home and End move and choose, Space and
  Enter choose. Pattern from the visual setting choices of Open Planner
  Studio's settings dialog; written for EngineeringUI.
-->
<template>
  <div
    ref="root"
    class="eui-choice-cards"
    :class="{ 'eui-choice-cards--compact': compact }"
    role="radiogroup"
    :aria-label="label"
    :aria-disabled="disabled || undefined"
    :style="{ '--eui-choice-columns': String(columns ?? options.length) }"
    @keydown="keydown"
  >
    <button
      v-for="(option, index) in options"
      :key="option.value"
      type="button"
      role="radio"
      class="eui-choice-cards__card"
      :class="{ 'eui-choice-cards__card--active': option.value === modelValue }"
      :aria-checked="option.value === modelValue"
      :tabindex="index === focusIndex ? 0 : -1"
      :disabled="disabled || option.disabled"
      :data-value="option.value"
      :data-tooltip="option.description || undefined"
      @click="choose(option)"
    >
      <span v-if="$slots.visual" class="eui-choice-cards__visual" aria-hidden="true">
        <slot name="visual" :option="option" :selected="option.value === modelValue" />
      </span>
      <span class="eui-choice-cards__label">{{ option.label }}</span>
    </button>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { moveRovingFocus } from "../composables/rovingFocus";

export interface EuiChoiceOption {
  value: string;
  label: string;
  /** Tooltip text. */
  description?: string;
  disabled?: boolean;
}

export interface EuiChoiceCardsProps {
  modelValue: string;
  options: EuiChoiceOption[];
  /** Accessible name of the group. */
  label: string;
  /** Cards per row (default: all in one row). */
  columns?: number;
  /** Smaller cards (for example per row of a list). */
  compact?: boolean;
  disabled?: boolean;
}

const props = withDefaults(defineProps<EuiChoiceCardsProps>(), { compact: false, disabled: false });
const emit = defineEmits<{ "update:modelValue": [value: string] }>();

const root = ref<HTMLElement | null>(null);
const focusIndex = computed(() =>
  Math.max(
    0,
    props.options.findIndex((o) => o.value === props.modelValue),
  ),
);

function choose(option: EuiChoiceOption) {
  if (props.disabled || option.disabled || option.value === props.modelValue) return;
  emit("update:modelValue", option.value);
}

function keydown(event: KeyboardEvent) {
  const cards = Array.from(root.value?.querySelectorAll<HTMLButtonElement>(".eui-choice-cards__card") ?? []);
  const enabled = cards.filter((card) => !card.disabled);
  const vertical = event.key === "ArrowUp" || event.key === "ArrowDown";
  const index = moveRovingFocus(event, enabled, vertical ? "vertical" : "horizontal");
  if (index < 0) return;
  const option = props.options.find((o) => o.value === enabled[index]!.dataset.value);
  if (option) choose(option);
}
</script>

<style scoped>
.eui-choice-cards {
  display: grid;
  grid-template-columns: repeat(var(--eui-choice-columns), minmax(0, 1fr));
  gap: var(--eui-space-3);
}
.eui-choice-cards__card {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  min-width: 0;
  padding: var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius-large);
  background: var(--eui-raised);
  color: var(--eui-text);
  font: inherit;
  text-align: start;
  cursor: pointer;
}
.eui-choice-cards__card:hover:not(:disabled) {
  border-color: var(--eui-accent);
}
.eui-choice-cards__card:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: 1px;
}
.eui-choice-cards__card--active {
  border-color: var(--eui-accent);
  background: var(--eui-accent-soft);
  box-shadow: inset 0 0 0 var(--eui-border-width) var(--eui-accent);
}
.eui-choice-cards__card:disabled {
  cursor: default;
  color: var(--eui-text-disabled);
}
.eui-choice-cards__visual {
  display: block;
  overflow: hidden;
  height: 52px;
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
  background: var(--eui-panel);
}
.eui-choice-cards__label {
  font-weight: 500;
  line-height: 1.3;
}
.eui-choice-cards__card--active .eui-choice-cards__label {
  font-weight: 600;
}
.eui-choice-cards--compact {
  gap: var(--eui-space-2);
}
.eui-choice-cards--compact .eui-choice-cards__card {
  padding: var(--eui-space-1) var(--eui-space-2);
  gap: var(--eui-space-1);
  border-radius: var(--eui-radius);
}
.eui-choice-cards--compact .eui-choice-cards__visual {
  height: 28px;
}
.eui-choice-cards--compact .eui-choice-cards__label {
  font-size: var(--eui-font-size-small);
}
</style>

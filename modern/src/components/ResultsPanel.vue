<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Results overlay (ADR 0067): choice of the result shown over the drawing,
     its legend and the list of its values, those that need attention first.
     A click on a value shows its element or node on the drawing. -->
<template>
  <DrawingPanel v-model:open="open" title="Results" data-testid="results-panel">
    <p v-if="!data" class="results-panel__note" role="note">
      {{ completed ? "Loading…" : "No results. Run the analysis first." }}
    </p>
    <template v-else>
      <select
        class="eui-input results-panel__choice"
        aria-label="Result shown on the drawing"
        data-testid="results-quantity"
        :value="quantity?.id"
        @change="emit('choose', ($event.target as HTMLSelectElement).value)"
      >
        <optgroup v-for="group in groups" :key="group.name" :label="group.name">
          <option v-for="item in group.items" :key="item.id" :value="item.id">{{ item.caption }}</option>
        </optgroup>
      </select>
      <p v-if="data.summary.stale" class="results-panel__stale" role="note">
        Results are out of date; run the analysis again.
      </p>
      <template v-else-if="quantity">
        <p class="results-panel__note">{{ quantity.description }}</p>
        <p v-if="!quantity.values.length" class="results-panel__note" role="note">{{ quantity.missing }}</p>
        <template v-else>
          <ul class="results-panel__list" aria-label="Legend">
            <li v-for="item in legend" :key="item.label" class="results-panel__legend">
              <svg width="16" height="16" viewBox="-3 -3 16 16" aria-hidden="true" :style="{ color: item.color }">
                <rect x="-2.5" y="-2.5" width="15" height="15" rx="3" class="results-panel__swatch" />
                <path v-if="item.sign" :d="item.sign" class="results-panel__sign" />
              </svg>
              <span>{{ item.label }}</span>
              <span class="results-panel__number">{{ item.count }}</span>
            </li>
          </ul>
          <p v-if="quantity.limit_caption && hasLimit" class="results-panel__note">
            Limit: {{ quantity.limit_caption }}
          </p>
          <h3 class="results-panel__subtitle">Values</h3>
          <ul class="results-panel__list results-panel__values" aria-label="Values" data-testid="results-values">
            <li v-for="value in quantity.values" :key="value.key">
              <button
                type="button"
                class="results-panel__value"
                :aria-label="valueLabel(value)"
                :data-tooltip-heading="value.note ? value.ref : undefined"
                :data-tooltip="value.note || undefined"
                @click="emit('reveal', value)"
              >
                <svg
                  width="16"
                  height="16"
                  viewBox="-3 -3 16 16"
                  aria-hidden="true"
                  :style="{ color: valueColor(value) }"
                >
                  <rect x="-2.5" y="-2.5" width="15" height="15" rx="3" class="results-panel__swatch" />
                  <path
                    v-if="valueSign(quantity, value)"
                    :d="valueSign(quantity, value)!"
                    class="results-panel__sign"
                  />
                </svg>
                <span class="results-panel__ref">{{ value.ref }}</span>
                <span class="results-panel__number">{{ value.text }}</span>
              </button>
            </li>
          </ul>
        </template>
      </template>
    </template>
  </DrawingPanel>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { STATE_ORDER, bandColor, quantityGroups, stateColor, valueColor, valueSign } from "../resultOverlay";
import type { ResultOverlay, ResultQuantity, ResultValue } from "../services/types";
import DrawingPanel from "./DrawingPanel.vue";

const props = defineProps<{
  data: ResultOverlay | null;
  /** The result shown on the drawing. */
  quantity: ResultQuantity | null;
  /** The document has a completed analysis. */
  completed: boolean;
}>();
const emit = defineEmits<{ choose: [id: string]; reveal: [value: ResultValue] }>();

const open = ref(true);
const groups = computed(() => quantityGroups(props.data?.quantities ?? []));
const hasLimit = computed(() => !!props.quantity?.values.some((value) => value.limit !== null));

/** States and bands in use, with the number of values in each. */
const legend = computed(() => {
  const quantity = props.quantity;
  if (!quantity) return [];
  const states = STATE_ORDER.map((state) => ({
    ...quantity.states[state],
    color: stateColor(state),
    count: quantity.values.filter((value) => value.state === state).length,
  }));
  const bands = quantity.bands.map((label, band) => ({
    label,
    color: bandColor(band),
    sign: null,
    count: quantity.values.filter((value) => !value.state && value.band === band).length,
  }));
  return [...states.filter((item) => item.count), ...bands];
});

function valueLabel(value: ResultValue): string {
  const state = value.state && props.quantity ? `, ${props.quantity.states[value.state].label}` : "";
  return `Show ${value.ref}: ${value.text}${state}`;
}
</script>

<style scoped>
.results-panel__choice {
  width: 100%;
}
.results-panel__note,
.results-panel__stale {
  margin: var(--eui-space-2) 0 0;
}
.results-panel__note {
  color: var(--eui-text-muted);
}
.results-panel__stale {
  color: var(--eui-warning);
}
.results-panel__subtitle {
  margin: var(--eui-space-2) 0 0;
  font-size: var(--eui-font-size-small);
  font-weight: 600;
  line-height: var(--eui-line-height);
}
.results-panel__list {
  margin: var(--eui-space-1) 0 0;
  padding: 0;
  list-style: none;
}
.results-panel__values {
  max-height: 240px;
  overflow: auto;
}
.results-panel__legend,
.results-panel__value {
  display: grid;
  grid-template-columns: 16px 1fr auto;
  align-items: center;
  gap: var(--eui-space-2);
  min-height: 22px;
}
.results-panel__value {
  width: 100%;
  min-height: 24px;
  padding: 0 var(--eui-space-1);
  border: 0;
  border-radius: var(--eui-radius);
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.results-panel__value:hover {
  background: var(--eui-hover);
}
.results-panel__value:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: -2px;
}
.results-panel__ref {
  min-width: 0;
  overflow-wrap: anywhere;
}
.results-panel__number {
  font-variant-numeric: tabular-nums;
}
.results-panel__swatch {
  fill: currentColor;
}
/* The sign is cut out of the coloured square */
.results-panel__sign {
  fill: none;
  stroke: var(--eui-raised);
  stroke-width: 2;
  stroke-linecap: round;
}
</style>

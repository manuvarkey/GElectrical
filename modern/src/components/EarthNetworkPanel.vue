<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Legend of the earth network overlay (ADR 0047 §7). Lists the project's
     earth networks from the backend (`earthnetworks.overlay`) with their
     colour, resistance and the elements connected to them; a row selects
     those elements. The badge letters on the drawing name the connection
     point, so the overlay can be read without colour too. -->
<template>
  <section class="net-panel" aria-label="Earth networks" data-testid="earth-network-panel" @pointerdown.stop>
    <header class="net-panel__head">
      <h2 class="net-panel__title">Earth networks</h2>
      <button
        type="button"
        class="net-panel__toggle"
        :aria-expanded="open"
        :aria-label="open ? 'Collapse the earth network legend' : 'Expand the earth network legend'"
        @click="open = !open"
      >
        {{ open ? "−" : "+" }}
      </button>
    </header>
    <template v-if="open">
      <p v-if="!data.networks.length" class="net-panel__note">This project has no earth networks.</p>
      <ul v-else class="net-panel__list" aria-label="Networks">
        <li v-for="network in data.networks" :key="network.uid">
          <button
            type="button"
            class="net-panel__row"
            :aria-label="`Select the ${network.members.length} elements on ${network.name}`"
            @click="emit('select', network.members)"
          >
            <span class="net-panel__swatch" :style="{ borderColor: networkColor(network.colour) }" aria-hidden="true" />
            <span class="net-panel__name">{{ network.name }}</span>
            <span class="net-panel__r">{{ network.r_earth ? `${network.r_earth} Ω` : "ideal" }}</span>
            <span class="net-panel__count">({{ network.members.length }})</span>
          </button>
        </li>
      </ul>
      <ul class="net-panel__key" aria-label="Badges">
        <li><b>N</b> neutral earth</li>
        <li><b>PE</b> protective conductor earth</li>
        <li><b>RE</b> substation earth (tank, frame)</li>
        <li><b>E</b> busbar earth</li>
        <li><span class="net-panel__open" aria-hidden="true">⊗</span> return conductor open at this end</li>
      </ul>
      <button type="button" class="net-panel__edit" @click="emit('edit')">Edit earth networks…</button>
    </template>
  </section>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { networkColor } from "../earthNetworks";
import type { EarthNetworkOverlay } from "../services/types";

defineProps<{ data: EarthNetworkOverlay }>();
const emit = defineEmits<{ select: [uids: string[]]; edit: [] }>();
const open = ref(true);
</script>

<style scoped>
.net-panel {
  width: 260px;
  padding: var(--eui-space-2) var(--eui-space-3);
  background: var(--eui-raised);
  color: inherit;
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  box-shadow: var(--eui-shadow);
  font-size: var(--eui-font-size-small);
}
.net-panel__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.net-panel__title {
  margin: 0;
  font-size: var(--eui-font-size);
  font-weight: 600;
}
.net-panel__toggle,
.net-panel__edit {
  min-width: 24px;
  min-height: 24px;
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: transparent;
  color: inherit;
  font: inherit;
  cursor: pointer;
}
.net-panel__edit {
  width: 100%;
  margin-top: var(--eui-space-2);
}
.net-panel__list,
.net-panel__key {
  list-style: none;
  margin: var(--eui-space-1) 0 0;
  padding: 0;
}
.net-panel__row {
  display: grid;
  grid-template-columns: 18px 1fr auto auto;
  align-items: center;
  gap: var(--eui-space-2);
  width: 100%;
  min-height: 24px;
  padding: var(--eui-space-1);
  border: 0;
  border-radius: var(--eui-radius);
  background: transparent;
  color: inherit;
  text-align: left;
  font: inherit;
  cursor: pointer;
}
.net-panel__row:hover,
.net-panel__edit:hover {
  background: var(--eui-hover);
}
.net-panel__row:focus-visible,
.net-panel__toggle:focus-visible,
.net-panel__edit:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.net-panel__swatch {
  width: 14px;
  height: 14px;
  border: 3px solid;
  border-radius: 3px;
}
.net-panel__name {
  min-width: 0;
  overflow-wrap: anywhere;
}
.net-panel__r,
.net-panel__count,
.net-panel__note {
  color: var(--eui-icon);
}
.net-panel__note {
  margin: var(--eui-space-2) 0 0;
}
.net-panel__key {
  margin-top: var(--eui-space-2);
  color: var(--eui-icon);
}
.net-panel__key b {
  display: inline-block;
  min-width: 22px;
  color: var(--eui-text, inherit);
}
.net-panel__open {
  display: inline-block;
  min-width: 22px;
  color: var(--eui-schematic-warning);
}
</style>

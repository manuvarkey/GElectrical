<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Legend, zones and earth networks of the earthing overlay (ADR 0037 §6,
     ADR 0047 §7). Shows the systems the backend resolved (`drawing.earthing`)
     and the earth networks (`earthnetworks.overlay`). A zone row is one
     region (an earthing zone split at its busbar overrides). A zone row
     shows that zone alone, with only its earth networks; a network row shows
     that network alone. Clicking the row again, *Show all* or Escape shows
     everything again. Rows do not change the selection.
     Colours come from theme tokens; the hatch display gives every system its
     own pattern, so the overlay can be read without colour too. -->
<template>
  <section class="earth-panel" aria-label="Earthing systems" data-testid="earthing-panel" @pointerdown.stop>
    <header class="earth-panel__head">
      <h2 class="earth-panel__title">Earthing systems</h2>
      <!-- In the header and always laid out, so nothing moves when a row is clicked -->
      <button
        type="button"
        class="earth-panel__show"
        :class="{ 'earth-panel__all--hidden': !focus }"
        :disabled="!focus"
        data-testid="earthing-show-all"
        @click="emit('focus', null)"
      >
        Show all
      </button>
      <button
        type="button"
        class="earth-panel__toggle"
        :aria-expanded="open"
        :aria-label="open ? 'Collapse the earthing legend' : 'Expand the earthing legend'"
        @click="open = !open"
      >
        {{ open ? "−" : "+" }}
      </button>
    </header>
    <template v-if="open">
      <div class="earth-panel__display" role="group" aria-label="Overlay display">
        <button
          v-for="mode in DISPLAYS"
          :key="mode.value"
          type="button"
          class="earth-panel__mode"
          :aria-pressed="earthingDisplay === mode.value"
          @click="earthingDisplay = mode.value"
        >
          {{ mode.label }}
        </button>
      </div>
      <ul class="earth-panel__legend" aria-label="Legend">
        <li v-for="style in EARTHING_STYLES" :key="style.slug" class="earth-panel__item">
          <svg class="earth-panel__swatch" width="22" height="14" aria-hidden="true">
            <defs>
              <pattern
                :id="`${uid}-${style.slug}`"
                width="6"
                height="6"
                patternUnits="userSpaceOnUse"
                :style="{ color: style.color }"
              >
                <path v-if="style.hatch === 'diagonal'" d="M -1 1 L 1 -1 M 0 6 L 6 0 M 5 7 L 7 5" class="hatch" />
                <path v-else-if="style.hatch === 'horizontal'" d="M 0 3 H 6" class="hatch" />
                <path v-else-if="style.hatch === 'vertical'" d="M 3 0 V 6" class="hatch" />
                <path v-else-if="style.hatch === 'cross'" d="M 0 0 L 6 6 M 6 0 L 0 6" class="hatch" />
                <circle v-else cx="3" cy="3" r="1" class="dot" />
              </pattern>
            </defs>
            <rect
              x="0.5"
              y="0.5"
              width="21"
              height="13"
              :fill="earthingDisplay === 'hatch' ? `url(#${uid}-${style.slug})` : 'currentColor'"
              :fill-opacity="earthingDisplay === 'hatch' ? 1 : 0.3"
              :style="{ color: style.color }"
              class="swatch"
            />
          </svg>
          <span class="earth-panel__system">{{ style.system }}</span>
          <span class="earth-panel__hatch">{{ earthingDisplay === "hatch" ? style.hatchLabel : "" }}</span>
          <span class="earth-panel__count" :aria-label="`${counts.get(style.system) ?? 0} elements on this sheet`">
            {{ counts.get(style.system) ?? 0 }}
          </span>
        </li>
      </ul>
      <p class="earth-panel__note">Default system (sources set to Default): {{ data.default }}</p>
      <h3 class="earth-panel__subtitle">Zones</h3>
      <ul class="earth-panel__zones" aria-label="Earthing zones">
        <li v-for="zone in data.zones" :key="zone.index">
          <button
            type="button"
            class="earth-panel__zone"
            :aria-label="zoneLabel(zone)"
            :aria-pressed="focus?.kind === 'zone' && focus.index === zone.index"
            @click="toggle({ kind: 'zone', index: zone.index })"
          >
            <span class="earth-panel__badge" :style="{ borderColor: earthingStyle(zone.system)?.color }">
              {{ zone.system ?? "None" }}
            </span>
            <span class="earth-panel__zone-text"> {{ zoneText(zone) }} · {{ zone.elements.length }} elements </span>
            <span v-if="zone.conflict" class="earth-panel__warn">Sources differ</span>
            <span v-else-if="zone.system === 'IT' && !zone.imd_provided" class="earth-panel__warn">No IMD</span>
          </button>
        </li>
      </ul>
      <h3 class="earth-panel__subtitle">Earth networks</h3>
      <p v-if="!shownNetworks.length" class="earth-panel__note">
        {{ networks?.networks.length ? "No earth network in this zone." : "This project has no earth networks." }}
      </p>
      <ul v-else class="earth-panel__zones" aria-label="Earth networks" data-testid="earth-network-list">
        <li v-for="network in shownNetworks" :key="network.uid">
          <button
            type="button"
            class="earth-panel__zone earth-panel__network"
            :aria-label="`Show ${network.name} alone, ${network.members.length} elements`"
            :aria-pressed="focus?.kind === 'network' && focus.uid === network.uid"
            @click="toggle({ kind: 'network', uid: network.uid })"
          >
            <span class="earth-panel__zone-text">{{ network.name }}</span>
            <span class="earth-panel__muted">
              {{ network.r_earth ? `${network.r_earth} Ω` : "ideal" }} · {{ network.members.length }}
            </span>
            <span
              v-if="eprOf(network.uid) !== null"
              class="earth-panel__epr"
              :class="{ 'earth-panel__epr--stale': networks?.epr?.stale }"
              :title="eprTitle"
              data-testid="earth-network-epr"
            >
              UE max {{ eprOf(network.uid) }} V{{ networks?.epr?.stale ? " (out of date)" : "" }}
            </span>
          </button>
        </li>
      </ul>
      <p class="earth-panel__note">
        Badges: <b>RB</b> system earth (neutral) · <b>RE</b> substation earth · <b>RA</b> installation earth, then the
        network
      </p>
      <p v-if="hasOpenEnds && focus?.kind !== 'network'" class="earth-panel__note">
        <span class="earth-panel__open" aria-hidden="true">⊗</span> return conductor open at this end
      </p>
      <button type="button" class="earth-panel__all" @click="emit('edit')">Edit earth networks…</button>
      <template v-if="invalid.length">
        <h3 class="earth-panel__subtitle">Overrides not allowed</h3>
        <ul class="earth-panel__zones">
          <li v-for="item in invalid" :key="item.uid">
            <button type="button" class="earth-panel__zone" @click="emit('select', [item.uid])">
              <span class="earth-panel__warn"
                >{{ item.ref }}: {{ item.system }} below {{ item.parent ?? "no system" }}</span
              >
            </button>
          </li>
        </ul>
      </template>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useId } from "vue";
import {
  EARTHING_STYLES,
  earthingCounts,
  earthingDisplay,
  earthingStyle,
  focusZoneElements,
  type EarthingDisplay,
  type EarthingFocus,
} from "../earthing";
import type { EarthingData, EarthingZone, EarthNetworkOverlay } from "../services/types";

const props = defineProps<{
  data: EarthingData;
  /** Earth networks of the project (ADR 0047). */
  networks: EarthNetworkOverlay | null;
  /** Zone or network shown alone; null shows all zones. */
  focus: EarthingFocus | null;
  /** Element uids of the shown sheet (legend counts). */
  sheetIds: string[];
}>();
const emit = defineEmits<{ select: [uids: string[]]; focus: [focus: EarthingFocus | null]; edit: [] }>();
const hasOpenEnds = computed(() => Object.keys(props.networks?.open_ends ?? {}).length > 0);

/** Networks listed: all of them, or those with a member in the zone shown alone. */
const shownNetworks = computed(() => {
  const all = props.networks?.networks ?? [];
  const scope = focusZoneElements(props.data, props.focus);
  return scope ? all.filter((network) => network.members.some((uid) => scope.has(uid))) : all;
});

/** Worst earth potential rise of a network from the last analysis (V, rounded), or null without one. */
function eprOf(network: string): number | null {
  const value = props.networks?.epr?.values[network];
  return value === undefined ? null : Math.round(value);
}
const eprTitle = computed(() =>
  props.networks?.epr?.stale
    ? "Highest earth potential rise of this network for an earth fault, from the last analysis; the project has changed since."
    : "Highest earth potential rise of this network for an earth fault, from the last analysis.",
);

/** A row shows its zone or network alone; clicked again, everything comes back. */
function toggle(item: EarthingFocus) {
  const same =
    props.focus?.kind === item.kind &&
    (item.kind === "zone"
      ? props.focus.kind === "zone" && props.focus.index === item.index
      : props.focus.kind === "network" && props.focus.uid === item.uid);
  emit("focus", same ? null : item);
}

/** Escape shows all zones again (it also clears a selection or a tool elsewhere). */
function escape(event: KeyboardEvent) {
  if (event.key === "Escape" && props.focus) emit("focus", null);
}
onMounted(() => document.addEventListener("keydown", escape));
onBeforeUnmount(() => document.removeEventListener("keydown", escape));

const uid = `earth-legend-${useId()}`;
const open = ref(true);
const counts = computed(() => earthingCounts(props.data, new Set(props.sheetIds)));
const invalid = computed(() => props.data.overrides.filter((item) => !item.valid));

const DISPLAYS: { value: EarthingDisplay; label: string }[] = [
  { value: "fill", label: "Colour fill" },
  { value: "hatch", label: "Hatch" },
];

/** `from T1` for a zone, `from B2 (TN-C-S below TN-C)` for a busbar override. */
function zoneText(zone: EarthingZone): string {
  if (zone.override) return `from ${zone.origin_ref} (override below ${zone.parent ?? "no system"})`;
  return `from ${zone.source_refs.join(", ")}`;
}

function zoneLabel(zone: EarthingZone): string {
  const warnings = zone.conflict
    ? ", sources have different earthing systems"
    : zone.system === "IT" && !zone.imd_provided
      ? ", no insulation monitoring device"
      : "";
  return `Select zone ${zone.system ?? "without system"} ${zoneText(zone)}, ${zone.elements.length} elements${warnings}`;
}
</script>

<style scoped>
.earth-panel {
  box-sizing: border-box;
  width: 300px;
  padding: var(--eui-space-2) var(--eui-space-3);
  background: var(--eui-raised);
  color: inherit;
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  box-shadow: var(--eui-shadow);
  font-size: var(--eui-font-size-small);
}
.earth-panel__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.earth-panel__title {
  flex: 1;
  margin: 0;
  font-size: var(--eui-font-size);
  font-weight: 600;
}
.earth-panel__subtitle {
  margin: var(--eui-space-2) 0 var(--eui-space-1);
  font-size: var(--eui-font-size-small);
  font-weight: 600;
}
.earth-panel__toggle {
  min-width: 24px;
  min-height: 24px;
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: transparent;
  color: inherit;
  cursor: pointer;
}
.earth-panel__display {
  display: flex;
  gap: var(--eui-space-1);
  margin-top: var(--eui-space-1);
}
.earth-panel__mode {
  flex: 1;
  min-height: 24px;
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: transparent;
  color: inherit;
  font: inherit;
  cursor: pointer;
}
.earth-panel__mode[aria-pressed="true"] {
  background: var(--eui-accent-soft);
  font-weight: 600;
}
.earth-panel__mode:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.earth-panel__legend,
.earth-panel__zones {
  list-style: none;
  margin: var(--eui-space-1) 0 0;
  padding: 0;
}
.earth-panel__item {
  display: grid;
  grid-template-columns: 26px 52px 1fr auto;
  align-items: center;
  gap: var(--eui-space-1);
  min-height: 20px;
}
.earth-panel__hatch {
  color: var(--eui-icon);
}
.earth-panel__note {
  margin: var(--eui-space-2) 0 0;
  color: var(--eui-icon);
}
.earth-panel__zone {
  display: grid;
  grid-template-columns: auto 1fr;
  align-items: start;
  column-gap: var(--eui-space-2);
  row-gap: 2px;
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
.earth-panel__all {
  width: 100%;
  min-height: 24px;
  margin-top: var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: transparent;
  color: inherit;
  font: inherit;
  cursor: pointer;
}
.earth-panel__show {
  min-height: 24px;
  margin-right: var(--eui-space-1);
  padding: 0 var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: transparent;
  color: inherit;
  font: inherit;
  cursor: pointer;
}
.earth-panel__show:hover {
  background: var(--eui-hover);
}
.earth-panel__show:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.earth-panel__all--hidden {
  visibility: hidden;
}
.earth-panel__all:hover {
  background: var(--eui-hover);
}
.earth-panel__all:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.earth-panel__zone[aria-pressed="true"] {
  background: var(--eui-accent-soft);
}
.earth-panel__network {
  grid-template-columns: 1fr auto;
}
.earth-panel__muted {
  color: var(--eui-icon);
  white-space: nowrap;
}
/* Worst earth potential rise: a second line of the network row */
.earth-panel__epr {
  grid-column: 1 / -1;
  font-variant-numeric: tabular-nums;
}
.earth-panel__epr--stale {
  color: var(--eui-icon);
  font-style: italic;
}
.earth-panel__open {
  color: var(--eui-schematic-warning);
}
.earth-panel__badge ~ .earth-panel__warn {
  grid-column: 2;
}
.earth-panel__zones .earth-panel__zone:not(:has(.earth-panel__badge)):not(.earth-panel__network) {
  display: block;
}
.earth-panel__zone-text {
  min-width: 0;
  overflow-wrap: anywhere;
}
.earth-panel__zone:hover {
  background: var(--eui-hover);
}
.earth-panel__zone:focus-visible,
.earth-panel__toggle:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.earth-panel__badge {
  min-width: 52px;
  text-align: center;
  padding: 0 var(--eui-space-1);
  border: 2px solid;
  border-radius: var(--eui-radius);
  font-weight: 600;
}
.earth-panel__warn {
  color: var(--eui-danger);
  font-weight: 600;
}
.swatch {
  stroke: currentColor;
}
.hatch {
  stroke: currentColor;
  stroke-width: 1;
}
.dot {
  fill: currentColor;
}
</style>

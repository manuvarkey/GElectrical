<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Results panel over the plan and the 3D view, as the results panel of the
     schematic. In this order: what needs attention, the earth networks, the
     voltage shown, the colours of the current density (3D view), and the
     checks against the limits. Results of one electrode or outline are on the
     Results tab of the inspector. -->
<template>
  <DrawingPanel title="Results" movable class="design-results" data-testid="map-panel">
    <template #actions>
      <span
        v-if="result"
        class="dr-help"
        tabindex="0"
        role="img"
        aria-label="About the calculation"
        data-tooltip-heading="About the calculation"
        :data-tooltip="about"
      >
        <EuiIcon name="help" :size="16" />
      </span>
      <button type="button" class="drawing-panel__button" aria-label="Close Results" @click="design.closeResults()">
        <EuiIcon name="close" :size="12" />
      </button>
    </template>
    <div class="dr-body">
      <!-- What needs attention before the values can be trusted -->
      <p v-if="!result" role="note">Not calculated yet. Draw the electrodes, then choose Calculate.</p>
      <p v-else-if="!result.current" class="dr-warning" role="note">
        The layout has changed. Run the calculation again.
      </p>
      <p v-if="result && !result.check_ok" class="dr-warning" role="note">
        The result still depends on the element size. Use a smaller element size.
      </p>
      <p v-for="item in layout.warnings" :key="item.text" class="dr-warning" role="note">
        {{ item.text }}
        <button type="button" class="dr-link" @click="design.selection = item.uids">Select</button>
      </p>

      <NetworkTable v-if="result" :layout="layout" :result="result" />
      <VoltageSection :design="design" :layout="layout" :picture="picture" />
      <DensitySection
        v-if="result?.current && design.space && design.showDensity"
        :design="design"
        :layout="layout"
        :bands="densityBands"
      />
      <ChecksSection :design="design" :layout="layout" />
    </div>
  </DrawingPanel>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import DrawingPanel from "../components/DrawingPanel.vue";
import type { ColoredBand, MapPicture } from "./mapPicture";
import { short } from "./plan";
import ChecksSection from "./results/ChecksSection.vue";
import DensitySection from "./results/DensitySection.vue";
import NetworkTable from "./results/NetworkTable.vue";
import VoltageSection from "./results/VoltageSection.vue";
import type { LayoutDetail } from "./types";
import type { EarthingDesign } from "./useEarthingDesign";

const props = defineProps<{
  design: EarthingDesign;
  layout: LayoutDetail;
  picture: MapPicture | null;
  /** Colours of the current density of the elements; null without them. */
  densityBands: ColoredBand[] | null;
}>();
const result = computed(() => props.layout.result);

const about = computed(() => {
  const item = result.value;
  if (!item) return "";
  const lines = [`Uniform soil of ${short(props.layout.rho)} Ω·m, ${item.elements} elements.`];
  if (item.check !== null)
    lines.push(`With elements of twice the size the resistances differ by up to ${short(100 * item.check, 2)} %.`);
  if (item.networks.length > 1)
    lines.push(
      "The network analysis uses the earth resistances and the transfer resistances, so its voltages agree with these.",
    );
  return lines.join("\n");
});
</script>

<!-- Shared by the sections of the panel (./results/), so not scoped: every rule starts at the panel -->
<style>
.design-results .dr-body,
.design-results .dr-section {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
}
.design-results .dr-section {
  padding-top: var(--eui-space-2);
  border-top: 1px solid var(--eui-border);
}
.design-results .dr-body p,
.design-results .dr-section h3 {
  margin: 0;
}
.design-results .dr-heading {
  line-height: normal;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
  font-weight: 600;
}
.design-results .dr-caption {
  color: var(--eui-text-muted);
}
.design-results .dr-warning {
  color: var(--eui-warning);
}
.design-results .dr-link {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--eui-accent);
  font: inherit;
  text-decoration: underline;
  cursor: pointer;
}
.design-results .dr-options {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.design-results .dr-help {
  display: inline-flex;
  padding: 3px;
  border-radius: var(--eui-radius);
  color: var(--eui-icon);
}
.design-results .dr-help:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
</style>

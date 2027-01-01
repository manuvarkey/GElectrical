<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Colours and steps of the current density of the pieces of the
     electrodes, while they are shown in the 3D view. -->
<template>
  <section class="dr-section" aria-label="Current density">
    <p v-if="!design.mesh" role="note">The elements are not in memory. Run the calculation again.</p>
    <p v-else-if="!bands" role="note">Enter the earth currents of the layout to see the current density.</p>
    <template v-else>
      <p class="dr-caption" :data-tooltip="tooltip">Current density of each piece (A/m²)</p>
      <BandLegend :bands="bands" unit="A/m²" label="Colours of the current density" />
      <div class="dr-options">
        <StepsInput
          :design="design"
          :layout="layout"
          code="density_steps"
          test-id="density-steps"
          tooltip="Largest number of colours of the current density."
        />
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed } from "vue";
import BandLegend from "../BandLegend.vue";
import type { ColoredBand } from "../mapPicture";
import type { LayoutDetail } from "../types";
import type { EarthingDesign } from "../useEarthingDesign";
import StepsInput from "./StepsInput.vue";

const props = defineProps<{ design: EarthingDesign; layout: LayoutDetail; bands: ColoredBand[] | null }>();

const DENSITY =
  "Current into the soil divided by the surface of the piece. Thin strips and rods are drawn wider than they are.\nRed: above the limit, which is for the average of an electrode. A few pieces near its ends and edges may be above it.";
const tooltip = computed(() => {
  const text = props.layout.electrodes.some((item) => item.shape.backfill)
    ? `${DENSITY}\nWith backfill the pieces are those of its edge, where the soil starts. The checks also cover the metal inside.`
    : DENSITY;
  return props.layout.soil.layer_depth === null
    ? text
    : `${text}\nWith two soil layers, red starts at the lower limit of the layers that the electrodes reach.`;
});
</script>

<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- The voltage shown over the drawing: which one, for which earth currents,
     its highest value against the limit, its colours and steps. -->
<template>
  <section class="dr-section" aria-label="Voltage">
    <select
      class="eui-input eui-input--block"
      aria-label="Voltage shown"
      data-testid="results-voltage"
      :value="design.mapKind ?? ''"
      @change="design.showMap((($event.target as HTMLSelectElement).value || null) as MapKind | null)"
    >
      <option value="">No voltage shown</option>
      <option v-for="item in design.types?.maps ?? []" :key="item.kind" :value="item.kind">{{ item.name }}</option>
    </select>
    <CurrentSource :design="design" :layout="layout" />
    <template v-if="design.mapKind">
      <p v-if="design.mapNotice" class="dr-warning" role="note">{{ design.mapNotice }}</p>
      <template v-else-if="map">
        <EuiVerdict
          v-if="map.max !== null"
          :status="map.within_limit === null ? 'info' : map.within_limit ? 'pass' : 'fail'"
          :data-tooltip="limitText"
        >
          Highest <strong>{{ short(map.max, 4) }} V</strong>
          <template v-if="map.limit !== null"
            >, {{ map.within_limit ? "within" : "above" }} the limit of {{ short(map.limit) }} V</template
          >
          <template v-else-if="map.kind !== 'potential'">, no limit</template>
        </EuiVerdict>
        <p v-else role="note">No place to check is inside the area of the calculation.</p>
        <p v-if="map.kind === 'touch' && map.limit === null" class="dr-warning" role="note">
          {{ layout.limits.note }}
        </p>
        <p v-if="map.everywhere" class="eui-hint" :data-tooltip="EVERYWHERE">
          Touch voltage of {{ networkName }} everywhere
        </p>
        <BandLegend v-if="picture" :bands="picture.bands" unit="V" label="Colours" />
        <div class="dr-options">
          <StepsInput
            :design="design"
            :layout="layout"
            code="map_steps"
            test-id="map-steps"
            tooltip="Largest number of colours and contour lines. The report uses the same number."
          />
          <label class="eui-check"><input v-model="design.lines" type="checkbox" /> Contour lines</label>
        </div>
      </template>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { EuiVerdict } from "@kavilgroup/engineering-ui/controls";
import BandLegend from "../BandLegend.vue";
import CurrentSource from "../CurrentSource.vue";
import type { MapPicture } from "../mapPicture";
import { short } from "../plan";
import type { LayoutDetail, MapKind } from "../types";
import type { EarthingDesign } from "../useEarthingDesign";
import StepsInput from "./StepsInput.vue";

const props = defineProps<{ design: EarthingDesign; layout: LayoutDetail; picture: MapPicture | null }>();
const map = computed(() => props.design.map);

const EVERYWHERE =
  "No outline is connected to an earth network. To check only where metal can be touched, choose what each outline is connected to.";

const networkName = computed(() => props.layout.networks.find((item) => item.uid === props.design.network)?.name ?? "");

const limitText = computed(() => {
  const place = map.value?.at ? `At X ${map.value.at[0].toFixed(1)} m, Y ${map.value.at[1].toFixed(1)} m. ` : "";
  if (map.value?.kind === "potential") return place;
  const { duration, limits, values } = props.layout;
  return map.value?.limit === null
    ? `${place}${limits.note}`
    : `${place}Limit of ${values.limit} for this fault duration: ${duration.text}.\n${duration.basis}`;
});
</script>

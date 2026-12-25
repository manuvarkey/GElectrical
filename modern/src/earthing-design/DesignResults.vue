<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Results panel over the plan and the 3D view, as the results panel of the
     schematic: the voltage shown with its highest value, limit and colours,
     and the earth networks. Results of one electrode or outline are on the
     Results tab of the inspector. -->
<template>
  <DrawingPanel title="Results" movable data-testid="map-panel">
    <template #actions>
      <span
        v-if="result"
        class="results__help"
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
    <p v-if="!result" role="note">Not calculated yet. Draw the electrodes, then choose Calculate.</p>
    <p v-else-if="!result.current" class="results__warning" role="note">
      The layout has changed. Run the calculation again.
    </p>
    <p v-if="result && !result.check_ok" class="results__warning" role="note">
      The result still depends on the element size. Use a smaller element size.
    </p>
    <p v-for="item in layout.warnings" :key="item.text" class="results__warning" role="note">
      {{ item.text }}
      <button type="button" class="results__link" @click="design.selection = item.uids">Select</button>
    </p>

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
      <p v-if="design.mapNotice" class="results__warning" role="note">{{ design.mapNotice }}</p>
      <template v-else-if="map">
        <p
          v-if="map.max !== null"
          class="results__verdict"
          :data-ok="map.within_limit ?? undefined"
          :data-tooltip="limitText"
        >
          <EuiIcon v-if="map.within_limit !== null" :name="map.within_limit ? 'success' : 'error'" :size="16" />
          <span>
            Highest <strong>{{ short(map.max, 4) }} V</strong>
            <template v-if="map.limit !== null"
              >, {{ map.within_limit ? "within" : "above" }} the limit of {{ short(map.limit) }} V</template
            >
            <template v-else-if="map.kind !== 'potential'">, no limit</template>
          </span>
        </p>
        <p v-else role="note">No place to check is inside the area of the calculation.</p>
        <p v-if="map.kind === 'touch' && map.limit === null" class="results__warning" role="note">
          {{ layout.limits.note }}
        </p>
        <p v-if="map.everywhere" class="eui-hint" :data-tooltip="EVERYWHERE">
          Touch voltage of {{ networkName }} everywhere
        </p>
        <BandLegend v-if="picture" :bands="picture.bands" unit="V" label="Colours" />
        <div class="results__options">
          <label data-tooltip="Largest number of colours and contour lines. The report uses the same number.">
            Steps
            <input
              class="eui-input"
              type="number"
              min="2"
              max="30"
              data-testid="map-steps"
              :value="layout.values.map_steps"
              :disabled="!design.editable"
              @change="onSteps"
            />
          </label>
          <label class="eui-check"><input v-model="design.lines" type="checkbox" /> Contour lines</label>
        </div>
      </template>
    </template>

    <table v-if="result" class="eui-table results__table" data-testid="design-resistances">
      <thead>
        <tr>
          <th scope="col">Network</th>
          <th scope="col" class="eui-numeric" data-tooltip="Resistance of the earth network to remote earth.">
            RE (Ω)
          </th>
          <th
            scope="col"
            class="eui-numeric"
            data-tooltip="Current from the earth network into the soil. A negative value flows back into it."
          >
            IE (A)
          </th>
          <th
            scope="col"
            class="eui-numeric"
            data-tooltip="Size of the voltage of the earth network to remote earth with these earth currents, without a sign."
          >
            UE (V)
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(uid, index) in result.networks" :key="uid">
          <th scope="row">
            <span class="results__dot" :style="{ background: networkColor(layout, uid) }" />{{ name(uid) }}
          </th>
          <td class="eui-numeric">{{ short(result.r[index]![index]) }}</td>
          <td class="eui-numeric">{{ short(layout.currents[uid] ?? 0) }}</td>
          <td class="eui-numeric">{{ short(result.voltages?.[uid]) }}</td>
        </tr>
      </tbody>
    </table>
    <template v-if="density">
      <p class="results__verdict" :data-ok="density.ok ?? undefined" :data-tooltip="densityText" data-testid="density">
        <EuiIcon v-if="density.ok !== null" :name="density.ok ? 'success' : 'error'" :size="16" />
        <span>
          Current density <strong>{{ short(density.value) }} A/m²</strong> ({{ electrodeName }}){{
            density.limit === null
              ? ", no limit"
              : `, ${density.ok ? "within" : "above"} the limit of ${short(density.limit)} A/m²`
          }}
          <button
            v-if="density.over.length"
            type="button"
            class="results__link"
            @click="design.selection = density.over"
          >
            Select {{ density.over.length }}
          </button>
        </span>
      </p>
      <p v-if="density.limit === null" class="results__warning" role="note">{{ density.note }}</p>
      <p v-if="worse" class="results__warning" role="note">
        The current density is worse for the fault at {{ worse.name }}: {{ short(worse.density!.value) }} A/m²{{
          worse.density!.limit === null ? ", no limit" : `, limit ${short(worse.density!.limit)} A/m²`
        }}.
      </p>
    </template>
  </DrawingPanel>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import DrawingPanel from "../components/DrawingPanel.vue";
import BandLegend from "./BandLegend.vue";
import CurrentSource from "./CurrentSource.vue";
import type { MapPicture } from "./mapPicture";
import { networkColor, short } from "./plan";
import type { LayoutDetail, MapKind } from "./types";
import type { EarthingDesign } from "./useEarthingDesign";

const props = defineProps<{ design: EarthingDesign; layout: LayoutDetail; picture: MapPicture | null }>();
const result = computed(() => props.layout.result);
const map = computed(() => props.design.map);

const EVERYWHERE =
  "No outline is connected to an earth network. To check only where metal can be touched, choose what each outline is connected to.";

function name(uid: string | null): string {
  return props.layout.networks.find((item) => item.uid === uid)?.name ?? "";
}
const networkName = computed(() => name(props.design.network));

const limitText = computed(() => {
  const place = map.value?.at ? `At X ${map.value.at[0].toFixed(1)} m, Y ${map.value.at[1].toFixed(1)} m. ` : "";
  if (map.value?.kind === "potential") return place;
  const { duration, limits, values } = props.layout;
  return map.value?.limit === null
    ? `${place}${limits.note}`
    : `${place}Limit of ${values.limit} for this fault duration: ${duration.text}.\n${duration.basis}`;
});

/** Highest average current density of an electrode. */
const density = computed(() => (result.value?.current ? result.value.density : null));
const electrodeName = computed(
  () => props.layout.electrodes.find((item) => item.uid === density.value?.electrode)?.title ?? "",
);
const densityText = computed(() => {
  const limit = density.value?.limit;
  return [
    "Highest current of an electrode divided by its surface in the soil.",
    limit
      ? `Limit of ${density.value!.standard} for this soil and fault duration. Above it the soil dries out during the fault, and the resistance rises.`
      : "",
  ]
    .filter(Boolean)
    .join("\n");
});
/** Another fault of the analysis with a worse current density than the chosen one, above the limit. */
const worse = computed(() => {
  const list = props.design.faults;
  return list?.faults.find((item) => item.node === list.worse_density) ?? null;
});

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

function onSteps(event: Event) {
  const input = event.target as HTMLInputElement;
  const value = input.valueAsNumber;
  if (Number.isInteger(value) && value >= 2 && value <= 30) void props.design.setLayoutValue("map_steps", value);
  else input.value = String(props.layout.values.map_steps);
}
</script>

<style scoped>
p {
  margin: var(--eui-space-2) 0 0;
}
select,
.source {
  margin-top: var(--eui-space-2);
}
.results__help {
  display: inline-flex;
  padding: 3px;
  border-radius: var(--eui-radius);
  color: var(--eui-icon);
}
.results__help:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.results__warning {
  color: var(--eui-warning);
}
.results__link {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--eui-accent);
  font: inherit;
  text-decoration: underline;
  cursor: pointer;
}
.results__verdict {
  display: flex;
  align-items: flex-start;
  gap: var(--eui-space-1);
}
.results__verdict[data-ok="true"] {
  color: var(--eui-success);
}
.results__verdict[data-ok="false"] {
  color: var(--eui-danger);
}
.results__options {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: var(--eui-space-2);
}
.results__options input[type="number"] {
  width: 56px;
  margin-left: var(--eui-space-1);
}
.results__table {
  width: 100%;
  margin-top: var(--eui-space-2);
  font-variant-numeric: tabular-nums;
}
.results__table th[scope="row"] {
  font-weight: 400;
  text-align: left;
}
.results__dot {
  display: inline-block;
  width: 10px;
  height: 10px;
  margin-right: var(--eui-space-1);
  border-radius: 50%;
}
</style>

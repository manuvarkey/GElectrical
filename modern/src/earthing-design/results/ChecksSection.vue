<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Checks of a calculated layout against the limits: the touch voltage of
     the outlines and the current density of the electrodes. -->
<template>
  <section v-if="outlineCheck || density" class="dr-section" aria-label="Checks">
    <h3 class="dr-heading">Checks</h3>
    <EuiVerdict v-if="outlineCheck" :status="outlineCheck.status" :data-tooltip="OUTLINES" data-testid="outlines-check">
      {{ outlineCheck.text }}
      <template v-if="overTouch.length" #actions>
        <button type="button" class="dr-link" @click="design.selection = overTouch">Select</button>
      </template>
    </EuiVerdict>
    <template v-if="density">
      <EuiVerdict
        :status="density.ok === null ? 'info' : density.ok ? 'pass' : 'fail'"
        :data-tooltip="densityText"
        data-testid="density"
      >
        Current density <strong>{{ short(density.value) }} A/m²</strong> ({{ place }}){{
          density.limit === null
            ? ", no limit"
            : `, ${density.ok ? "within" : "above"} the limit of ${short(density.limit)} A/m²`
        }}
        <template v-if="density.over.length" #actions>
          <button type="button" class="dr-link" @click="design.selection = density.over">
            Select {{ density.over.length }}
          </button>
        </template>
      </EuiVerdict>
      <p v-if="density.limit === null" class="dr-warning" role="note">{{ density.note }}</p>
      <EuiVerdict v-if="worse" status="warning">
        The current density is worse for the fault at {{ worse.name }}: {{ short(worse.density!.value) }} A/m²{{
          worse.density!.limit === null ? ", no limit" : `, limit ${short(worse.density!.limit)} A/m²`
        }}.
      </EuiVerdict>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { EuiVerdict, type EuiVerdictStatus } from "@kavilgroup/engineering-ui/controls";
import { short } from "../plan";
import type { LayoutDetail } from "../types";
import type { EarthingDesign } from "../useEarthingDesign";

const props = defineProps<{ design: EarthingDesign; layout: LayoutDetail }>();

const OUTLINES = "Highest voltage between metal and the ground within reach of it.";

/** Highest average current density of an electrode. */
const density = computed(() => (props.layout.result?.current ? props.layout.result.density : null));
const electrodeName = computed(
  () => props.layout.electrodes.find((item) => item.uid === density.value?.electrode)?.title ?? "",
);
const layered = computed(() => props.layout.soil.layer_depth !== null);
/** The worst electrode; with two soil layers also in which one. */
const place = computed(() =>
  layered.value
    ? `${electrodeName.value}, ${density.value!.layers[density.value!.electrode]} layer`
    : electrodeName.value,
);
const densityText = computed(() => {
  const limit = density.value?.limit;
  return [
    layered.value
      ? "For the electrode part that is worst against its limit: its current divided by its surface in the soil."
      : "Highest current of an electrode divided by its surface in the soil.",
    limit
      ? `Limit of ${density.value!.standard} for this soil${layered.value ? " layer" : ""} and fault duration. Above it the soil dries out during the fault, and the resistance rises.`
      : "",
    limit && layered.value
      ? "The part in each layer is checked against the limit there. The standards state the limit for a whole electrode, so this is the stricter reading."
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

/** Outlines whose touch voltage is above the limit. */
const overTouch = computed(() =>
  Object.entries(props.design.outlineResults?.outlines ?? {})
    .filter(([, item]) => item.ok === false)
    .map(([uid]) => uid),
);
/** The touch voltage of the outlines that are checked, against the limit. */
const outlineCheck = computed((): { status: EuiVerdictStatus; text: string } | null => {
  const found = props.design.outlineResults;
  const items = Object.values(found?.outlines ?? {});
  if (!props.layout.result?.current || !found || !items.length) return null;
  const highest = short(Math.max(...items.map((item) => item.value)), 4);
  const count = items.length === 1 ? "one outline" : `${items.length} outlines`;
  if (found.limit === null) return { status: "info", text: `Touch voltage up to ${highest} V (${count}), no limit` };
  const over = overTouch.value.length;
  return over
    ? {
        status: "fail",
        text: `Touch voltage of ${over === 1 ? "one outline" : `${over} outlines`} above the limit of ${short(found.limit)} V`,
      }
    : {
        status: "pass",
        text: `Touch voltage up to ${highest} V (${count}), within the limit of ${short(found.limit)} V`,
      };
});
</script>

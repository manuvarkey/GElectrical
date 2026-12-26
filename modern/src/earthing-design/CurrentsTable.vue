<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Earth currents of a layout: typed by the user, or those of one earth
     fault of the last analysis. -->
<template>
  <div class="currents" data-testid="earth-currents">
    <CurrentSource :design="design" :layout="layout" below />
    <!-- Values as fields: typed currents can be changed, those of a fault and the fault data are read-only -->
    <EuiPropertyInspector
      v-if="layout.networks.length"
      :fields="fields"
      :values="values"
      :readonly="!design.editable"
      label="Earth currents"
      @change="onChange"
    />
    <p v-else class="eui-hint">No earth network in this layout</p>
    <p class="eui-hint" data-testid="fault-duration">{{ layout.duration.basis }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import type { EuiFieldChange, EuiFieldSchema } from "@kavilgroup/engineering-ui";
import { EuiPropertyInspector } from "@kavilgroup/engineering-ui/inspectors";
import CurrentSource from "./CurrentSource.vue";
import type { FieldValues, LayoutDetail } from "./types";
import type { EarthingDesign } from "./useEarthingDesign";

const props = defineProps<{ design: EarthingDesign; layout: LayoutDetail }>();

/** Field code of the current of an earth network. */
const CURRENT = "current:";

const fields = computed((): EuiFieldSchema[] => {
  const { networks, fault } = props.layout;
  const items: EuiFieldSchema[] = networks.map((item) => ({
    code: `${CURRENT}${item.uid}`,
    type: "float",
    caption: item.name,
    unit: "A",
    decimal: 1,
    editable: !fault,
    tooltip: fault
      ? "Current from this earth network into the soil for the chosen fault. A negative value flows back into it."
      : "Current from this earth network into the soil. A negative value flows back into it.",
  }));
  if (fault)
    items.push({
      code: "fault_current",
      type: "float",
      caption: "Earth fault current",
      unit: "kA",
      decimal: 3,
      editable: false,
      tooltip: `Earth fault current at ${fault.name}, from the network analysis.`,
    });
  items.push({
    code: "fault_duration",
    type: "str",
    caption: "Fault duration for the limits",
    editable: false,
    tooltip: "Time until the earth fault is cleared. The permissible touch and step voltage depend on it.",
  });
  return items;
});

const values = computed((): FieldValues => {
  const { networks, currents, fault, duration } = props.layout;
  const result: FieldValues = Object.fromEntries(
    networks.map((item) => [`${CURRENT}${item.uid}`, currents[item.uid] ?? 0]),
  );
  if (fault) result.fault_current = fault.i_k1_ka;
  result.fault_duration = duration.text;
  return result;
});

function onChange(change: EuiFieldChange) {
  if (!change.code.startsWith(CURRENT) || typeof change.number !== "number") return;
  void props.design.setCurrent(change.code.slice(CURRENT.length), change.number);
}
</script>

<style scoped>
.currents p {
  margin: var(--eui-space-2) 0 0;
}
</style>

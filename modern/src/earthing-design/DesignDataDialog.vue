<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Design data of an earthing layout: soil, calculation, limits and earth
     currents. Each value is stored when it is entered (one undo entry each),
     as in the inspector. -->
<template>
  <EuiDialog v-model="design.dataOpen" title="Design data" :width="520">
    <div v-if="design.layout" class="data" data-testid="design-data">
      <EuiPropertyInspector
        :fields="design.layout.field_schema"
        :values="design.layout.values"
        :errors="design.errors"
        class="data__fields"
        :label="`Design data of ${design.layout.name}`"
        edit-label="Soil measurements…"
        @change="design.setLayoutField"
        @edit="design.measurementsOpen = true"
      />
      <h3 class="data__heading">Earth currents</h3>
      <CurrentsTable :design="design" :layout="design.layout" />
    </div>
    <template #actions>
      <QBtn unelevated no-caps color="primary" label="Close" @click="design.dataOpen = false" />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { QBtn } from "quasar";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiPropertyInspector } from "@kavilgroup/engineering-ui/inspectors";
import CurrentsTable from "./CurrentsTable.vue";
import type { EarthingDesign } from "./useEarthingDesign";

defineProps<{ design: EarthingDesign }>();
</script>

<style scoped>
.data {
  max-height: 65vh;
  overflow: auto;
}
/* The section through the soil is larger in the inspector; here the fields need the room */
.data__fields :deep(.eui-drawing) {
  max-height: 140px;
}
.data__heading {
  margin: var(--eui-space-4) 0 var(--eui-space-2);
  font-size: var(--eui-font-size);
  font-weight: 600;
  line-height: var(--eui-line-height);
}
</style>

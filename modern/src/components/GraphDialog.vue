<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Larger view of a field or result graph (legacy field view "Display
     graph"): the full chart with zoom, legend and title. Read only. -->
<template>
  <EuiDialog
    :model-value="!!graph"
    :title="graph?.label ?? 'Graph'"
    :width="1000"
    modeless
    @update:model-value="(open) => !open && emit('close')"
  >
    <div class="graph-dialog" data-testid="graph-dialog">
      <GraphChart v-if="graph" :graph="graph" />
    </div>
    <template #actions>
      <QBtn flat no-caps label="Close" @click="emit('close')" />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { QBtn } from "quasar";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import GraphChart from "./GraphChart.vue";
import type { GraphView } from "../charts";

defineProps<{ graph: GraphView | null }>();
const emit = defineEmits<{ close: [] }>();
</script>

<style scoped>
.graph-dialog {
  height: min(70vh, 640px);
}
</style>

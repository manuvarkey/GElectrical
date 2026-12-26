<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Voltages along a line drawn on the plan, in a dialog that can be resized:
     surface potential, touch and step voltage from A to B with the limits and
     the places of the electrodes and outlines. The line can be kept in the
     layout under a name, so that the report prints it too. -->
<template>
  <EuiDialog
    :model-value="!!design.profileLine"
    :title="title"
    :width="720"
    :height="520"
    resizable
    modeless
    close-label="Close"
    @update:model-value="(open) => !open && design.closeProfile()"
  >
    <div class="profile" data-testid="profile-dialog">
      <p class="profile__place">A ({{ place(line?.[0]) }}) to B ({{ place(line?.[1]) }}), {{ short(length) }} m</p>
      <p v-if="design.profileNotice" class="profile__notice" role="note">{{ design.profileNotice }}</p>
      <template v-else-if="chart">
        <div class="profile__chart">
          <EuiSeriesChart
            :series="chart.series"
            :marks="chart.marks"
            :spans="chart.spans"
            :symbols="false"
            :x="{ label: 'Distance from A', unit: 'm', range: [0, chart.length] }"
            :y="{ label: 'Voltage', unit: 'V', range: [0, chart.top] }"
            :title="title"
            :show-title="false"
            label="Voltages along the line"
            :exportable="!!exportPdf"
            export-label="Export PDF"
            @export="onExport"
          />
        </div>
        <p class="eui-hint" :data-tooltip="TOUCH">
          Touch voltage of {{ networkName }} at every point. Lines: electrodes and fences; shaded: buildings, equipment
          and areas.
        </p>
        <p v-if="design.profile?.limits.note" class="eui-hint">{{ design.profile.limits.note }}</p>
      </template>
    </div>
    <template #actions>
      <!-- A drawn line can be kept under a name; a kept one can be removed -->
      <template v-if="saved">
        <QBtn
          class="eui-compact"
          flat
          no-caps
          color="negative"
          label="Remove line"
          data-testid="profile-remove"
          :disable="!design.editable"
          @click="remove"
        />
      </template>
      <template v-else>
        <input
          v-model="name"
          class="eui-input profile__name"
          aria-label="Name of the line"
          placeholder="Name of the line"
          :disabled="!design.editable"
          @keydown.enter="save"
        />
        <QBtn
          class="eui-compact"
          flat
          no-caps
          color="primary"
          label="Keep for the report"
          data-testid="profile-save"
          :disable="!design.editable"
          @click="save"
        />
      </template>
      <QBtn class="eui-compact" unelevated no-caps color="primary" label="Close" @click="design.closeProfile()" />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { QBtn } from "quasar";
import { EuiSeriesChart } from "@kavilgroup/engineering-ui/charts";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { chartFileName, useChartExport } from "../chartExport";
import { short } from "./plan";
import { profileChart } from "./profile";
import type { PlanPoint } from "./types";
import type { EarthingDesign } from "./useEarthingDesign";

const props = defineProps<{ design: EarthingDesign }>();

const TOUCH =
  "Voltage between metal of the earth network with the highest voltage and the ground at each point. It is a touch voltage only where such metal can be reached.";

const exportPdf = useChartExport();
const line = computed(() => props.design.profileLine);
const saved = computed(() => props.design.layout?.lines.find((item) => item.uid === props.design.profileUid) ?? null);
const title = computed(() => `Voltages along ${saved.value?.name || "the line"}`);
const name = ref("");
watch(line, () => (name.value = ""));

const length = computed(() => {
  const [a, b] = line.value ?? [
    [0, 0],
    [0, 0],
  ];
  return Math.hypot(b[0] - a[0], b[1] - a[1]);
});
const networkName = computed(
  () => props.design.layout?.networks.find((item) => item.uid === props.design.profile?.network)?.name ?? "",
);
const chart = computed(() => {
  const { profile, layout, types } = props.design;
  if (!profile || !layout) return null;
  const style = getComputedStyle(document.documentElement);
  const resolve = (color: string) => style.getPropertyValue(color.replace(/^var\(|\)$/g, "")).trim() || color;
  return profileChart(profile, layout, types?.outlines ?? [], networkName.value, resolve);
});

function place(point: PlanPoint | undefined): string {
  return point ? `${point[0].toFixed(1)}, ${point[1].toFixed(1)} m` : "";
}

function onExport(svg: string) {
  exportPdf?.(svg, chartFileName(title.value));
}
async function save() {
  await props.design.saveProfile(name.value.trim() || `Line ${(props.design.layout?.lines.length ?? 0) + 1}`);
}
async function remove() {
  if (saved.value) await props.design.removeLine(saved.value.uid);
}
</script>

<style scoped>
.profile {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  height: 100%;
  min-height: 0;
}
.profile p {
  margin: 0;
}
.profile__place {
  color: var(--eui-text-muted);
}
.profile__notice {
  color: var(--eui-warning);
}
.profile__chart {
  flex: 1;
  min-height: 240px;
}
.profile__name {
  width: 200px;
  margin-right: auto;
}
</style>

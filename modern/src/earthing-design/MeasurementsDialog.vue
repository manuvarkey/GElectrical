<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Soil measurements with four pins (ADR 0103): the readings, their chart and
     the two layers that Python finds from them. The readings are stored as they
     are entered; the soil of the layout changes only with "Use these layers". -->
<template>
  <EuiDialog
    v-model="design.measurementsOpen"
    title="Soil measurements"
    :help="help"
    :width="1040"
    resizable
    close-label="Close window"
    @resize="(_width, height) => (dialogHeight = height)"
  >
    <div
      v-if="design.layout && found"
      class="measured"
      :style="{ '--dialog-height': height }"
      data-testid="soil-measurements"
    >
      <EuiPropertyInspector
        :key="design.layout.uid"
        class="measured__readings"
        :fields="found.field_schema"
        :values="found.values"
        :errors="design.measurementErrors"
        :readonly="!design.editable"
        label="Readings"
        @change="design.setMeasurementField"
        @rows="(_code, rows) => design.setReadings(rows)"
      />
      <section class="measured__result" aria-label="Result">
        <template v-if="chart">
          <div class="measured__chart" data-testid="measurements-chart">
            <EuiLogLogPlot
              :data="chart"
              :legend="false"
              label="Measured resistivity against the spacing"
              :exportable="!!exportPdf"
              export-label="Export PDF"
              @export="(svg) => exportPdf?.(svg, chartFileName('Soil measurements'))"
            />
          </div>
          <p class="eui-hint">
            {{ found.curve.length ? "Line: curve of the soil found. " : "" }}Points: readings; hollow points are off.
          </p>
        </template>
        <p v-else class="measured__empty">Enter readings, or paste them from a spreadsheet, to see the soil.</p>
        <dl v-if="found.soil" class="measured__values" data-testid="measurements-soil">
          <div>
            <dt>Upper layer, Ω·m</dt>
            <dd>{{ found.soil.rho_upper }}</dd>
          </div>
          <div>
            <dt>Lower layer, Ω·m</dt>
            <dd>{{ found.soil.rho_lower }}</dd>
          </div>
          <div>
            <dt>Depth, m</dt>
            <dd>{{ found.soil.layer_depth }}</dd>
          </div>
          <div class="measured__largest">
            <dt>Largest difference between readings and curve</dt>
            <dd>{{ found.largest?.toFixed(1) }} %</dd>
          </div>
        </dl>
        <div aria-live="polite">
          <EuiVerdict v-for="message in found.messages" :key="message.text" :status="message.status">
            {{ message.text }}
          </EuiVerdict>
        </div>
      </section>
    </div>
    <template #actions>
      <QBtn class="eui-compact" flat no-caps label="Close" @click="design.measurementsOpen = false" />
      <QBtn
        class="eui-compact"
        unelevated
        no-caps
        color="primary"
        label="Use these layers"
        data-testid="use-measurements"
        :disable="!found?.soil || !design.editable"
        @click="design.useMeasurements"
      />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { QBtn } from "quasar";
import { EuiLogLogPlot } from "@kavilgroup/engineering-ui/charts";
import { EuiVerdict } from "@kavilgroup/engineering-ui/controls";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiPropertyInspector } from "@kavilgroup/engineering-ui/inspectors";
import { chartFileName, useChartExport } from "../chartExport";
import { measurementChart } from "./measurements";
import type { EarthingDesign } from "./useEarthingDesign";

const props = defineProps<{ design: EarthingDesign }>();

const exportPdf = useChartExport();
const found = computed(() => props.design.layout?.measurements ?? null);
// Height of the window (px) after the user has changed its size; the readings and the chart follow it
const dialogHeight = ref<number | null>(null);
const height = computed(() => (dialogHeight.value === null ? undefined : `${dialogHeight.value}px`));
watch(
  () => props.design.measurementsOpen,
  () => (dialogHeight.value = null),
);
const help = computed(() =>
  [
    "Readings of the four-pin test (Wenner): four pins in a line at equal distances, the current through the outer ones, the voltage between the inner ones.",
    ...(found.value?.notes ?? []),
  ].join("\n\n"),
);
const chart = computed(() => (found.value ? measurementChart(found.value) : null));
</script>

<style scoped>
.measured {
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
  gap: var(--eui-space-6);
  /* Fills a window that the user has made larger */
  min-height: 100%;
}
.measured__readings {
  align-self: start;
}
/* The window is narrow: the result goes below the readings */
@media (max-width: 860px) {
  .measured {
    grid-template-columns: minmax(0, 1fr);
  }
}
/* Many readings scroll in the table, so that the chart and the soil stay in view. The rest of the window (title, fields
   above the table, buttons) takes about 270 px */
@media (min-width: 861px) {
  .measured__readings {
    --eui-table-field-height: max(220px, calc(var(--dialog-height, 100vh - 48px) - 270px));
  }
}
.measured__result {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-3);
  min-width: 0;
}
.measured__result p {
  margin: 0;
}
/* Takes the height that the texts below it leave free */
.measured__chart {
  flex: 1 0 320px;
  /* Not the height of the picture drawn before, so that it gets smaller again */
  min-height: 320px;
  overflow: hidden;
}
.measured__empty {
  color: var(--eui-text-muted);
}
.measured__values {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--eui-space-3);
  margin: 0;
}
.measured__values dt {
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-caption);
}
.measured__values dd {
  margin: 0;
  font-size: var(--eui-font-size-heading);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.measured__largest {
  grid-column: 1 / -1;
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--eui-space-4);
}
.measured__largest dd {
  font-size: var(--eui-font-size);
}
</style>

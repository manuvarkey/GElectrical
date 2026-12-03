<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- One graph view (charts.ts GraphView): a step series or a log-log plot,
     drawn as SVG (sharp text at any display scale). Compact graphs
     (properties and results panes) have no toolbar, title or legend and use
     the whole box; Ctrl with the wheel zooms them. The graph dialog shows the
     full chart with the legend inside the plot and PDF export; its title is
     the dialog title, so the chart draws none (the PDF keeps it). Every graph
     has the point picker. Read only. -->
<template>
  <EuiSeriesChart
    v-if="graph.kind === 'series'"
    :series="graph.series"
    :x="graph.x"
    :y="graph.y"
    :title="graph.title"
    :show-title="false"
    :label="graph.label"
    :exportable="!!exportPdf"
    export-label="Export PDF"
    :compact="compact"
    renderer="svg"
    step
    @export="onExport"
  />
  <EuiLogLogPlot
    v-else
    :data="graph.data"
    :label="graph.label"
    :show-title="false"
    :exportable="!!exportPdf"
    export-label="Export PDF"
    :compact="compact"
    renderer="svg"
    @export="onExport"
  />
</template>

<script setup lang="ts">
import { EuiLogLogPlot, EuiSeriesChart } from "@kavilgroup/engineering-ui/charts";
import type { GraphView } from "../charts";
import { useChartExport } from "../chartExport";

const props = withDefaults(defineProps<{ graph: GraphView; compact?: boolean }>(), { compact: false });

const exportPdf = useChartExport();

function onExport(svg: string) {
  exportPdf?.(svg, props.graph.label || props.graph.title || "graph");
}
</script>

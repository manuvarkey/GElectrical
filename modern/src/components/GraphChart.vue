<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- One graph view (charts.ts GraphView): a step series or a log-log plot.
     Compact graphs (properties and results panes) have no toolbar, title,
     legend or zoom and use the whole box; the graph dialog shows the full
     chart. Read only. -->
<template>
  <EuiSeriesChart
    v-if="graph.kind === 'series'"
    :series="graph.series"
    :x="graph.x"
    :y="graph.y"
    :title="compact ? '' : graph.title"
    :label="graph.label"
    :exportable="false"
    :compact="compact"
    step
  />
  <EuiLogLogPlot
    v-else
    :data="graph.data"
    :label="graph.label"
    :legend="!compact"
    :exportable="false"
    :compact="compact"
  />
</template>

<script setup lang="ts">
import { EuiLogLogPlot, EuiSeriesChart } from "@kavilgroup/engineering-ui/charts";
import type { GraphView } from "../charts";

withDefaults(defineProps<{ graph: GraphView; compact?: boolean }>(), { compact: false });
</script>

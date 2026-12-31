<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Manu Varkey -->
<!-- A small read-only drawing from data (`EuiDrawingData`): lines, areas and
     texts in the colours of the theme. It is as wide as its place, up to 1.5
     times its own size. The host can set the font of the texts with the CSS
     variable `eui-drawing-font`. -->
<template>
  <svg
    class="eui-drawing"
    role="img"
    :aria-label="drawing.description"
    :viewBox="`${drawing.x} ${drawing.y} ${drawing.width} ${drawing.height}`"
    :style="{ maxWidth: `${1.5 * drawing.width}px` }"
  >
    <g v-for="(layer, index) in drawing.layers" :key="index" :style="{ color: colorOf(layer.tone) }">
      <template v-if="layer.kind === 'schem'">
        <path
          v-for="(item, number) in layer.items"
          :key="number"
          :d="item.d"
          :fill="item.fill ? 'currentColor' : 'none'"
          :stroke="item.fill ? 'none' : 'currentColor'"
          :stroke-width="LINE_WIDTHS[item.width ?? 'normal']"
          :stroke-dasharray="item.dash?.length ? item.dash.join(' ') : undefined"
          stroke-linecap="round"
        />
      </template>
      <template v-else>
        <text
          v-for="(line, number) in layer.lines"
          :key="number"
          :x="line.x"
          :y="line.y"
          :font-size="line.size"
          :font-weight="line.bold ? 'bold' : undefined"
          :textLength="line.width || undefined"
          fill="currentColor"
        >
          {{ line.text }}
        </text>
      </template>
    </g>
  </svg>
</template>

<script setup lang="ts">
import type { EuiDrawingData, EuiDrawingPath } from "./drawingData";

export interface EuiDrawingProps {
  drawing: EuiDrawingData;
}

defineProps<EuiDrawingProps>();

const LINE_WIDTHS: Record<NonNullable<EuiDrawingPath["width"]>, number> = {
  thin: 0.75,
  normal: 1.5,
  thick: 2,
  thicker: 4,
};
const COLORS: Record<string, string> = {
  inactive: "var(--eui-text-muted)",
  warning: "var(--eui-warning)",
  "area-1": "var(--eui-area-1)",
  "area-2": "var(--eui-area-2)",
  "area-3": "var(--eui-area-3)",
};

function colorOf(tone: string): string {
  const series = /^series-([1-9]|1[0-2])$/.exec(tone);
  return series ? `var(--eui-chart-${series[1]})` : (COLORS[tone] ?? "var(--eui-text)");
}
</script>

<style scoped>
.eui-drawing {
  display: block;
  width: 100%;
  height: auto;
  margin: 0 auto;
  border-radius: var(--eui-radius);
  font-family: var(--eui-drawing-font, inherit);
}
</style>

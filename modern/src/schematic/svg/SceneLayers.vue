<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Scene layers as SVG: paths and label lines from scene.py, themed by tone classes.
     Each label line is stretched to the width the backend measured (textLength), so
     the text fits the element box whatever the browser engine's glyph rounding. -->
<template>
  <template v-for="(layer, index) in layers" :key="index">
    <g v-if="layer.kind === 'schem'" :class="`sch-tone-${layer.tone}`">
      <path
        v-for="(item, i) in layer.items"
        :key="i"
        :d="item.d"
        :class="item.fill ? 'sch-fill' : `sch-stroke sch-w-${item.width}`"
        :stroke-dasharray="item.dash.length ? item.dash.join(' ') : undefined"
      />
    </g>
    <g v-else-if="showText" :class="`sch-tone-${layer.tone} sch-text`">
      <text
        v-for="(line, i) in layer.lines"
        :key="i"
        :x="line.x"
        :y="line.y"
        :font-size="line.size"
        :font-weight="line.bold ? 'bold' : undefined"
        :textLength="line.width || undefined"
        :lengthAdjust="line.width ? 'spacing' : undefined"
      >
        {{ line.text }}
      </text>
    </g>
  </template>
</template>

<script setup lang="ts">
import type { Layer } from "../types";

withDefaults(defineProps<{ layers: Layer[]; showText?: boolean }>(), { showText: true });
</script>

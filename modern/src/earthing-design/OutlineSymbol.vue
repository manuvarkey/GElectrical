<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Symbol of a kind of outline, as on the plan and in the report. The shape
     comes from Python (earthing_design.types). -->
<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    :stroke-width="size < 18 ? 2 : 1.75"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
    focusable="false"
  >
    <path :d="symbol" />
  </svg>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ symbol: string; size?: number }>(), { size: 22 });
</script>

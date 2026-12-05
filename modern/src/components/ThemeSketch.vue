<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Small picture of the application window in a theme (theme choice in
     the program settings): header bar, palette, drawing sheet and
     inspector. "system" shows light and dark halves. The colours are the
     sketched themes', not the current theme's. -->
<template>
  <svg class="sketch" viewBox="0 0 120 52" preserveAspectRatio="xMidYMid slice" role="presentation">
    <defs>
      <clipPath :id="`${uid}-left`"><rect x="0" y="0" width="60" height="52" /></clipPath>
      <clipPath :id="`${uid}-right`"><rect x="60" y="0" width="60" height="52" /></clipPath>
    </defs>
    <g v-for="part in parts" :key="part.key" :clip-path="part.clip ? `url(#${uid}-${part.clip})` : undefined">
      <rect x="0" y="0" width="120" height="52" :fill="part.colors.frame" />
      <rect x="0" y="0" width="120" height="9" :fill="part.colors.header" />
      <circle cx="6" cy="4.5" r="2" fill="#d97706" />
      <rect x="12" y="3.5" width="22" height="2" rx="1" :fill="part.colors.muted" />
      <rect x="3" y="12" width="18" height="37" rx="2" :fill="part.colors.panel" />
      <rect x="6" y="16" width="12" height="2" rx="1" :fill="part.colors.muted" />
      <rect x="6" y="21" width="9" height="2" rx="1" :fill="part.colors.muted" />
      <rect x="6" y="26" width="11" height="2" rx="1" :fill="part.colors.muted" />
      <rect x="24" y="12" width="64" height="37" rx="2" :fill="part.colors.sheet" />
      <path d="M36 22h12v8h14M48 30v8h22" :stroke="part.colors.line" stroke-width="1.4" fill="none" />
      <rect
        x="62"
        y="26"
        width="8"
        height="8"
        :fill="part.colors.sheet"
        :stroke="part.colors.line"
        stroke-width="1.2"
      />
      <rect x="91" y="12" width="26" height="37" rx="2" :fill="part.colors.panel" />
      <rect x="94" y="16" width="18" height="2" rx="1" :fill="part.colors.muted" />
      <rect x="94" y="22" width="20" height="4" rx="1" :fill="part.colors.field" />
      <rect x="94" y="29" width="20" height="4" rx="1" :fill="part.colors.field" />
    </g>
  </svg>
</template>

<script setup lang="ts">
import { computed, useId } from "vue";
import type { EuiThemePreference } from "@kavilgroup/engineering-ui/theme";

const props = defineProps<{ theme: EuiThemePreference }>();
const uid = useId();

const LIGHT = {
  frame: "#e9ecf0",
  header: "#f7f8fa",
  panel: "#ffffff",
  sheet: "#ffffff",
  field: "#eef1f4",
  muted: "#b7c0ca",
  line: "#1d2733",
};
const DARK = {
  frame: "#1b1f24",
  header: "#23282e",
  panel: "#2a3037",
  sheet: "#14171b",
  field: "#363d45",
  muted: "#59636e",
  line: "#d6dde4",
};

const parts = computed(() => {
  if (props.theme === "light") return [{ key: "light", colors: LIGHT, clip: "" }];
  if (props.theme === "dark") return [{ key: "dark", colors: DARK, clip: "" }];
  return [
    { key: "light", colors: LIGHT, clip: "left" },
    { key: "dark", colors: DARK, clip: "right" },
  ];
});
</script>

<style scoped>
.sketch {
  display: block;
  width: 100%;
  height: 100%;
}
</style>

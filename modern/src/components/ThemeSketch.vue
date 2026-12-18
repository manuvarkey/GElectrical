<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Small picture of the application window in a theme and window style
     (theme and window style choices in the program settings): header bar
     with its window buttons, palette, drawing sheet and inspector. "system"
     shows light and dark halves. The colours are the sketched style's, not
     the current theme's, so each card shows what choosing it gives. -->
<template>
  <svg class="sketch" viewBox="0 0 120 52" preserveAspectRatio="xMidYMid slice" role="presentation">
    <defs>
      <clipPath :id="`${uid}-left`"><rect x="0" y="0" width="60" height="52" /></clipPath>
      <clipPath :id="`${uid}-right`"><rect x="60" y="0" width="60" height="52" /></clipPath>
    </defs>
    <g v-for="part in parts" :key="part.key" :clip-path="part.clip ? `url(#${uid}-${part.clip})` : undefined">
      <rect x="0" y="0" width="120" height="52" :fill="part.colors.frame" />
      <rect x="0" y="0" width="120" height="9" :fill="part.colors.header" />
      <circle cx="6" cy="4.5" r="2" :fill="part.colors.accent" />
      <rect :x="titleX" y="3.5" width="22" height="2" rx="1" :fill="part.colors.muted" />
      <!-- Window buttons in the style's shape -->
      <template v-if="style === 'adwaita'">
        <circle v-for="x in [104, 109, 114]" :key="x" :cx="x" cy="4.5" r="1.8" :fill="part.colors.muted" />
      </template>
      <template v-else-if="style === 'breeze'">
        <circle
          v-for="x in [104, 109, 114]"
          :key="x"
          :cx="x"
          cy="4.5"
          r="1.5"
          fill="none"
          :stroke="part.colors.line"
          stroke-width="0.6"
        />
      </template>
      <template v-else-if="style === 'fluent'">
        <rect v-for="x in [101, 107, 113]" :key="x" :x="x" y="4" width="3.5" height="0.9" :fill="part.colors.line" />
      </template>
      <template v-else>
        <rect v-for="x in [103, 108, 113]" :key="x" :x="x" y="3" width="3" height="3" :fill="part.colors.muted" />
      </template>
      <rect x="3" y="12" width="18" height="37" :rx="radius" :fill="part.colors.panel" />
      <rect x="4" y="20" width="16" height="4" :rx="radius / 2" :fill="part.colors.selection" />
      <rect x="6" y="16" width="12" height="2" rx="1" :fill="part.colors.muted" />
      <rect x="6" y="21" width="9" height="2" rx="1" :fill="part.colors.muted" />
      <rect x="6" y="26" width="11" height="2" rx="1" :fill="part.colors.muted" />
      <rect x="24" y="12" width="64" height="37" :rx="radius" :fill="part.colors.sheet" />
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
      <rect x="91" y="12" width="26" height="37" :rx="radius" :fill="part.colors.panel" />
      <rect x="94" y="16" width="18" height="2" rx="1" :fill="part.colors.muted" />
      <rect x="94" y="22" width="20" height="4" :rx="radius / 2" :fill="part.colors.field" />
      <rect x="94" y="29" width="20" height="4" :rx="radius / 2" :fill="part.colors.field" />
      <rect x="102" y="41" width="12" height="4" :rx="radius / 2" :fill="part.colors.accent" />
    </g>
  </svg>
</template>

<script setup lang="ts">
import { computed, useId } from "vue";
import type { EuiThemePreference, EuiThemeStyle } from "@kavilgroup/engineering-ui/theme";

const props = withDefaults(defineProps<{ theme: EuiThemePreference; windowStyle?: EuiThemeStyle }>(), {
  windowStyle: "default",
});
const uid = useId();

interface Colors {
  frame: string;
  header: string;
  panel: string;
  sheet: string;
  field: string;
  muted: string;
  line: string;
  accent: string;
  selection: string;
}

// Sketch colours of each style, light and dark (simplified from the tokens
// in EngineeringUI theme/tokens.css and theme/desktop-styles.css)
const PALETTES: Record<EuiThemeStyle, { light: Colors; dark: Colors }> = {
  default: {
    light: {
      frame: "#e9ecf0",
      header: "#f7f8fa",
      panel: "#ffffff",
      sheet: "#ffffff",
      field: "#eef1f4",
      muted: "#b7c0ca",
      line: "#1d2733",
      accent: "#d97706",
      selection: "#fde7c8",
    },
    dark: {
      frame: "#1b1f24",
      header: "#23282e",
      panel: "#2a3037",
      sheet: "#14171b",
      field: "#363d45",
      muted: "#59636e",
      line: "#d6dde4",
      accent: "#d97706",
      selection: "#5b4630",
    },
  },
  adwaita: {
    light: {
      frame: "#ebebed",
      header: "#ebebed",
      panel: "#fafafb",
      sheet: "#ffffff",
      field: "#e2e2e5",
      muted: "#b5b5ba",
      line: "#2e2e33",
      accent: "#3584e4",
      selection: "#cde0f8",
    },
    dark: {
      frame: "#2e2e32",
      header: "#2e2e32",
      panel: "#222226",
      sheet: "#1d1d20",
      field: "#3a3a3e",
      muted: "#5e5e64",
      line: "#e8e8ea",
      accent: "#3584e4",
      selection: "#2b4466",
    },
  },
  breeze: {
    light: {
      frame: "#e3e5e7",
      header: "#dee0e2",
      panel: "#eff0f1",
      sheet: "#ffffff",
      field: "#ffffff",
      muted: "#b3b9bf",
      line: "#232629",
      accent: "#3daee9",
      selection: "#c5e7f8",
    },
    dark: {
      frame: "#2a2e32",
      header: "#2a2e32",
      panel: "#202326",
      sheet: "#141618",
      field: "#141618",
      muted: "#5a6168",
      line: "#dfe1e3",
      accent: "#3daee9",
      selection: "#294d60",
    },
  },
  fluent: {
    light: {
      frame: "#f3f3f3",
      header: "#f3f3f3",
      panel: "#f9f9f9",
      sheet: "#ffffff",
      field: "#ffffff",
      muted: "#c2c2c2",
      line: "#1a1a1a",
      accent: "#005fb8",
      selection: "#dbe6f1",
    },
    dark: {
      frame: "#202020",
      header: "#202020",
      panel: "#272727",
      sheet: "#1c1c1c",
      field: "#2d2d2d",
      muted: "#5c5c5c",
      line: "#e4e4e4",
      accent: "#60cdff",
      selection: "#2f4a57",
    },
  },
};

const style = computed(() => props.windowStyle);
const radius = computed(() => (style.value === "adwaita" ? 3 : 2));
// GNOME and KDE centre the window title
const titleX = computed(() => (style.value === "adwaita" || style.value === "breeze" ? 49 : 12));

const parts = computed(() => {
  const { light, dark } = PALETTES[style.value];
  if (props.theme === "light") return [{ key: "light", colors: light, clip: "" }];
  if (props.theme === "dark") return [{ key: "dark", colors: dark, clip: "" }];
  return [
    { key: "light", colors: light, clip: "left" },
    { key: "dark", colors: dark, clip: "right" },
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

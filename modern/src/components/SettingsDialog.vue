<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Program settings (A11): the legacy pages Defaults, Interface and Paths
     from Python (settings.get / settings.set), with the theme (A13) as
     picture cards on the Interface page: "Dark" stores the legacy dark theme
     setting. The window style (Adwaita, Breeze, Fluent, the program's own,
     or matching the desktop) is a list below them, stored as theme_style;
     the theme cards picture the chosen style. Both apply with Apply. The
     interface font offers
     "System font" (no family, the default). Unavailable fonts are reported
     (A12). The user library folder (C08) opens from the Paths page. The MCP
     page is the MCP server settings (McpPanel, M13); its settings apply with
     Apply (mcp.configure), its actions at once. -->
<template>
  <FieldPagesDialog
    ref="dialog"
    title="Settings"
    :pages="shownPages"
    :errors="errors"
    :busy="busy"
    :extra-dirty="choice !== theme.preference.value || styleChoice !== theme.stylePreference.value || mcpDirty"
    :extra-pages="mcpPages"
    :custom-changed="{ MCP: Object.keys(mcpChanges).length }"
    :font-families="settings?.font_families"
    :font-defaults="{ interface_font: 'System font' }"
    :page-meta="pageMeta"
    @close="emit('update:modelValue', false)"
    @apply="apply"
    @edit="(_page, code) => code === 'library_path' && emit('open-library')"
  >
    <template v-if="settings?.font_warnings?.length" #description>
      <span class="eui-text-warning" role="note" data-testid="font-warnings">
        Fonts not installed, using {{ settings.font_warnings[0]!.fallback }}:
        {{ settings.font_warnings.map((w) => `${w.caption} (${w.family})`).join(", ") }}
      </span>
    </template>
    <template #page-custom="{ page }">
      <McpPanel
        v-if="page === 'MCP'"
        v-model:changes="mcpChanges"
        :status="mcp?.status ?? null"
        :busy="mcp?.busy"
        :error="mcp?.error"
        @configure="emit('mcp', 'configure', $event)"
        @start="emit('mcp', 'start')"
        @stop="emit('mcp', 'stop')"
        @copy="emit('mcp', 'copy')"
        @skills-folder="emit('mcp', 'skills-folder')"
        @refresh-skills="emit('mcp', 'refresh-skills')"
      />
    </template>
    <template #page-before="{ page }">
      <div v-if="page === 'Interface'" class="settings__group" data-testid="theme-choice">
        <span class="settings__label">Theme</span>
        <EuiChoiceCards v-model="choice" :options="options" label="Theme">
          <template #visual="{ option }">
            <ThemeSketch :theme="option.value as EuiThemePreference" :window-style="shownStyle(styleChoice)" />
          </template>
        </EuiChoiceCards>
      </div>
      <div v-if="page === 'Interface'" class="settings__row">
        <label for="settings-style" class="settings__label">Window style</label>
        <select
          id="settings-style"
          v-model="styleChoice"
          class="eui-input settings__select"
          data-testid="style-choice"
          :data-tooltip="styleOptions.find((o) => o.value === styleChoice)?.description"
        >
          <option v-for="option in styleOptions" :key="option.value" :value="option.value">{{ option.label }}</option>
        </select>
      </div>
      <p v-if="page === 'Paths'" class="eui-hint settings__hint">
        Library files placed in this folder replace the bundled files of the same name.
      </p>
    </template>
  </FieldPagesDialog>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import {
  useTheme,
  type EuiThemePreference,
  type EuiThemeStyle,
  type EuiThemeStylePreference,
} from "@kavilgroup/engineering-ui/theme";
import { EuiChoiceCards } from "@kavilgroup/engineering-ui/controls";
import FieldPagesDialog, { type ExtraPage, type PageMeta, type PageValues } from "./FieldPagesDialog.vue";
import McpPanel from "./McpPanel.vue";
import ThemeSketch from "./ThemeSketch.vue";
import type { McpSettings, McpStatus, ProgramSettings } from "../services/types";

export type McpAction = "configure" | "start" | "stop" | "copy" | "skills-folder" | "refresh-skills";

const props = defineProps<{
  modelValue: boolean;
  settings: ProgramSettings | null;
  errors?: Record<string, Record<string, string>>;
  busy?: boolean;
  /** MCP server state (absent: no MCP page). */
  mcp?: { status: McpStatus | null; busy: boolean; error: string } | null;
  /** Page shown when the dialog opens (for example "MCP"). */
  page?: string;
}>();
const emit = defineEmits<{
  "update:modelValue": [value: boolean];
  apply: [values: PageValues, mcp: McpSettings | null];
  "open-library": [];
  mcp: [action: McpAction, values?: McpSettings];
}>();
const dialog = ref<InstanceType<typeof FieldPagesDialog> | null>(null);
const mcpChanges = ref<McpSettings>({});
const mcpDirty = computed(() => Object.keys(mcpChanges.value).length > 0);
const mcpPages = computed<ExtraPage[]>(() =>
  props.mcp?.status
    ? [
        {
          id: "MCP",
          label: "MCP server",
          icon: "link",
          description: "Let AI assistants on this computer use the project",
        },
      ]
    : [],
);
const theme = useTheme();
const options: { value: EuiThemePreference; label: string; description: string }[] = [
  { value: "system", label: "Follow the system", description: "Light or dark as the operating system" },
  { value: "light", label: "Light", description: "Light window and drawing" },
  { value: "dark", label: "Dark", description: "Dark window and drawing" },
];
// Names of the desktops a style follows (the styles resemble their looks)
const STYLE_NAMES: Record<EuiThemeStyle, string> = {
  default: "GElectrical",
  adwaita: "GNOME",
  breeze: "KDE Plasma",
  fluent: "Windows 11",
};
const styleOptions = computed<{ value: EuiThemeStylePreference; label: string; description: string }[]>(() => [
  {
    value: "desktop",
    label: `Match the desktop (${STYLE_NAMES[theme.desktopStyle.value]})`,
    description: `Look like the desktop you are using (now ${STYLE_NAMES[theme.desktopStyle.value]})`,
  },
  { value: "default", label: STYLE_NAMES.default, description: "The program's own look, with an amber accent" },
  { value: "adwaita", label: STYLE_NAMES.adwaita, description: "Look like GNOME applications (Adwaita)" },
  { value: "breeze", label: STYLE_NAMES.breeze, description: "Look like KDE Plasma applications (Breeze)" },
  { value: "fluent", label: STYLE_NAMES.fluent, description: "Look like Windows 11 applications (Fluent)" },
]);
const pageMeta: Record<string, PageMeta> = {
  Defaults: { icon: "edit", description: "Title block information copied into new projects" },
  Interface: { icon: "palette", description: "Theme, window style, fonts and how the window shows information" },
  Paths: { icon: "folder", description: "Folders of your own equipment libraries" },
};
const choice = ref<EuiThemePreference>(theme.preference.value);
const styleChoice = ref<EuiThemeStylePreference>(theme.stylePreference.value);

/** The style a card shows: "desktop" shows the desktop's style. */
function shownStyle(value: EuiThemeStylePreference): EuiThemeStyle {
  return value === "desktop" ? theme.desktopStyle.value : value;
}

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) return;
    choice.value = theme.preference.value;
    styleChoice.value = theme.stylePreference.value;
    mcpChanges.value = {};
    if (props.page) {
      await nextTick();
      dialog.value?.showPage(props.page);
    }
  },
);

/** The dark theme and window style settings are shown as picture cards. */
const shownPages = computed(() => {
  if (!props.modelValue || !props.settings) return null;
  const pages = { ...props.settings.pages };
  const ui = pages.Interface;
  if (ui)
    pages.Interface = { ...ui, fields: ui.fields.filter((f) => f.code !== "dark_mode" && f.code !== "theme_style") };
  return pages;
});

function apply(values: PageValues) {
  const out: PageValues = { ...values };
  const dark = choice.value === "dark";
  if (props.settings?.pages.Interface?.values.dark_mode !== dark) {
    out.Interface = { ...(out.Interface ?? {}), dark_mode: dark };
  }
  if (props.settings?.pages.Interface?.values.theme_style !== styleChoice.value) {
    out.Interface = { ...(out.Interface ?? {}), theme_style: styleChoice.value };
  }
  theme.setPreference(choice.value);
  theme.setStyle(styleChoice.value);
  emit("apply", out, mcpDirty.value ? { ...mcpChanges.value } : null);
}
</script>

<style scoped>
.settings__group {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  margin: var(--eui-space-3) var(--eui-space-6) var(--eui-space-2);
}
/* Window style list below the theme cards. */
.settings__row {
  display: flex;
  align-items: center;
  gap: var(--eui-space-3);
  margin: var(--eui-space-3) var(--eui-space-6) var(--eui-space-2);
}
.settings__label {
  color: var(--eui-text-muted);
}
.settings__select {
  flex: 1;
  min-width: 0;
  max-width: 20em;
}
.settings__hint {
  margin: var(--eui-space-3) var(--eui-space-6) 0;
}
</style>

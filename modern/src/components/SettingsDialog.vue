<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Program settings (A11): the legacy pages Defaults, Interface and Paths
     from Python (settings.get / settings.set), with the theme (A13) as
     picture cards on the Interface page: "Dark" stores the legacy dark theme
     setting and the theme applies at once; the interface font offers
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
    :extra-dirty="choice !== theme.preference.value || mcpDirty"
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
            <ThemeSketch :theme="option.value as EuiThemePreference" />
          </template>
        </EuiChoiceCards>
      </div>
      <p v-if="page === 'Paths'" class="eui-hint settings__hint">
        Library files placed in this folder replace the bundled files of the same name.
      </p>
    </template>
  </FieldPagesDialog>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import { useTheme, type EuiThemePreference } from "@kavilgroup/engineering-ui/theme";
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
const pageMeta: Record<string, PageMeta> = {
  Defaults: { icon: "edit", description: "Title block information copied into new projects" },
  Interface: { icon: "palette", description: "Theme, fonts and how the window shows information" },
  Paths: { icon: "folder", description: "Folders of your own equipment libraries" },
};
const choice = ref<EuiThemePreference>(theme.preference.value);

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) return;
    choice.value = theme.preference.value;
    mcpChanges.value = {};
    if (props.page) {
      await nextTick();
      dialog.value?.showPage(props.page);
    }
  },
);

/** The dark theme setting is shown as the theme choice. */
const shownPages = computed(() => {
  if (!props.modelValue || !props.settings) return null;
  const pages = { ...props.settings.pages };
  const ui = pages.Interface;
  if (ui) pages.Interface = { ...ui, fields: ui.fields.filter((f) => f.code !== "dark_mode") };
  return pages;
});

function apply(values: PageValues) {
  const out: PageValues = { ...values };
  const dark = choice.value === "dark";
  if (props.settings?.pages.Interface?.values.dark_mode !== dark) {
    out.Interface = { ...(out.Interface ?? {}), dark_mode: dark };
  }
  theme.setPreference(choice.value);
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
.settings__label {
  color: var(--eui-text-muted);
}
.settings__hint {
  margin: var(--eui-space-3) var(--eui-space-6) 0;
}
</style>

<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Program settings (A11): the legacy pages Defaults, Interface and Paths
     from Python (settings.get / settings.set), with the theme (A13) on the
     Interface page: "Dark" stores the legacy dark theme setting and the
     theme applies at once; the interface font offers "System font" (no
     family, the default). Unavailable fonts are reported (A12). The user
     library folder (C08) opens from the Paths page. -->
<template>
  <FieldPagesDialog
    title="Settings"
    :pages="shownPages"
    :errors="errors"
    :busy="busy"
    :extra-dirty="choice !== theme.preference.value"
    :font-families="settings?.font_families"
    :font-defaults="{ interface_font: 'System font' }"
    @close="emit('update:modelValue', false)"
    @apply="apply"
    @edit="(_page, code) => code === 'library_path' && emit('open-library')"
  >
    <template v-if="settings?.font_warnings?.length" #description>
      <span class="settings__warning" role="note" data-testid="font-warnings">
        Fonts not installed, using {{ settings.font_warnings[0]!.fallback }}:
        {{ settings.font_warnings.map((w) => `${w.caption} (${w.family})`).join(", ") }}
      </span>
    </template>
    <template #page-before="{ page }">
      <fieldset v-if="page === 'Interface'" class="settings__group">
        <legend>Theme</legend>
        <label v-for="option in options" :key="option.value" class="settings__option">
          <input v-model="choice" type="radio" name="theme" :value="option.value" />{{ option.label }}
        </label>
      </fieldset>
      <p v-if="page === 'Paths'" class="settings__hint">
        Library files placed in this folder replace the bundled files of the same name.
      </p>
    </template>
  </FieldPagesDialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useTheme, type EuiThemePreference } from "@kavilgroup/engineering-ui/theme";
import FieldPagesDialog, { type PageValues } from "./FieldPagesDialog.vue";
import type { ProgramSettings } from "../services/types";

const props = defineProps<{
  modelValue: boolean;
  settings: ProgramSettings | null;
  errors?: Record<string, Record<string, string>>;
  busy?: boolean;
}>();
const emit = defineEmits<{
  "update:modelValue": [value: boolean];
  apply: [values: PageValues];
  "open-library": [];
}>();
const theme = useTheme();
const options: { value: EuiThemePreference; label: string }[] = [
  { value: "system", label: "Follow the system" },
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
];
const choice = ref<EuiThemePreference>(theme.preference.value);

watch(
  () => props.modelValue,
  (open) => {
    if (open) choice.value = theme.preference.value;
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
  emit("apply", out);
}
</script>

<style scoped>
.settings__group {
  display: flex;
  gap: var(--eui-space-5);
  margin: var(--eui-space-3) var(--eui-space-4) 0;
  padding: var(--eui-space-3) var(--eui-space-4);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
}
.settings__option {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
}
.settings__option input {
  accent-color: var(--eui-accent-fill);
}
.settings__hint {
  margin: var(--eui-space-3) var(--eui-space-4) 0;
  color: var(--eui-text-muted);
}
.settings__warning {
  color: var(--eui-warning);
}
</style>

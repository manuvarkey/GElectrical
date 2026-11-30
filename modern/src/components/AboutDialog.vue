<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- About dialog (A17). -->
<template>
  <EuiDialog
    :model-value="modelValue"
    title="About GElectrical"
    :width="420"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <p class="about__name">
      GElectrical <span v-if="version">{{ version }}</span>
    </p>
    <p>LV/MV electrical network analysis. Calculations use pandapower.</p>
    <p>Copyright © Manu Varkey. Licensed under the GNU General Public License, version 3 or later.</p>
    <p class="about__links">
      <a href="#" @click.prevent="emit('open', HELP_URL)">Documentation</a>
      <a href="#" @click.prevent="emit('open', SOURCE_URL)">Source code</a>
    </p>
  </EuiDialog>
</template>

<script setup lang="ts">
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { HELP_URL, SOURCE_URL } from "../links";

defineProps<{ modelValue: boolean; version: string }>();
const emit = defineEmits<{ "update:modelValue": [value: boolean]; open: [url: string] }>();
</script>

<style scoped>
.about__name {
  font-size: var(--eui-font-size-heading);
  font-weight: 600;
}
.about__links {
  display: flex;
  gap: var(--eui-space-4);
}
.about__links a {
  color: var(--eui-accent);
}
</style>

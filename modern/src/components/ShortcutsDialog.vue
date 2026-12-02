<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Keyboard shortcuts window (A16; legacy shortcuts-overlay.ui plus the keys added by the new editor). -->
<template>
  <EuiDialog
    :model-value="modelValue"
    title="Keyboard shortcuts"
    :width="560"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <section v-for="section in SHORTCUT_SECTIONS" :key="section.title" class="shortcuts__section">
      <h3 class="shortcuts__heading">{{ section.title }}</h3>
      <table class="eui-table eui-table--plain shortcuts__table" :aria-label="section.title">
        <tbody>
          <tr v-for="[keys, text] in section.items" :key="text">
            <td class="shortcuts__keys">
              <kbd v-for="key in keys.split(' ')" :key="key" class="eui-kbd">{{ key }}</kbd>
            </td>
            <td>{{ text }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </EuiDialog>
</template>

<script setup lang="ts">
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { SHORTCUT_SECTIONS } from "../shortcuts";

defineProps<{ modelValue: boolean }>();
const emit = defineEmits<{ "update:modelValue": [value: boolean] }>();
</script>

<style scoped>
.shortcuts__heading {
  margin: var(--eui-space-3) 0 var(--eui-space-1);
  font-size: var(--eui-font-size);
  font-weight: 600;
}
.shortcuts__table td {
  padding-left: 0;
}
.shortcuts__keys {
  width: 40%;
  white-space: nowrap;
}
kbd {
  margin-right: var(--eui-space-2);
}
</style>

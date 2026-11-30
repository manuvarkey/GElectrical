<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Renumber references (B16): all elements, new elements only or the selection (legacy dialog). -->
<template>
  <EuiDialog
    :model-value="modelValue"
    title="Renumber elements"
    :width="400"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <fieldset class="renumber__modes">
      <legend class="renumber__legend">Elements to renumber</legend>
      <label v-for="option in RENUMBER_MODES" :key="option" class="renumber__option">
        <input
          v-model="mode"
          type="radio"
          name="renumber-mode"
          :value="option"
          :disabled="option === 'Selected elements only' && !hasSelection"
        />
        {{ option }}
      </label>
    </fieldset>
    <template #actions>
      <QBtn flat no-caps label="Cancel" @click="emit('update:modelValue', false)" />
      <QBtn
        unelevated
        no-caps
        color="primary"
        label="Renumber"
        data-testid="renumber-apply"
        @click="emit('apply', mode)"
      />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { ref, watch } from "vue";
import { QBtn } from "quasar";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { RENUMBER_MODES, type RenumberMode } from "../composables/useEditor";

const props = defineProps<{ modelValue: boolean; hasSelection: boolean }>();
const emit = defineEmits<{ "update:modelValue": [value: boolean]; apply: [mode: RenumberMode] }>();

const mode = ref<RenumberMode>("All");
watch(
  () => props.modelValue,
  (open) => {
    if (open) mode.value = props.hasSelection ? "Selected elements only" : "All";
  },
);
</script>

<style scoped>
.renumber__modes {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  margin: 0;
  padding: 0;
  border: 0;
}
.renumber__legend {
  margin-bottom: var(--eui-space-2);
  color: var(--eui-text-muted);
}
.renumber__option {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
}
</style>

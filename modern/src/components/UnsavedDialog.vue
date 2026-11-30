<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Unsaved-work guard (A07): Save, Discard or Cancel. -->
<template>
  <EuiDialog :model-value="!!names" title="Unsaved changes" :width="440" @cancel="emit('answer', 'cancel')">
    <p class="unsaved__text">
      {{
        names && names.length === 1
          ? `Save the changes to “${names[0]}” before closing?`
          : "Save the changes to these projects before closing?"
      }}
    </p>
    <ul v-if="names && names.length > 1" class="unsaved__list">
      <li v-for="name in names" :key="name">{{ name }}</li>
    </ul>
    <p class="unsaved__hint">Changes that are not saved are lost.</p>
    <template #actions>
      <QBtn flat no-caps label="Cancel" @click="emit('answer', 'cancel')" />
      <QBtn flat no-caps color="negative" label="Discard" data-testid="discard" @click="emit('answer', 'discard')" />
      <QBtn unelevated no-caps color="primary" label="Save" @click="emit('answer', 'save')" />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { QBtn } from "quasar";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import type { UnsavedChoice } from "../composables/useDialogs";

defineProps<{ names: string[] | null }>();
const emit = defineEmits<{ answer: [choice: UnsavedChoice] }>();
</script>

<style scoped>
.unsaved__text {
  margin: 0 0 var(--eui-space-2);
}
.unsaved__list {
  margin: 0 0 var(--eui-space-2);
}
.unsaved__hint {
  margin: 0;
  color: var(--eui-text-muted);
}
</style>

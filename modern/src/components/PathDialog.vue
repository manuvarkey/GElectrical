<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Path prompt used in a browser (dev bridge, Playwright), where native file
     dialogs cannot return paths. The desktop app uses the Tauri dialogs. -->
<template>
  <EuiDialog
    :model-value="!!request"
    :title="request?.title ?? ''"
    :apply-label="request?.kind === 'open' ? 'Open' : request?.kind === 'folder' ? 'Choose' : 'Save'"
    :apply-disabled="!path.trim()"
    :width="560"
    @apply="emit('answer', path)"
    @cancel="emit('answer', null)"
    @show="focus"
  >
    <label class="path__label" :for="inputId">{{ caption }}</label>
    <input
      :id="inputId"
      ref="input"
      v-model="path"
      class="eui-input eui-input--block eui-input--mono"
      type="text"
      spellcheck="false"
      data-testid="path-input"
    />
    <p class="eui-hint path__hint">Browser mode: type a path on the computer running the backend.</p>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, useId, watch } from "vue";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import type { PathRequest } from "../services/native";

const props = defineProps<{ request: PathRequest | null }>();
const emit = defineEmits<{ answer: [path: string | null] }>();
const path = ref("");
const input = ref<HTMLInputElement | null>(null);
const inputId = `path-${useId()}`;
const caption = computed(() => (props.request?.kind === "folder" ? "Folder" : "File path"));

watch(
  () => props.request,
  (request) => {
    path.value = request?.defaultPath ?? "";
  },
);

function focus() {
  void nextTick(() => input.value?.focus());
}
</script>

<style scoped>
.path__label {
  display: block;
  margin-bottom: var(--eui-space-1);
}
.path__hint {
  margin-top: var(--eui-space-2);
}
</style>

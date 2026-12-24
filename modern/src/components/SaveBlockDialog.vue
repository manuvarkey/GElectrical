<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Save the selected elements as a block of the user's library (ADR 0085). -->
<template>
  <EuiDialog
    :model-value="modelValue"
    title="Save as block"
    apply-label="Save"
    :apply-disabled="!name.trim() || !category.trim() || busy"
    :width="460"
    @apply="emit('apply', { name, category, description })"
    @cancel="emit('update:modelValue', false)"
    @show="focus"
  >
    <div class="block-form">
      <label :for="`${uid}-name`">Name</label>
      <input
        :id="`${uid}-name`"
        ref="input"
        v-model="name"
        class="eui-input eui-input--block"
        maxlength="100"
        data-testid="block-name"
      />
      <label :for="`${uid}-category`">Category</label>
      <input
        :id="`${uid}-category`"
        v-model="category"
        class="eui-input eui-input--block"
        maxlength="100"
        :list="`${uid}-categories`"
        data-testid="block-category"
      />
      <datalist :id="`${uid}-categories`">
        <option v-for="item in categories" :key="item" :value="item" />
      </datalist>
      <label :for="`${uid}-description`">Description</label>
      <textarea
        :id="`${uid}-description`"
        v-model="description"
        class="eui-input eui-input--block"
        rows="3"
        maxlength="1000"
        data-testid="block-description"
      />
      <p v-if="error" class="block-form__error" role="alert">{{ error }}</p>
      <p class="eui-hint">
        A group is saved with all its elements. References and earth network connections are not saved.
      </p>
    </div>
  </EuiDialog>
</template>

<script setup lang="ts">
import { nextTick, ref, useId, watch } from "vue";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";

const props = defineProps<{ modelValue: boolean; categories: string[]; error: string; busy: boolean }>();
const emit = defineEmits<{
  "update:modelValue": [value: boolean];
  apply: [block: { name: string; category: string; description: string }];
}>();

const uid = useId();
const input = ref<HTMLInputElement | null>(null);
const name = ref("");
const category = ref("My blocks");
const description = ref("");

watch(
  () => props.modelValue,
  (open) => {
    // The category stays for the next block
    if (open) name.value = description.value = "";
  },
);

function focus() {
  void nextTick(() => input.value?.focus());
}
</script>

<style scoped>
.block-form {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
}
.block-form__error {
  margin: 0;
  color: var(--eui-danger);
}
</style>

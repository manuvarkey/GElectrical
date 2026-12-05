<!--
  SPDX-License-Identifier: MIT
  Copyright (c) 2026 Manu Varkey

  Image field used by the property inspector: a thumbnail of the stored
  image (a `data:` URL), a button that reads a chosen file into a `data:`
  URL and a button that clears it. Files of another type or over
  `maxBytes` are refused here with a message; the host still validates
  the value it receives.
-->
<template>
  <div class="eui-image-field" :class="{ 'eui-image-field--error': !!(error || localError) }">
    <span class="eui-image-field__preview" :class="{ 'eui-image-field__preview--empty': !shown }">
      <img v-if="shown" :src="shown" :alt="`${caption}`" />
      <span v-else>{{ mixed ? mixedPlaceholder : emptyLabel }}</span>
    </span>
    <span class="eui-image-field__actions">
      <QBtn
        :id="id"
        class="eui-compact"
        flat
        no-caps
        :label="chooseLabel"
        :aria-label="`${chooseLabel} – ${caption}`"
        :disable="readonly"
        data-action="choose-image"
        @click="input?.click()"
      />
      <QBtn
        v-if="modelValue && !mixed"
        class="eui-compact"
        flat
        no-caps
        :label="removeLabel"
        :aria-label="`${removeLabel} – ${caption}`"
        :disable="readonly"
        data-action="remove-image"
        @click="emit('commit', '')"
      />
    </span>
    <input ref="input" type="file" hidden :accept="accept.join(',')" @change="choose" />
    <span v-if="error || localError" class="eui-image-field__error" role="alert">{{ error || localError }}</span>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { QBtn } from "quasar";

const props = withDefaults(
  defineProps<{
    id: string;
    modelValue: string;
    caption: string;
    readonly?: boolean;
    error?: string;
    mixed?: boolean;
    mixedPlaceholder: string;
    /** Accepted MIME types. */
    accept?: string[];
    /** Largest accepted file in bytes (0: no limit here). */
    maxBytes?: number;
    chooseLabel?: string;
    removeLabel?: string;
    emptyLabel?: string;
    typeMessage?: string;
    sizeMessage?: string;
  }>(),
  {
    accept: () => ["image/png", "image/jpeg", "image/gif", "image/webp", "image/svg+xml"],
    maxBytes: 0,
    chooseLabel: "Choose image…",
    removeLabel: "Remove",
    emptyLabel: "No image",
    typeMessage: "Choose a PNG, JPEG, GIF, WebP or SVG image.",
    sizeMessage: "The image is too large.",
  },
);
const emit = defineEmits<{ commit: [value: string] }>();

const input = ref<HTMLInputElement | null>(null);
const localError = ref("");
const shown = computed(() => (props.mixed ? "" : props.modelValue.startsWith("data:image/") ? props.modelValue : ""));

watch(
  () => props.modelValue,
  () => (localError.value = ""),
);

function choose(event: Event) {
  const target = event.target as HTMLInputElement;
  const file = target.files?.[0];
  target.value = "";
  localError.value = "";
  if (!file) return;
  if (!props.accept.includes(file.type)) {
    localError.value = props.typeMessage;
    return;
  }
  if (props.maxBytes && file.size > props.maxBytes) {
    localError.value = props.sizeMessage;
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    if (typeof reader.result === "string") emit("commit", reader.result);
  };
  reader.onerror = () => (localError.value = props.typeMessage);
  reader.readAsDataURL(file);
}
</script>

<style scoped>
.eui-image-field {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: var(--eui-space-1) var(--eui-space-3);
}
.eui-image-field__preview {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  width: 96px;
  height: 48px;
  padding: var(--eui-space-1);
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
  background: var(--eui-raised);
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
}
.eui-image-field__preview--empty {
  justify-content: center;
  border-style: dashed;
}
.eui-image-field__preview img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  object-position: left center;
}
.eui-image-field__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--eui-space-1);
}
.eui-image-field__error {
  grid-column: 1 / -1;
  color: var(--eui-danger);
  font-size: var(--eui-font-size-small);
}
</style>

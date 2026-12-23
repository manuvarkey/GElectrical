<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- What the mouse and keys do while an element is inserted, pasted or moved
     (ADR 0067), and the insert-time properties of a new element (B03). It is
     drawn over the drawing, so it shows whatever the side panels show. -->
<template>
  <DrawingPanel v-model:open="modePanelOpen" :title="title" data-testid="mode-panel">
    <template #actions>
      <button type="button" class="drawing-panel__button" data-testid="mode-cancel" @click="emit('cancel')">
        Cancel
      </button>
    </template>
    <table class="eui-table eui-table--plain mode-panel__keys" aria-label="Mouse and keys">
      <tbody>
        <tr v-for="[keys, text] in shortcuts" :key="keys">
          <td class="mode-panel__key">
            <kbd class="eui-kbd">{{ keys }}</kbd>
          </td>
          <td>{{ text }}</td>
        </tr>
      </tbody>
    </table>
    <template v-if="insert?.fields.length">
      <h3 class="mode-panel__subtitle">Properties</h3>
      <EuiPropertyInspector
        :images="images"
        :fields="insert.fields"
        :values="insert.values"
        :errors="insert.errors"
        :label="`Insert properties of ${insert.name}`"
        data-testid="insert-properties"
        @change="onChange"
        @keydown.enter="onEnter"
      />
    </template>
  </DrawingPanel>
</template>

<script lang="ts">
import { ref } from "vue";
import type { EuiFieldChange, EuiFieldSchema, EuiFieldValue } from "@kavilgroup/engineering-ui";

export interface InsertProperties {
  name: string;
  fields: EuiFieldSchema[];
  values: Record<string, EuiFieldValue>;
  errors: Record<string, string>;
}

/** Shared by all insertions: a panel the user collapsed stays collapsed. */
const modePanelOpen = ref(true);
</script>

<script setup lang="ts">
import { EuiPropertyInspector } from "@kavilgroup/engineering-ui/inspectors";
import DrawingPanel from "./DrawingPanel.vue";

const props = withDefaults(
  defineProps<{
    title: string;
    /** Mouse actions and keys of the mode, one per line. */
    shortcuts: [keys: string, text: string][];
    /** Properties of the element being inserted; null while pasting or moving. */
    insert?: InsertProperties | null;
    images?: Record<string, string>;
  }>(),
  { insert: null, images: () => ({}) },
);
const emit = defineEmits<{
  cancel: [];
  "insert-change": [EuiFieldChange];
  /** A property was entered: the keys act on the drawing again. */
  done: [];
}>();

/** A choice from a list or a check box is complete with the click. A text is
 *  not: it is also committed when Tab moves on to the next field. */
function onChange(change: EuiFieldChange) {
  emit("insert-change", change);
  const field = props.insert?.fields.find((item) => item.code === change.code);
  if (field?.selection_list?.length || field?.type === "bool") setTimeout(() => emit("done"));
}

/** Enter in a text or number field, after the field has committed it. Enter on a list opens the list. */
function onEnter(event: KeyboardEvent) {
  const field = event.target as HTMLElement;
  if (field.tagName === "INPUT" && field.getAttribute("role") !== "combobox") emit("done");
}
</script>

<style scoped>
.mode-panel__keys td {
  padding-left: 0;
  vertical-align: top;
}
.mode-panel__key {
  width: 1%;
  white-space: nowrap;
}
.mode-panel__subtitle {
  margin: var(--eui-space-2) 0 var(--eui-space-1);
  font-size: var(--eui-font-size-small);
  font-weight: 600;
  line-height: var(--eui-line-height);
}
</style>

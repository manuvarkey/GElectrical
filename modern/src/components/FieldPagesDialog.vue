<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Settings pages of fields (legacy FieldViewDialog): project settings (A10)
     and program settings (A11). Changes stay in the dialog until Apply, which
     sends all of them in one command; Python validates all of them first, so
     a rejected value changes nothing and every typed value stays with the
     backend message. -->
<template>
  <EuiDialog
    :model-value="!!pages"
    :title="title"
    :width="680"
    :busy="busy"
    @update:model-value="(open) => !open && emit('close')"
  >
    <template v-if="$slots.description" #description><slot name="description" /></template>
    <div v-if="pages" class="pages">
      <QTabs v-model="page" dense align="left" no-caps class="pages__tabs" :aria-label="`${title} pages`">
        <QTab v-for="name in pageNames" :key="name" :name="name" :label="name" />
      </QTabs>
      <div class="pages__body">
        <slot name="page-before" :page="page" />
        <EuiPropertyInspector
          v-if="pages[page]"
          :fields="pages[page]!.fields"
          :values="values"
          :errors="errors[page] ?? {}"
          :label="`${title} – ${page}`"
          :font-families="fontFamilies"
          :font-defaults="fontDefaults"
          :data-testid="`page-${page}`"
          @change="change"
          @edit="emit('edit', page, $event)"
        />
      </div>
    </div>
    <template #actions>
      <QBtn flat no-caps label="Cancel" :disable="busy" @click="emit('close')" />
      <QBtn
        unelevated
        no-caps
        color="primary"
        label="Apply"
        :loading="busy"
        :disable="!dirty"
        data-testid="pages-apply"
        @click="emit('apply', pending)"
      />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { QBtn, QTab, QTabs } from "quasar";
import type { EuiFieldChange, EuiFieldValue } from "@kavilgroup/engineering-ui";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiPropertyInspector } from "@kavilgroup/engineering-ui/inspectors";
import type { FieldPage } from "../services/types";

export type PageValues = Record<string, Record<string, EuiFieldValue>>;

const props = withDefaults(
  defineProps<{
    title: string;
    pages: Record<string, FieldPage> | null;
    /** Backend messages: `{page: {code: message}}`. */
    errors?: Record<string, Record<string, string>>;
    busy?: boolean;
    /** Counts as a change (for example a theme choice outside the pages). */
    extraDirty?: boolean;
    /** Font families of font fields (A11: installed and bundled fonts). */
    fontFamilies?: string[];
    /** Font fields that may use the default font: code -> caption of that choice. */
    fontDefaults?: Record<string, string>;
  }>(),
  { errors: () => ({}), busy: false, extraDirty: false },
);
const emit = defineEmits<{
  close: [];
  apply: [values: PageValues];
  edit: [page: string, code: string];
}>();

const page = ref("");
const pending = ref<PageValues>({});
const pageNames = computed(() => Object.keys(props.pages ?? {}));
const dirty = computed(() => props.extraDirty || Object.values(pending.value).some((v) => Object.keys(v).length));

watch(
  () => props.pages,
  (pages, previous) => {
    if (!pages) return;
    if (!previous) {
      pending.value = {};
      page.value = Object.keys(pages)[0] ?? "";
    }
  },
  { immediate: true },
);

const values = computed<Record<string, EuiFieldValue>>(() => ({
  ...(props.pages?.[page.value]?.values ?? {}),
  ...(pending.value[page.value] ?? {}),
}));

function change(event: EuiFieldChange) {
  pending.value = {
    ...pending.value,
    [page.value]: { ...(pending.value[page.value] ?? {}), [event.code]: event.value },
  };
}

defineExpose({ reset: () => (pending.value = {}) });
</script>

<style scoped>
.pages {
  display: flex;
  flex-direction: column;
  height: min(60vh, 480px);
}
.pages__tabs {
  flex: none;
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
}
.pages__body {
  flex: 1;
  min-height: 0;
  overflow: auto;
}
</style>

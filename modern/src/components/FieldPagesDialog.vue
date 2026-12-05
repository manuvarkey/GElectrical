<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Settings pages of fields (legacy FieldViewDialog): project settings (A10)
     and program settings (A11), in the settings layout of EngineeringUI: a
     rail of pages with their changed counts, a search over all pages and a
     "Changed" filter. Fields that differ from their defaults (from Python)
     are marked and can be reset. Changes stay in the dialog until Apply,
     which sends all of them in one command; Python validates all of them
     first, so a rejected value changes nothing and every typed value stays
     with the backend message. -->
<template>
  <EuiDialog
    :model-value="!!pages"
    :title="title"
    :width="900"
    :height="620"
    :busy="busy"
    @update:model-value="(open) => !open && emit('close')"
  >
    <template v-if="$slots.description" #description><slot name="description" /></template>
    <div v-if="pages" class="pages">
      <EuiSettingsLayout
        v-model:page="page"
        v-model:query="query"
        v-model:changed-only="changedOnly"
        :pages="railPages"
        :changed-count="changedTotal"
        :empty="!groups.length"
        :label="title"
      >
        <section
          v-for="group in groups"
          :key="group.page"
          class="pages__group"
          :data-testid="`page-group-${group.page}`"
        >
          <h3 v-if="filtering" class="pages__group-title">{{ pageLabel(group.page) }}</h3>
          <header v-else class="pages__intro">
            <span class="pages__intro-icon"><EuiIcon :name="meta(group.page).icon" :size="20" /></span>
            <span class="pages__intro-text">
              <span class="pages__intro-title">{{ pageLabel(group.page) }}</span>
              <span v-if="meta(group.page).description" class="pages__intro-description">{{
                meta(group.page).description
              }}</span>
            </span>
            <button
              v-if="pageChanged(group.page)"
              type="button"
              class="eui-plain-button pages__reset"
              data-testid="pages-reset"
              @click="resetPage(group.page)"
            >
              <EuiIcon name="undo" :size="14" />Reset page
            </button>
          </header>
          <slot v-if="group.custom" name="page-custom" :page="group.page" :values-of="valuesOf" />
          <slot
            v-if="!filtering && !group.custom"
            name="page-before"
            :page="group.page"
            :values="valuesOf(group.page)"
          />
          <EuiPropertyInspector
            v-if="!group.custom"
            :fields="group.fields"
            :values="valuesOf(group.page)"
            :defaults="pages[group.page]?.defaults"
            :errors="errors[group.page] ?? {}"
            :label="`${title} – ${group.page}`"
            :font-families="fontFamilies"
            :font-defaults="fontDefaults"
            :image-max-bytes="imageMaxBytes"
            :data-testid="`page-${group.page}`"
            @change="change(group.page, $event)"
            @edit="emit('edit', group.page, $event)"
          />
        </section>
      </EuiSettingsLayout>
    </div>
    <template #actions>
      <span class="pages__pending" role="status">{{ pendingText }}</span>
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
import { QBtn } from "quasar";
import type { EuiFieldChange, EuiFieldValue, EuiIconName } from "@kavilgroup/engineering-ui";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import { EuiDialog, EuiSettingsLayout } from "@kavilgroup/engineering-ui/dialogs";
import { EuiPropertyInspector } from "@kavilgroup/engineering-ui/inspectors";
import type { FieldPage, FieldSchema } from "../services/types";

export type PageValues = Record<string, Record<string, EuiFieldValue>>;
export interface PageMeta {
  icon?: EuiIconName;
  description?: string;
}
/** Page without fields from Python; the host renders it (slot `page-custom`). */
export interface ExtraPage extends PageMeta {
  id: string;
  label: string;
}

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
    /** Icon and one-line description of each page. */
    pageMeta?: Record<string, PageMeta>;
    /** Pages rendered by the host (slot `page-custom`) in place of their fields; left out of searches. */
    customPages?: string[];
    /** Pages after the field pages, rendered by the host (slot `page-custom`). */
    extraPages?: ExtraPage[];
    /** Changed counts of the host's pages (rail badges). */
    customChanged?: Record<string, number>;
    /** Largest file of image fields in bytes (checked again by Python). */
    imageMaxBytes?: number;
  }>(),
  {
    errors: () => ({}),
    busy: false,
    extraDirty: false,
    pageMeta: () => ({}),
    customPages: () => [],
    extraPages: () => [],
    customChanged: () => ({}),
    imageMaxBytes: 384 * 1024,
  },
);
const emit = defineEmits<{
  close: [];
  apply: [values: PageValues];
  edit: [page: string, code: string];
}>();

const page = ref("");
const query = ref("");
const changedOnly = ref(false);
const pending = ref<PageValues>({});
const pageNames = computed(() => [...Object.keys(props.pages ?? {}), ...props.extraPages.map((extra) => extra.id)]);
const custom = (name: string) =>
  props.customPages.includes(name) || props.extraPages.some((extra) => extra.id === name);
const pendingCount = computed(() => Object.values(pending.value).reduce((n, v) => n + Object.keys(v).length, 0));
const dirty = computed(() => props.extraDirty || pendingCount.value > 0);
const filtering = computed(() => !!query.value.trim() || changedOnly.value);
const pendingText = computed(() =>
  pendingCount.value ? `${pendingCount.value} unapplied change${pendingCount.value === 1 ? "" : "s"}` : "",
);

watch(
  () => props.pages,
  (pages, previous) => {
    if (!pages) return;
    if (!previous) {
      pending.value = {};
      query.value = "";
      changedOnly.value = false;
      page.value = Object.keys(pages)[0] ?? "";
    }
  },
  { immediate: true },
);

function meta(name: string): Required<Pick<PageMeta, "icon">> & PageMeta {
  const extra = props.extraPages.find((page) => page.id === name);
  return { icon: "settings", ...extra, ...props.pageMeta[name] };
}

function pageLabel(name: string) {
  return props.extraPages.find((page) => page.id === name)?.label ?? name;
}

function valuesOf(name: string): Record<string, EuiFieldValue> {
  return { ...(props.pages?.[name]?.values ?? {}), ...(pending.value[name] ?? {}) };
}

/** Visible fields of a page that differ from their defaults. */
function changedFields(name: string): FieldSchema[] {
  const data = props.pages?.[name];
  if (!data?.defaults || custom(name)) return [];
  const values = valuesOf(name);
  return data.fields.filter(
    (field) =>
      field.type !== "heading" &&
      field.enabled !== false &&
      field.code in data.defaults! &&
      !sameValue(values[field.code], data.defaults![field.code]),
  );
}

/** Values equal as shown: numbers also when one of them is number text (as typed). */
function sameValue(a: EuiFieldValue | undefined, b: EuiFieldValue | undefined): boolean {
  if (typeof a === "number" || typeof b === "number") {
    const x = typeof a === "string" ? Number(a.trim() || NaN) : a;
    const y = typeof b === "string" ? Number(b.trim() || NaN) : b;
    if (typeof x === "number" && typeof y === "number") return x === y;
  }
  return (a ?? "") === (b ?? "");
}

function pageChanged(name: string) {
  return changedFields(name).some((field) => field.editable !== false);
}

const railPages = computed(() =>
  pageNames.value.map((name) => ({
    id: name,
    label: pageLabel(name),
    icon: meta(name).icon,
    changed: custom(name) ? (props.customChanged[name] ?? 0) : changedFields(name).length,
  })),
);
const changedTotal = computed(() => railPages.value.filter((p) => !custom(p.id)).reduce((n, p) => n + p.changed, 0));

const groups = computed(() => {
  if (!props.pages) return [];
  if (!filtering.value) {
    if (custom(page.value)) return [{ page: page.value, fields: [], custom: true }];
    return props.pages[page.value]
      ? [{ page: page.value, fields: props.pages[page.value]!.fields, custom: false }]
      : [];
  }
  const text = query.value.trim().toLowerCase();
  return pageNames.value
    .filter((name) => !custom(name))
    .map((name) => {
      const changed = changedOnly.value ? new Set(changedFields(name).map((f) => f.code)) : null;
      const fields = props.pages![name]!.fields.filter(
        (field) =>
          field.type !== "heading" &&
          field.enabled !== false &&
          (!text || field.caption.toLowerCase().includes(text) || name.toLowerCase().includes(text)) &&
          (!changed || changed.has(field.code)),
      );
      return { page: name, fields, custom: false };
    })
    .filter((group) => group.fields.length);
});

function change(name: string, event: EuiFieldChange) {
  const stored = props.pages?.[name]?.values ?? {};
  const next = { ...(pending.value[name] ?? {}) };
  // Back to the stored value: no longer a change
  if (sameValue(stored[event.code], event.value)) delete next[event.code];
  else next[event.code] = event.value;
  pending.value = { ...pending.value, [name]: next };
}

function resetPage(name: string) {
  const defaults = props.pages?.[name]?.defaults ?? {};
  for (const field of changedFields(name)) {
    if (field.editable === false) continue;
    const value = defaults[field.code];
    change(name, { code: field.code, value: typeof value === "boolean" ? value : String(value ?? "") });
  }
}

defineExpose({
  reset: () => (pending.value = {}),
  /** Shows a page (clears a search or filter). */
  showPage(name: string) {
    query.value = "";
    changedOnly.value = false;
    page.value = name;
  },
});
</script>

<style scoped>
.pages {
  display: flex;
  flex-direction: column;
  height: calc(100% + 2 * var(--eui-space-5));
  margin: calc(-1 * var(--eui-space-5)) calc(-1 * var(--eui-space-6));
}
.pages__group + .pages__group {
  margin-top: var(--eui-space-3);
}
.pages__group-title {
  position: sticky;
  top: 0;
  z-index: 1;
  margin: 0;
  padding: var(--eui-space-3) var(--eui-space-6) var(--eui-space-1);
  background: var(--eui-panel);
  font-size: var(--eui-font-size-small);
  font-weight: 600;
  letter-spacing: 0.03em;
  text-transform: uppercase;
  color: var(--eui-text-muted);
}
.pages__intro {
  display: flex;
  align-items: center;
  gap: var(--eui-space-4);
  margin: var(--eui-space-4) var(--eui-space-6) var(--eui-space-2);
  padding: var(--eui-space-3) var(--eui-space-4);
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius-large);
  background: var(--eui-raised);
}
.pages__intro-icon {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border-radius: var(--eui-radius-large);
  background: var(--eui-accent-soft);
  color: var(--eui-icon-accent);
}
.pages__intro-text {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
}
.pages__intro-title {
  font-size: var(--eui-font-size-heading);
  font-weight: 600;
}
.pages__intro-description {
  color: var(--eui-text-muted);
}
.pages__reset {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: var(--eui-space-2);
  padding: var(--eui-space-1) var(--eui-space-3);
  border-radius: var(--eui-radius);
  color: var(--eui-text-muted);
}
.pages__reset:hover {
  background: var(--eui-hover);
  color: var(--eui-text);
}
.pages__pending {
  flex: 1;
  align-self: center;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
}
</style>

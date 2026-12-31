<!--
  SPDX-License-Identifier: MIT
  Copyright (c) 2026 Manu Varkey

  Schema-driven property inspector. Renders one row per visible field from
  `fields` (backend FieldSchema shape) with values from `values`, and emits
  `change` with the committed text or value, and `edit` for fields edited
  elsewhere (graph, data and path fields: the host opens its editor). It never
  validates: messages in `errors` come from the host and keep the typed text
  visible. A field with `click_to_edit_message` shows the message until it is
  clicked. `field-actions` replaces the edit button of a field (or adds to
  its selector) with icon buttons that emit `action` with the field code
  and action id. The `field-after` slot adds host content under a field (for
  example a preview). Font fields get a family list and a size when the host
  passes `font-families`; selection lists show their images when the host
  passes `images` (URL by image name). A field with a `message` shows it below
  the control, and a field of type `drawing` is a read-only drawing. A field of
  type `table` is a table of rows: it emits `rows` with all of them after each
  edit, and takes the errors of its cells as `code[row].column`. With `defaults` a field whose value
  differs from its default has a marker and a reset button that emits
  `change` with the default value. Keyboard: Tab
  moves between fields, Enter commits, Escape reverts, Space toggles a check
  box, Alt+Down or Enter opens a selector.
-->
<template>
  <section ref="root" class="eui-inspector" :aria-label="label">
    <div v-if="filterable" class="eui-search eui-inspector__filter">
      <label :for="`${uid}-filter`" class="eui-visually-hidden">{{ filterLabel }}</label>
      <EuiIcon name="search" :size="14" />
      <input
        :id="`${uid}-filter`"
        v-model="filter"
        class="eui-inspector__filter-input"
        type="search"
        :placeholder="filterLabel"
        autocomplete="off"
      />
    </div>
    <p v-if="!rows.length" class="eui-inspector__empty">{{ filter ? noMatchLabel : emptyLabel }}</p>
    <div v-else class="eui-inspector__grid" :class="{ 'eui-inspector__grid--defaults': !!defaults }">
      <template v-for="row in rows" :key="row.field.code">
        <h3 v-if="row.field.type === 'heading'" class="eui-inspector__heading">{{ row.field.caption }}</h3>
        <div
          v-else-if="row.field.type === 'drawing'"
          class="eui-inspector__after"
          :data-field="row.field.code"
          :data-tooltip-heading="row.field.tooltip ? row.field.caption : undefined"
          :data-tooltip="row.field.tooltip || undefined"
        >
          <EuiDrawing v-if="row.field.drawing" :drawing="row.field.drawing" />
          <EuiVerdict v-if="row.field.message" class="eui-inspector__message" :status="row.field.message.status">
            {{ row.field.message.text }}
          </EuiVerdict>
        </div>
        <div v-else-if="row.field.type === 'table'" class="eui-inspector__after" :data-field="row.field.code">
          <InspectorTableField
            v-if="row.field.table"
            :id="row.id"
            :code="row.field.code"
            :caption="row.field.caption"
            :table="row.field.table"
            :readonly="row.readonly"
            :errors="errors"
            @rows="emit('rows', row.field.code, $event)"
          />
          <EuiVerdict v-if="row.field.message" class="eui-inspector__message" :status="row.field.message.status">
            {{ row.field.message.text }}
          </EuiVerdict>
        </div>
        <template v-else>
          <component
            :is="row.kind === 'action' ? 'span' : 'label'"
            :id="`${row.id}-label`"
            class="eui-inspector__caption"
            :class="{
              'eui-inspector__caption--error': !!errors[row.field.code],
              'eui-inspector__caption--changed': row.changed,
            }"
            :for="row.kind === 'action' ? undefined : row.id"
            :data-tooltip="row.field.tooltip || (row.field.caption.length > CLAMP_HINT ? row.field.caption : undefined)"
          >
            <span v-if="row.changed" class="eui-inspector__changed" aria-hidden="true" /><span
              class="eui-inspector__caption-text"
              >{{ row.field.caption }}</span
            ><span v-if="row.changed" class="eui-visually-hidden"> ({{ changedLabel }})</span
            ><span v-if="row.field.unit" class="eui-visually-hidden"> ({{ row.field.unit }})</span>
          </component>
          <div
            class="eui-inspector__control"
            :data-field="row.field.code"
            :data-tooltip="row.field.tooltip || undefined"
            :data-tooltip-heading="row.field.tooltip || row.images ? row.field.caption : undefined"
            :data-tooltip-image="row.images ? imageOf(row, stringValue(row.field.code)) : undefined"
          >
            <QBtn
              v-if="row.locked"
              class="eui-compact eui-inspector__reveal"
              flat
              no-caps
              :label="row.field.click_to_edit_message ?? ''"
              :aria-label="`${row.field.click_to_edit_message} – ${row.field.caption}`"
              :disable="row.readonly"
              @click="revealed.add(row.field.code)"
            />
            <EuiNumberInput
              v-else-if="row.kind === 'number'"
              :id="row.id"
              :model-value="numberValue(row.field.code)"
              :unit="row.field.unit"
              :decimal="row.field.type === 'int' ? 0 : row.field.decimal"
              :readonly="row.readonly"
              :error="errors[row.field.code]"
              :mixed="row.mixed"
              :mixed-placeholder="mixedLabel"
              @commit="emit('change', { code: row.field.code, value: $event.text, number: $event.value })"
            />
            <div v-else-if="row.kind === 'select' && row.actions" class="eui-inspector__action">
              <QSelect
                class="eui-compact eui-inspector__select"
                dense
                outlined
                options-dense
                hide-bottom-space
                :transition-duration="LIST_ANIMATION"
                :for="row.id"
                :model-value="row.mixed ? null : stringValue(row.field.code)"
                :options="options(row.field)"
                emit-value
                map-options
                :placeholder="row.mixed ? mixedLabel : undefined"
                :readonly="row.readonly"
                :error="!!errors[row.field.code]"
                :error-message="errors[row.field.code]"
                @update:model-value="selectChange(row.field, $event)"
              />
              <span class="eui-inspector__actions" role="group" :aria-label="`${row.field.caption} actions`">
                <button
                  v-for="action in row.actions"
                  :key="action.id"
                  type="button"
                  class="eui-plain-button eui-inspector__action-button"
                  :aria-label="`${action.label} – ${row.field.caption}`"
                  :data-tooltip-heading="action.label"
                  :data-tooltip="action.tooltip || action.label"
                  :data-action="action.id"
                  :disabled="action.disabled"
                  @click="emit('action', row.field.code, action.id)"
                >
                  <EuiIcon :name="action.icon" :size="16" />
                </button>
              </span>
            </div>
            <QSelect
              v-else-if="row.kind === 'select'"
              class="eui-compact eui-inspector__select"
              dense
              outlined
              options-dense
              hide-bottom-space
              :transition-duration="LIST_ANIMATION"
              :for="row.id"
              :model-value="row.mixed ? null : stringValue(row.field.code)"
              :options="options(row.field)"
              emit-value
              map-options
              :placeholder="row.mixed ? mixedLabel : undefined"
              :readonly="row.readonly"
              :error="!!errors[row.field.code]"
              :error-message="errors[row.field.code]"
              :popup-content-style="row.images ? imageMenuStyle : undefined"
              @update:model-value="selectChange(row.field, $event)"
            >
              <template v-if="row.images" #option="scope">
                <QItem v-bind="scope.itemProps" class="eui-inspector__image-option">
                  <QItemSection avatar>
                    <img
                      v-if="row.images[scope.index]"
                      class="eui-inspector__image"
                      :src="row.images[scope.index]"
                      alt=""
                    />
                  </QItemSection>
                  <QItemSection>{{ scope.opt.label }}</QItemSection>
                </QItem>
              </template>
              <template v-if="row.images" #selected-item="scope">
                <span class="eui-inspector__image-selected">
                  <img
                    v-if="imageOf(row, scope.opt.value)"
                    class="eui-inspector__image"
                    :src="imageOf(row, scope.opt.value)"
                    alt=""
                  />
                  <span class="eui-inspector__image-label" :style="imageLabelStyle(scope.opt.label)">{{
                    scope.opt.label
                  }}</span>
                </span>
              </template>
            </QSelect>
            <InspectorFontField
              v-else-if="row.kind === 'font'"
              :id="row.id"
              :model-value="stringValue(row.field.code)"
              :families="fontFamilies ?? []"
              :default-label="fontDefaults?.[row.field.code]"
              :readonly="row.readonly"
              :error="errors[row.field.code]"
              :mixed="row.mixed"
              :mixed-placeholder="mixedLabel"
              @commit="emit('change', { code: row.field.code, value: $event })"
            />
            <InspectorImageField
              v-else-if="row.kind === 'image'"
              :id="row.id"
              :model-value="stringValue(row.field.code)"
              :caption="row.field.caption"
              :readonly="row.readonly"
              :error="errors[row.field.code]"
              :mixed="row.mixed"
              :mixed-placeholder="mixedLabel"
              :max-bytes="imageMaxBytes"
              @commit="emit('change', { code: row.field.code, value: $event })"
            />
            <input
              v-else-if="row.kind === 'check'"
              :id="row.id"
              class="eui-inspector__check"
              type="checkbox"
              :checked="!row.mixed && Boolean(values[row.field.code])"
              :indeterminate="row.mixed"
              :disabled="row.readonly"
              :aria-invalid="errors[row.field.code] ? 'true' : undefined"
              @change="emit('change', { code: row.field.code, value: ($event.target as HTMLInputElement).checked })"
            />
            <div v-else-if="row.kind === 'action'" class="eui-inspector__action">
              <span class="eui-inspector__value" :data-tooltip="stringValue(row.field.code) || undefined">{{
                row.mixed ? mixedLabel : stringValue(row.field.code)
              }}</span>
              <span
                v-if="row.actions"
                class="eui-inspector__actions"
                role="group"
                :aria-label="`${row.field.caption} actions`"
              >
                <button
                  v-for="action in row.actions"
                  :key="action.id"
                  type="button"
                  class="eui-plain-button eui-inspector__action-button"
                  :aria-label="`${action.label} – ${row.field.caption}`"
                  :data-tooltip-heading="action.label"
                  :data-tooltip="action.tooltip || action.label"
                  :data-action="action.id"
                  :disabled="action.disabled"
                  @click="emit('action', row.field.code, action.id)"
                >
                  <EuiIcon :name="action.icon" :size="16" />
                </button>
              </span>
              <QBtn
                v-else
                class="eui-compact"
                flat
                no-caps
                :label="row.field.type === 'path' ? openLabel : editLabel"
                :aria-label="`${row.field.type === 'path' ? openLabel : editLabel} ${row.field.caption}`"
                :aria-describedby="`${row.id}-label`"
                :disable="row.readonly && row.field.type !== 'path'"
                @click="emit('edit', row.field.code)"
              />
            </div>
            <InspectorTextField
              v-else
              :id="row.id"
              :model-value="stringValue(row.field.code)"
              :multiline="row.field.type === 'multiline_str'"
              :readonly="row.readonly"
              :error="errors[row.field.code]"
              :mixed="row.mixed"
              :mixed-placeholder="mixedLabel"
              @commit="emit('change', { code: row.field.code, value: $event })"
            />
            <div v-if="errors[row.field.code] && row.kind === 'check'" class="eui-inspector__error" role="alert">
              {{ errors[row.field.code] }}
            </div>
          </div>
          <span v-if="defaults" class="eui-inspector__reset-cell">
            <button
              v-if="row.changed && !row.readonly"
              type="button"
              class="eui-plain-button eui-inspector__reset"
              :aria-label="`${resetLabel} – ${row.field.caption}`"
              :data-tooltip="`${resetLabel}: ${defaultText(row.field)}`"
              data-action="reset"
              @click="reset(row.field.code)"
            >
              <EuiIcon name="undo" :size="14" />
            </button>
          </span>
          <EuiVerdict
            v-if="row.field.message"
            class="eui-inspector__after eui-inspector__message"
            :data-message="row.field.code"
            :status="row.field.message.status"
          >
            {{ row.field.message.text }}
          </EuiVerdict>
          <div v-if="$slots['field-after']" class="eui-inspector__after">
            <slot name="field-after" :field="row.field" />
          </div>
        </template>
      </template>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, useId, watch } from "vue";
import { QBtn, QItem, QItemSection, QSelect } from "quasar";
import EuiIcon from "../icons/EuiIcon.vue";
import EuiNumberInput from "../controls/EuiNumberInput.vue";
import EuiVerdict from "../controls/EuiVerdict.vue";
import EuiDrawing from "../drawing/EuiDrawing.vue";
import InspectorFontField from "./InspectorFontField.vue";
import InspectorImageField from "./InspectorImageField.vue";
import InspectorTableField from "./InspectorTableField.vue";
import InspectorTextField from "./InspectorTextField.vue";
import type { EuiFieldAction, EuiFieldChange, EuiFieldSchema, EuiFieldValue, EuiTableRow } from "./types";

export interface EuiPropertyInspectorProps {
  fields: EuiFieldSchema[];
  values: Record<string, EuiFieldValue | undefined>;
  /** Host validation messages by field code. */
  errors?: Record<string, string>;
  /** Codes whose values differ across a multiple selection. */
  mixed?: string[];
  /** Shows every field read-only. */
  readonly?: boolean;
  /** Shows a caption filter above the fields. */
  filterable?: boolean;
  label?: string;
  filterLabel?: string;
  emptyLabel?: string;
  noMatchLabel?: string;
  mixedLabel?: string;
  editLabel?: string;
  /** Button label of path fields. */
  openLabel?: string;
  /** Font families offered by font fields (without it they are text fields). */
  fontFamilies?: string[];
  /** Font fields that may have no family, by code: caption of that choice (for example "System font"). */
  fontDefaults?: Record<string, string>;
  /** Image URLs by name for `selection_images` of selection lists. */
  images?: Record<string, string>;
  /** Icon buttons by field code, in place of the edit button (or next to a selector). */
  fieldActions?: Record<string, EuiFieldAction[]>;
  /** Largest file accepted by image fields, in bytes (0: no limit; the host validates). */
  imageMaxBytes?: number;
  /** Default values by field code: changed fields get a marker and a reset button. */
  defaults?: Record<string, EuiFieldValue>;
  /** Label of the reset button (followed by the default value in its tooltip). */
  resetLabel?: string;
  /** Screen reader text of the changed marker. */
  changedLabel?: string;
}

/**
 * Lists open and close at once (ms). Quasar holds back a focus request while a list is moving. If a list was opened
 * again during that time, the request ran later and took the focus from where the user had gone on, so that
 * shortcuts such as Ctrl+C did nothing.
 */
const LIST_ANIMATION = 0;

const props = withDefaults(defineProps<EuiPropertyInspectorProps>(), {
  errors: () => ({}),
  mixed: () => [],
  readonly: false,
  filterable: false,
  label: "Properties",
  filterLabel: "Filter properties",
  emptyLabel: "No properties",
  noMatchLabel: "No matching properties",
  mixedLabel: "Multiple values",
  editLabel: "Edit…",
  openLabel: "Open",
  imageMaxBytes: 0,
  resetLabel: "Reset to default",
  changedLabel: "changed",
});
const emit = defineEmits<{
  change: [change: EuiFieldChange];
  edit: [code: string];
  action: [code: string, id: string];
  /** All rows of a table field after one edit, with the editable columns. */
  rows: [code: string, rows: EuiTableRow[]];
}>();

const uid = useId();
const filter = ref("");

/*
 * Lists with images keep the width of the value column, widened only as far
 * as needed to keep the image left of the text (which wraps), instead of
 * growing to the longest entry.
 */
const IMAGE_MENU_MIN_WIDTH = 280;
const root = ref<HTMLElement | null>(null);
const controlWidth = ref(0);
let resizeObserver: ResizeObserver | null = null;
function measureControls() {
  const control = root.value?.querySelector(".eui-inspector__control");
  controlWidth.value = control ? control.getBoundingClientRect().width : 0;
}
onMounted(() => {
  measureControls();
  if (typeof ResizeObserver === "undefined" || !root.value) return;
  resizeObserver = new ResizeObserver(measureControls);
  resizeObserver.observe(root.value);
});
onBeforeUnmount(() => resizeObserver?.disconnect());
const imageMenuStyle = computed(() => {
  const width = `${Math.max(Math.round(controlWidth.value), IMAGE_MENU_MIN_WIDTH)}px`;
  return { width, maxWidth: width };
});

type RowKind = "number" | "select" | "check" | "action" | "font" | "image" | "text";

function kindOf(field: EuiFieldSchema): RowKind {
  if (field.selection_list?.length) return "select";
  if (field.type === "font" && props.fontFamilies?.length) return "font";
  if (field.type === "int" || field.type === "float") return "number";
  if (field.type === "bool") return "check";
  if (field.type === "image") return "image";
  if (field.type === "graph" || field.type === "data" || field.type === "path") return "action";
  return "text";
}

/** Fields revealed after their click-to-edit message; cleared when the field set changes. */
const revealed = reactive(new Set<string>());
watch(
  () => props.fields,
  () => revealed.clear(),
);

function options(field: EuiFieldSchema): { label: string; value: string }[] {
  return (field.selection_list ?? []).map((entry) =>
    typeof entry === "object" && entry !== null
      ? { label: entry.caption, value: entry.value }
      : { label: String(entry), value: String(entry) },
  );
}

const rows = computed(() => {
  const query = filter.value.trim().toLowerCase();
  const enabled = props.fields.filter((field) => field.enabled !== false);
  // A heading shows only when a visible field follows it before the next heading
  const visible = enabled.filter(
    (field, index) => field.type !== "heading" || (enabled[index + 1] && enabled[index + 1]!.type !== "heading"),
  );
  const matched = query
    ? visible.filter((field) => field.type !== "heading" && field.caption.toLowerCase().includes(query))
    : visible;
  return matched.map((field) => ({
    field,
    kind: kindOf(field),
    id: `${uid}-${field.code}`,
    readonly: props.readonly || field.editable === false,
    mixed: props.mixed.includes(field.code),
    locked: !!field.click_to_edit_message && !revealed.has(field.code),
    images: selectionImages(field),
    actions: props.fieldActions?.[field.code]?.length ? props.fieldActions[field.code]! : null,
    changed: isChanged(field),
  }));
});

/** Values equal as shown: numbers also when one of them is number text. */
function sameValue(a: EuiFieldValue | undefined, b: EuiFieldValue | undefined): boolean {
  if (typeof a === "number" || typeof b === "number") {
    const x = typeof a === "string" ? Number(a.trim() || NaN) : a;
    const y = typeof b === "string" ? Number(b.trim() || NaN) : b;
    if (typeof x === "number" && typeof y === "number") return x === y;
  }
  return (a ?? "") === (b ?? "");
}

/** The value differs from the default given by the host. */
function isChanged(field: EuiFieldSchema): boolean {
  if (!props.defaults || !(field.code in props.defaults) || props.mixed.includes(field.code)) return false;
  return !sameValue(props.values[field.code], props.defaults[field.code]);
}

/** A choice of a selector; int and float fields also carry the parsed number, bool fields emit a boolean. */
function selectChange(field: EuiFieldSchema, value: unknown) {
  const text = String(value ?? "");
  if (field.type === "bool") {
    emit("change", { code: field.code, value: text === "true" });
    return;
  }
  const number = field.type === "int" || field.type === "float" ? Number(text) : NaN;
  emit(
    "change",
    Number.isFinite(number) && text.trim()
      ? { code: field.code, value: text, number }
      : { code: field.code, value: text },
  );
}

/** Emits the default value as a committed change (numbers as text and parsed). */
function reset(code: string) {
  const value = props.defaults?.[code];
  if (typeof value === "number") emit("change", { code, value: String(value), number: value });
  else emit("change", { code, value: typeof value === "boolean" ? value : (value ?? "") });
}

function defaultText(field: EuiFieldSchema): string {
  const value = props.defaults?.[field.code];
  if (value === "" || value === null || value === undefined) return "(empty)";
  if (field.type === "image") return "image";
  if (typeof value === "boolean") return value ? "on" : "off";
  const option = options(field).find((entry) => entry.value === String(value));
  return option ? option.label : String(value);
}

/** Image URL per selection entry, or null when the field has no images the host provided. */
function selectionImages(field: EuiFieldSchema): (string | undefined)[] | null {
  const names = field.selection_images;
  if (!names?.length || !props.images || !field.selection_list?.length) return null;
  const urls = field.selection_list.map((_entry, index) => {
    const name = names[index];
    return name ? props.images![name] : undefined;
  });
  return urls.some(Boolean) ? urls : null;
}

/**
 * Beside the image the caption needs about a quarter of its length per line
 * to stay within four lines; where the row is narrower it wraps below the
 * image (flex-basis in ch).
 */
/** Captions longer than this may be cut at two lines; their tooltip shows them whole. */
const CLAMP_HINT = 24;

function imageLabelStyle(label: unknown) {
  const length = String(label ?? "").length;
  return { flexBasis: `${Math.max(6, Math.ceil(length / 4))}ch` };
}

function imageOf(row: { field: EuiFieldSchema; images: (string | undefined)[] | null }, value: string) {
  const index = options(row.field).findIndex((option) => option.value === value);
  return index >= 0 ? row.images?.[index] : undefined;
}

function numberValue(code: string): number | null {
  const value = props.values[code];
  return typeof value === "number" ? value : null;
}

function stringValue(code: string): string {
  const value = props.values[code];
  return value === null || value === undefined ? "" : String(value);
}
</script>

<style scoped>
/* Selection images at their own size (90 x 60 px), as in the legacy field
   view, in the list and for the selected entry; the tooltip shows the
   selected one large */
.eui-inspector__image {
  flex: none;
  width: 90px;
  height: 60px;
  object-fit: contain;
  background: #fff;
  border-radius: var(--eui-radius);
}
/* Image and text side by side; the text wraps next to the image and moves
   below it when it would take more than about four lines */
.eui-inspector__image-selected {
  padding: var(--eui-space-1) 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--eui-space-3);
  min-width: 0;
}
/* List entries as in the legacy combo box: the image in its own column and
   the text centred beside it (wrapping, as the list keeps its width), with
   padding and a faint rule between entries so neighbouring images stay apart */
.eui-inspector__image-option {
  align-items: center;
  padding: var(--eui-space-3) var(--eui-space-4);
}
.eui-inspector__image-option + .eui-inspector__image-option {
  border-top: var(--eui-border-width) solid var(--eui-border-soft);
}
.eui-inspector__image-option :deep(.q-item__section--avatar) {
  min-width: 90px;
  padding-right: var(--eui-space-5);
}
.eui-inspector__image-option :deep(.q-item__section--main) {
  min-width: 0;
  overflow-wrap: break-word;
  white-space: normal;
  line-height: 1.25;
}
.eui-inspector__image-label {
  flex-grow: 1;
  flex-shrink: 1;
  min-width: 0;
  overflow-wrap: break-word;
  white-space: normal;
  line-height: 1.25;
}
.eui-inspector {
  /* Compact rows: 30 px controls (growing with larger interface fonts) */
  --eui-control-height: max(30px, calc(1lh + 4px));
  display: flex;
  flex-direction: column;
  min-width: 0;
  color: var(--eui-text);
  background: var(--eui-panel);
}
.eui-inspector__filter {
  margin: var(--eui-space-2) var(--eui-space-6) var(--eui-space-4);
}
.eui-inspector__empty {
  margin: var(--eui-space-5) var(--eui-space-4);
  color: var(--eui-text-muted);
}
.eui-inspector__grid {
  display: grid;
  grid-template-columns: minmax(80px, 36%) minmax(0, 1fr);
  align-items: start;
  gap: var(--eui-space-1) var(--eui-space-4);
  /* Room on both sides, also next to the panel's scroll bar */
  padding: var(--eui-space-2) var(--eui-space-6) var(--eui-space-4);
}
.eui-inspector__grid--defaults {
  grid-template-columns: minmax(80px, 36%) minmax(0, 1fr) 22px;
}
.eui-inspector__reset-cell {
  display: flex;
  align-items: center;
  min-height: var(--eui-control-height);
}
.eui-inspector__reset {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  border-radius: var(--eui-radius);
  color: var(--eui-text-muted);
}
.eui-inspector__reset:hover {
  background: var(--eui-hover);
  color: var(--eui-text);
}
.eui-inspector__caption--changed {
  position: relative;
  color: var(--eui-text);
}
.eui-inspector__changed {
  flex: none;
  width: 6px;
  height: 6px;
  margin-inline-end: var(--eui-space-2);
  border-radius: 50%;
  background: var(--eui-accent);
}
.eui-inspector__heading {
  grid-column: 1 / -1;
  margin: var(--eui-space-3) 0 0;
  padding-bottom: var(--eui-space-1);
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
  font-size: var(--eui-font-size-small);
  font-weight: 600;
  color: var(--eui-text-muted);
  text-transform: uppercase;
  letter-spacing: 0.03em;
  line-height: var(--eui-line-height);
}
.eui-inspector__caption {
  display: flex;
  align-items: center;
  min-height: var(--eui-control-height);
  color: var(--eui-text-muted);
  overflow-wrap: anywhere;
}
/* Long captions stop at two lines (the tooltip has the whole caption) */
.eui-inspector__caption-text {
  display: -webkit-box;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-height: 1.25;
}
.eui-inspector__caption--error {
  color: var(--eui-danger);
}
.eui-inspector__control {
  min-width: 0;
}
.eui-inspector__check {
  width: 16px;
  height: 16px;
  margin: calc((var(--eui-control-height) - 16px) / 2) 0;
  accent-color: var(--eui-accent-fill);
}
.eui-inspector__check:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: 2px;
}
.eui-inspector__action {
  display: flex;
  align-items: center;
  gap: var(--eui-space-3);
  min-height: var(--eui-control-height);
}
.eui-inspector__value {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.eui-inspector__action .eui-inspector__select {
  flex: 1;
  min-width: 0;
}
.eui-inspector__actions {
  display: inline-flex;
  flex: none;
  gap: var(--eui-space-1);
}
.eui-inspector__action-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: var(--eui-control-height);
  height: var(--eui-control-height);
  border: var(--eui-border-width) solid transparent;
  border-radius: var(--eui-radius);
  color: var(--eui-icon);
}
.eui-inspector__action-button:disabled {
  opacity: 0.4;
}
.eui-inspector__action-button:not(:disabled):hover {
  background: var(--eui-hover);
  border-color: var(--eui-border-soft);
}
.eui-inspector__action :deep(.q-btn) {
  color: var(--eui-accent);
}
.eui-inspector__after {
  grid-column: 1 / -1;
  min-width: 0;
}
.eui-inspector__message {
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-caption);
  /* As high as the icon, so that both are on one line */
  line-height: 18px;
}
.eui-drawing + .eui-inspector__message {
  margin-top: var(--eui-space-2);
}
.eui-inspector__reveal {
  width: 100%;
  justify-content: flex-start;
  color: var(--eui-text-muted);
  font-style: italic;
}
.eui-inspector__error {
  color: var(--eui-danger);
  font-size: var(--eui-font-size-caption);
}
</style>

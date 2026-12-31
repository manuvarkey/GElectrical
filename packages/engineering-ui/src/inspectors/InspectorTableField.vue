<!--
  SPDX-License-Identifier: MIT
  Copyright (c) 2026 Manu Varkey

  Table field of the property inspector: rows of values that the host
  describes by columns. After each edit it emits `rows` with all rows, so that
  one edit, one paste or one switch of a whole column is one step for the host.
  It never validates: the host answers with new rows or with `errors` by
  `code[row].column`. Until then the typed text stays, also when it is wrong.

  The last row is always empty: a new row is typed or pasted there. It is no
  row of the host until its numbers are filled in. A row that is switched off
  (`dims`) is grey and locked.

  The host can limit the height with the CSS property
  `--eui-table-field-height`: the rows then scroll below the headings.

  Keyboard: Tab goes through the cells and the buttons that remove a row; Enter
  goes to the next row; the up and down arrows change the row; Escape takes back
  the typed text, then the edits the host has not accepted. Rows copied in a
  spreadsheet are pasted from the current cell on.
-->
<template>
  <div class="eui-table-field" :class="{ 'eui-table-field--readonly': readonly }">
    <div class="eui-table-field__scroll">
      <table ref="tableRef" class="eui-table eui-table-field__table" :aria-labelledby="`${id}-caption`">
        <caption :id="`${id}-caption`" class="eui-table-field__caption">
          {{
            caption
          }}
        </caption>
        <thead>
          <tr>
            <th scope="col" class="eui-table-field__number"><span class="eui-visually-hidden">Row</span></th>
            <th
              v-for="column in table.columns"
              :key="column.code"
              scope="col"
              :class="columnClass(column)"
              :data-tooltip="tooltipOf(column)"
              :data-tooltip-heading="tooltipOf(column) ? column.caption : undefined"
            >
              <label v-if="column.type === 'bool'" class="eui-table-field__all">
                <span>{{ column.caption }}</span>
                <input
                  type="checkbox"
                  :aria-label="`${column.caption}, all rows`"
                  :data-all="column.code"
                  :checked="stateOf(column) === 'all'"
                  :indeterminate="stateOf(column) === 'some'"
                  :disabled="readonly || !isEditable(column) || !filled.length"
                  @change="setAll(column, ($event.target as HTMLInputElement).checked)"
                  @keydown.enter.prevent
                />
              </label>
              <template v-else>
                {{ column.caption }}<template v-if="column.unit"> ({{ column.unit }})</template>
              </template>
            </th>
            <th v-if="!readonly" class="eui-table-field__remove-cell">
              <span class="eui-visually-hidden">Remove</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, index) in rows" :key="index" :class="{ 'eui-table-field__row--off': isOff(row) }">
            <th scope="row" class="eui-table-field__number">{{ index + 1 }}</th>
            <td v-for="column in table.columns" :key="column.code" :class="columnClass(column)">
              <template v-if="!isEditable(column)">{{ calculated(index, column) }}</template>
              <input
                v-else-if="column.type === 'bool'"
                type="checkbox"
                v-bind="cellAttributes(index, column)"
                :checked="row[column.code] === true"
                :disabled="readonly"
                @change="setCell(index, column, ($event.target as HTMLInputElement).checked)"
                @keydown="keydown($event, index, column)"
                @paste="paste($event, index, column)"
              />
              <select
                v-else-if="column.selection_list?.length"
                class="eui-input eui-table-field__input"
                v-bind="cellAttributes(index, column)"
                :value="row[column.code]"
                :disabled="isLocked(index)"
                @change="setCell(index, column, ($event.target as HTMLSelectElement).value)"
                @paste="paste($event, index, column)"
                @keydown="keydown($event, index, column)"
              >
                <option v-for="option in optionsOf(column, row)" :key="option.value" :value="option.value">
                  {{ option.caption }}
                </option>
              </select>
              <input
                v-else
                type="text"
                autocomplete="off"
                class="eui-input eui-table-field__input"
                v-bind="cellAttributes(index, column)"
                :inputmode="isNumber(column) ? 'decimal' : undefined"
                :value="textOf(index, column)"
                :readonly="isLocked(index)"
                @input="typing = { index, code: column.code, text: ($event.target as HTMLInputElement).value }"
                @blur="commit"
                @focus="($event.target as HTMLInputElement).select()"
                @keydown="keydown($event, index, column)"
                @paste="paste($event, index, column)"
              />
              <div
                v-if="errorOf(index, column)"
                :id="`${id}-${index}-${column.code}-error`"
                class="eui-table-field__error"
                role="alert"
              >
                {{ errorOf(index, column) }}
              </div>
            </td>
            <td v-if="!readonly" class="eui-table-field__remove-cell">
              <button
                v-if="index < filled.length"
                type="button"
                class="eui-plain-button eui-table-field__button"
                :aria-label="`Remove row ${index + 1}`"
                :data-tooltip="`Remove row ${index + 1}`"
                :data-remove="index"
                :disabled="filled.length <= (table.min_rows ?? 0)"
                @click="removeRow(index)"
              >
                <EuiIcon name="trash" :size="14" />
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="!readonly">
      <button
        type="button"
        class="eui-plain-button eui-table-field__button eui-table-field__add"
        :disabled="full"
        :data-tooltip="
          full ? `At most ${table.max_rows} rows` : 'Rows copied in a spreadsheet can be pasted in a cell.'
        "
        data-action="add-row"
        @click="addRow"
      >
        <EuiIcon name="plus" :size="14" /> Add row
      </button>
    </div>
    <div v-for="text in otherErrors" :key="text" class="eui-table-field__error" role="alert">{{ text }}</div>
    <div aria-live="polite">
      <EuiVerdict v-if="notice" class="eui-table-field__notice" :status="notice.status">{{ notice.text }}</EuiVerdict>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import EuiIcon from "../icons/EuiIcon.vue";
import EuiVerdict from "../controls/EuiVerdict.vue";
import { formatNumber } from "../controls/numberText";
import {
  cellsOf,
  isComplete,
  isEditable,
  isNumber,
  newRow,
  parseBlock,
  readBlock,
  sameRow,
  sameRows,
  valuesOf,
  type RowCells,
} from "./tableRows";
import type { EuiFieldOption, EuiTableColumn, EuiTableData, EuiTableRow } from "./types";

const props = defineProps<{
  id: string;
  /** Code of the field, the start of the error paths. */
  code: string;
  caption: string;
  table: EuiTableData;
  readonly?: boolean;
  errors: Record<string, string>;
}>();
const emit = defineEmits<{ rows: [rows: EuiTableRow[]] }>();

/** Rows as the host has them. */
const saved = computed(() => props.table.rows.map((row) => cellsOf(row, props.table.columns)));
/** Rows with edits that the host has not accepted (yet); null without any. */
const pending = ref<RowCells[] | null>(null);
/** New rows at the end that still have empty cells: the host gets them when they are complete. */
const drafts = ref<RowCells[]>([]);
/** Text of the cell being typed in, before Enter or leaving the cell. */
const typing = ref<{ index: number; code: string; text: string } | null>(null);
const notice = ref<{ status: "info" | "warning"; text: string } | null>(null);
/** Edits without an answer of the host. */
let sent: RowCells[][] = [];

const sentRows = computed(() => pending.value ?? saved.value);
/** Rows with values. */
const filled = computed(() => [...sentRows.value, ...drafts.value]);
const full = computed(() => props.table.max_rows !== undefined && filled.value.length >= props.table.max_rows);
/** The rows shown: an empty one at the end, unless a new row is still being filled in. */
const rows = computed(() =>
  props.readonly || full.value || drafts.value.length ? filled.value : [...filled.value, newRow(props.table.columns)],
);

// The host has new rows. If they are those of an earlier edit, the answers to the later ones still come: the typed
// rows stay until then, so that quick edits do not get lost.
watch(saved, (now, before) => {
  const answered = sent.findIndex((edit) => sameRows(edit, now, props.table.columns));
  // Another part of the host's data has changed, not the rows: a refused edit stays
  if (answered < 0 && sameRows(now, before, props.table.columns)) return;
  sent = answered < 0 ? [] : sent.slice(answered + 1);
  if (!sent.length) pending.value = null;
});

// Other columns are filled in now: what was typed does not fit them
watch(
  () =>
    props.table.columns
      .filter(isEditable)
      .map((column) => column.code)
      .join(),
  () => {
    sent = [];
    pending.value = null;
    drafts.value = [];
    notice.value = null;
  },
);

/** Errors of this field, for the rows as they were sent. */
const ownErrors = computed(() =>
  pending.value
    ? Object.entries(props.errors).filter(([path]) => path === props.code || path.startsWith(`${props.code}[`))
    : [],
);
// A refused edit has no other answer
watch(
  () => props.errors,
  () => {
    if (ownErrors.value.length) sent = [];
  },
);
const cellPath = (index: number, column: EuiTableColumn) => `${props.code}[${index}].${column.code}`;
const errorOf = (index: number, column: EuiTableColumn) =>
  pending.value && index < sentRows.value.length ? props.errors[cellPath(index, column)] : undefined;
/** Errors without a cell in the table, under it. */
const otherErrors = computed(() => {
  const cells = new Set(sentRows.value.flatMap((_row, index) => props.table.columns.map((c) => cellPath(index, c))));
  return ownErrors.value.filter(([path]) => !cells.has(path)).map(([, text]) => text);
});

/** Takes the edited rows: the first `count` are those of the host, the others are new ones, or still empty. */
function take(edited: RowCells[], count: number) {
  notice.value = null;
  const empty = newRow(props.table.columns);
  const all = edited.filter((row, index) => index < count || !sameRow(row, empty, props.table.columns));
  let end = count;
  while (end < all.length && isComplete(all[end]!, props.table.columns)) end += 1;
  drafts.value = all.slice(end);
  const next = all.slice(0, end);
  if (sameRows(next, sentRows.value, props.table.columns)) return;
  // Back to what the host has, with no edit on its way
  if (!sent.length && sameRows(next, saved.value, props.table.columns)) {
    pending.value = null;
    return;
  }
  pending.value = next;
  sent.push(next);
  emit(
    "rows",
    next.map((row) => valuesOf(row, props.table.columns)),
  );
}

function setCell(index: number, column: EuiTableColumn, value: string | boolean) {
  take(
    rows.value.map((row, at) => (at === index ? { ...row, [column.code]: value } : row)),
    sentRows.value.length,
  );
}

/** Takes the typed text, if it is another value. */
function commit() {
  const typed = typing.value;
  typing.value = null;
  const column = props.table.columns.find((item) => item.code === typed?.code);
  const row = typed && rows.value[typed.index];
  if (!row || !column) return;
  const text = typed.text.trim();
  if (!sameRow({ ...row, [column.code]: text }, row, props.table.columns)) setCell(typed.index, column, text);
}

function setAll(column: EuiTableColumn, value: boolean) {
  take(
    filled.value.map((row) => ({ ...row, [column.code]: value })),
    sentRows.value.length,
  );
}

function stateOf(column: EuiTableColumn): "all" | "some" | "none" {
  const on = isEditable(column)
    ? filled.value.filter((row) => row[column.code] === true).length
    : props.table.rows.filter((row) => row[column.code] === true).length;
  return on === 0 ? "none" : on === filled.value.length ? "all" : "some";
}

/** Goes to the empty row at the end, or to the new row that is not finished yet. */
function addRow() {
  const index = drafts.value.length ? sentRows.value.length : rows.value.length - 1;
  focusCell(index, firstBlank(index) ?? textColumns()[0]);
}

function removeRow(index: number) {
  const count = sentRows.value.length;
  take(
    rows.value.filter((_row, at) => at !== index),
    index < count ? count - 1 : count,
  );
  void nextTick(() => {
    const next = Math.min(index, filled.value.length - 1);
    const button = tableRef.value?.querySelector<HTMLElement>(`[data-remove="${next}"]:not(:disabled)`);
    if (button) button.focus();
    else focusCell(rows.value.length - 1, textColumns()[0]);
  });
}

// Keyboard

const tableRef = ref<HTMLTableElement | null>(null);
const cellId = (index: number, column: EuiTableColumn) => `${props.id}-${index}-${column.code}`;
const textColumns = () => props.table.columns.filter((column) => isEditable(column) && column.type !== "bool");
const firstBlank = (index: number) =>
  textColumns().find((column) => String(rows.value[index]?.[column.code] ?? "").trim() === "");

function focusCell(index: number, column: EuiTableColumn | undefined) {
  if (column) void nextTick(() => document.getElementById(cellId(index, column))?.focus());
}

function keydown(event: KeyboardEvent, index: number, column: EuiTableColumn) {
  if (event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
  const list = !!column.selection_list?.length;
  if (event.key === "Enter") {
    event.preventDefault(); // it does not apply a dialog around the table
    commit();
    if (event.shiftKey) focusCell(index - 1, rows.value[index - 1] && column);
    // A new row is filled in cell by cell, then the next one follows
    else if (index >= sentRows.value.length && firstBlank(index)) focusCell(index, firstBlank(index));
    else if (index + 1 < rows.value.length)
      focusCell(index + 1, index + 1 < filled.value.length ? column : textColumns()[0]);
  } else if ((event.key === "ArrowDown" || event.key === "ArrowUp") && !list && !event.shiftKey) {
    const next = index + (event.key === "ArrowDown" ? 1 : -1);
    if (!rows.value[next]) return;
    event.preventDefault();
    focusCell(next, column);
  } else if (event.key === "Escape") {
    escape(event, index, column);
  }
}

/** Takes back the typed text, or else what the host has not accepted. Without either the dialog gets the key. */
function escape(event: KeyboardEvent, index: number, column: EuiTableColumn) {
  if (typing.value) typing.value = null;
  else if (pending.value || drafts.value.length) {
    event.preventDefault();
    if (sent.length) return; // on its way to the host
    pending.value = null;
    drafts.value = [];
    focusCell(Math.min(index, rows.value.length - 1), column);
  } else return;
  notice.value = null;
  event.preventDefault();
}

function paste(event: ClipboardEvent, index: number, column: EuiTableColumn) {
  const block = isLocked(index) ? null : parseBlock(event.clipboardData?.getData("text/plain") ?? "");
  if (!block) return; // a single value goes into the cell
  event.preventDefault();
  const from = props.table.columns.indexOf(column);
  const targets = textColumns().filter((item) => props.table.columns.indexOf(item) >= from);
  const read = readBlock(block, targets);
  const most = props.table.max_rows;
  if ("problem" in read) {
    notice.value = { status: "warning", text: read.problem };
    return;
  }
  if (most !== undefined && index + read.rows.length > most) {
    notice.value = { status: "warning", text: `Nothing was pasted: the table can have at most ${most} rows.` };
    return;
  }
  typing.value = null;
  const all = rows.value.map((row) => ({ ...row }));
  read.rows.forEach((values, offset) => {
    const row = (all[index + offset] ??= newRow(props.table.columns));
    values.forEach((value, at) => {
      row[targets[at]!.code] = optionValue(targets[at]!, value);
    });
  });
  take(all, sentRows.value.length);
  // Show the end of what was pasted
  const last = cellId(index + read.rows.length - 1, column);
  void nextTick(() => document.getElementById(last)?.scrollIntoView?.({ block: "nearest" }));
  if (read.notice) notice.value = { status: "info", text: read.notice };
}

// What the cells show

/** The text of a cell: as typed, else the value. */
function textOf(index: number, column: EuiTableColumn): string {
  const typed = typing.value;
  if (typed && typed.index === index && typed.code === column.code) return typed.text;
  return String(rows.value[index]![column.code]);
}

/** A calculated value belongs to the row of the host; an edited row has none until the host answers. */
function calculated(index: number, column: EuiTableColumn): string {
  if (!sameRow(rows.value[index], saved.value[index], props.table.columns)) return "";
  const value = props.table.rows[index]?.[column.code];
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return typeof value === "number" ? formatNumber(value, column.decimal) : (value ?? "");
}

function isOff(row: RowCells): boolean {
  return props.table.columns.some((column) => column.dims && row[column.code] === false);
}

/** A row that is off is locked, except for a wrong value: that must be possible to correct. */
function isLocked(index: number): boolean {
  if (props.readonly) return true;
  const wrong = props.table.columns.some((column) => errorOf(index, column));
  return index < sentRows.value.length && isOff(rows.value[index]!) && !wrong;
}

function cellAttributes(index: number, column: EuiTableColumn) {
  const error = errorOf(index, column);
  return {
    id: cellId(index, column),
    "aria-label": `${column.caption}${column.unit ? ` (${column.unit})` : ""}, row ${index + 1}`,
    "aria-invalid": error ? ("true" as const) : undefined,
    "aria-describedby": error ? `${cellId(index, column)}-error` : undefined,
    "data-cell": `${index}.${column.code}`,
  };
}

const columnClass = (column: EuiTableColumn) => ({
  "eui-numeric": isNumber(column),
  "eui-table-field__check": column.type === "bool",
  "eui-table-field__calculated": !isEditable(column),
});

function tooltipOf(column: EuiTableColumn): string | undefined {
  const [low, high] = [column.minimum ?? null, column.maximum ?? null];
  const unit = column.unit ? ` ${column.unit}` : "";
  let limits = "";
  if (isEditable(column) && low !== null && high !== null) limits = `From ${low} to ${high}${unit}`;
  else if (isEditable(column) && low !== null) limits = `At least ${low}${unit}`;
  else if (isEditable(column) && high !== null) limits = `At most ${high}${unit}`;
  return [column.tooltip, limits].filter(Boolean).join("\n") || undefined;
}

function optionsOf(column: EuiTableColumn, row?: RowCells): EuiFieldOption[] {
  const list = (column.selection_list ?? []).map((entry) =>
    typeof entry === "object" ? entry : { value: String(entry), caption: String(entry) },
  );
  // An empty or a pasted value that is not in the list is shown as it is
  const value = row && String(row[column.code]);
  return value === undefined || list.some((entry) => entry.value === value)
    ? list
    : [{ value, caption: value }, ...list];
}

/** Value of a pasted cell: in a column with choices the caption stands for its value. */
function optionValue(column: EuiTableColumn, text: string): string {
  return optionsOf(column).find((entry) => entry.caption === text)?.value ?? text;
}
</script>

<style scoped>
.eui-table-field {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-1);
  min-width: 0;
}
/* A narrow panel scrolls the table, not the page. With a height of the host the rows scroll as well; a cell that gets the
   focus stays clear of the headings */
.eui-table-field__scroll {
  max-height: var(--eui-table-field-height, none);
  overflow: auto;
  scroll-padding-top: calc(3lh + var(--eui-space-3));
}
.eui-table-field__caption {
  padding: var(--eui-space-1) 0;
  color: var(--eui-text-muted);
  text-align: start;
}
.eui-table-field__table th,
.eui-table-field__table td {
  padding: 1px var(--eui-space-2);
  border-bottom: 0;
  vertical-align: middle;
}
.eui-table-field__table thead {
  position: sticky;
  top: 0;
  z-index: 1;
  background: var(--eui-panel);
  box-shadow: inset 0 calc(-1 * var(--eui-border-width)) var(--eui-border-soft);
}
.eui-table-field__table thead th {
  vertical-align: bottom;
  overflow-wrap: normal;
}
/* A cell with an error below its input: the other cells stay at the height of the inputs */
.eui-table-field__table tbody :is(th, td) {
  vertical-align: top;
  line-height: var(--eui-control-height);
}
.eui-table-field__number {
  width: 1px;
  white-space: nowrap;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-caption);
}
.eui-table-field__table .eui-table-field__check {
  width: 1px;
  text-align: center;
}
.eui-table-field__all {
  display: inline-flex;
  align-items: center;
  gap: var(--eui-space-2);
  cursor: pointer;
}
.eui-table-field input[type="checkbox"] {
  width: 16px;
  height: 16px;
  margin: 0;
  accent-color: var(--eui-accent-fill);
  vertical-align: middle;
}
.eui-table-field input[type="checkbox"]:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
  outline-offset: 2px;
}
.eui-table-field__input {
  display: block;
  width: 100%;
  min-width: 8ch;
  font: inherit;
  line-height: var(--eui-line-height);
}
select.eui-table-field__input {
  min-width: max-content;
}
.eui-numeric .eui-table-field__input {
  text-align: right;
}
td.eui-table-field__calculated {
  color: var(--eui-text-muted);
  white-space: nowrap;
}
.eui-table-field__row--off .eui-table-field__input,
.eui-table-field__row--off .eui-table-field__calculated {
  color: var(--eui-text-muted);
}
.eui-table-field__table .eui-table-field__remove-cell {
  width: 1px;
  padding-inline: 0;
}
.eui-table-field__button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--eui-space-2);
  min-width: var(--eui-control-height);
  height: var(--eui-control-height);
  border-radius: var(--eui-radius);
  color: var(--eui-icon);
  line-height: var(--eui-line-height); /* The control height depends on it */
}
.eui-table-field__add {
  padding: 0 var(--eui-space-3);
  color: var(--eui-accent);
}
.eui-table-field__button:disabled {
  opacity: 0.4;
}
.eui-table-field__button:not(:disabled):hover {
  background: var(--eui-hover);
}
.eui-table-field__error {
  max-width: 24ch;
  color: var(--eui-danger);
  font-size: var(--eui-font-size-caption);
  line-height: var(--eui-line-height);
  text-align: start;
}
.eui-table-field > .eui-table-field__error {
  max-width: none;
}
.eui-table-field__notice {
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-caption);
  line-height: 18px;
}
</style>

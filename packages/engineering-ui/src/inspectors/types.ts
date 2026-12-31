// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Manu Varkey
//
// Field schema for schema-driven inspectors. The shape follows the backend
// FieldSchema contract (snake_case keys) so hosts can pass it unchanged.
import type { EuiVerdictStatus } from "../controls/EuiVerdict.vue";
import type { EuiDrawingData } from "../drawing/drawingData";
import type { EuiIconName } from "../icons/iconPaths";

export type EuiFieldType =
  | "int"
  | "float"
  | "str"
  | "multiline_str"
  | "bool"
  | "font"
  | "graph"
  | "data"
  | "path"
  | "heading"
  /** Embedded image as a `data:` URL (choose and remove buttons with a thumbnail). */
  | "image"
  /** Read-only drawing (`drawing`) over the whole width, without a value. */
  | "drawing"
  /** Table of rows (`table`) over the whole width. */
  | "table";

/** Message under a field: a hint or a warning of the host. */
export interface EuiFieldMessage {
  status: EuiVerdictStatus;
  text: string;
}

/** Selection entry with a stored value and a shown caption. */
export interface EuiFieldOption {
  value: string;
  caption: string;
}

/** Column of a table field, described like a field. */
export interface EuiTableColumn {
  code: string;
  type: "int" | "float" | "str" | "bool";
  caption: string;
  unit?: string;
  /** Display precision of a read-only number. */
  decimal?: number;
  /** Limits, for the tooltip: the host checks them. */
  minimum?: number | null;
  maximum?: number | null;
  selection_list?: (string | number | EuiFieldOption)[] | null;
  /** false: calculated by the host, shown as text. */
  editable?: boolean;
  /** Value in a new row. */
  default?: EuiFieldValue;
  tooltip?: string;
  /** Yes/no column that switches its row: rows that are off are grey and locked. */
  dims?: boolean;
}

export type EuiTableRow = Record<string, EuiFieldValue>;

export interface EuiTableData {
  columns: EuiTableColumn[];
  rows: EuiTableRow[];
  min_rows?: number;
  max_rows?: number;
}

export interface EuiFieldSchema {
  code: string;
  type: EuiFieldType;
  caption: string;
  unit?: string;
  /** Display precision for numbers. */
  decimal?: number;
  /** Allowed values (text, numbers or value/caption pairs); renders a selector. */
  selection_list?: (string | number | EuiFieldOption)[] | null;
  /** Image names per selection entry; drawn when the host passes their URLs (`images`). */
  selection_images?: (string | null)[] | null;
  /** false hides the field. */
  enabled?: boolean;
  /** false shows the field read-only. */
  editable?: boolean;
  /** Shown while an element is being placed (host concern; ignored here). */
  floating?: boolean;
  tooltip?: string;
  /** Shown instead of the editor until clicked (plain text). */
  click_to_edit_message?: string | null;
  /** Changing this field changes the field structure (host refetches; ignored here). */
  alter_structure?: boolean;
  /** Shown under the field. An error of a typed value goes into `errors` of the inspector instead. */
  message?: EuiFieldMessage | null;
  /** The drawing of a field of type "drawing". */
  drawing?: EuiDrawingData | null;
  /** Columns and rows of a field of type "table". */
  table?: EuiTableData | null;
}

export type EuiFieldValue = string | number | boolean | null;

export interface EuiFieldChange {
  code: string;
  /** Committed value: number text as typed for int/float, string, or boolean. */
  value: string | boolean;
  /** Parsed number for int/float when the text is a plain number. */
  number?: number | null;
}

/** Icon button of a field (`field-actions` of the inspector). */
export interface EuiFieldAction {
  id: string;
  /** Accessible name; the field caption is added. */
  label: string;
  icon: EuiIconName;
  /** Tooltip detail (the label is the heading). */
  tooltip?: string;
  disabled?: boolean;
}

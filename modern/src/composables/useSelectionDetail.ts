// SPDX-License-Identifier: GPL-3.0-or-later
// Details of the active document's selection for the inspector: element
// fields (drawing.element), the active sheet's fields when nothing is
// selected (drawing.sheet, B19), and result fields (element or node results
// from the cached analysis results).
import { computed, shallowRef, watch } from "vue";
import type { EuiFieldValue } from "@kavilgroup/engineering-ui";
import type { ElementDetail, NodeResult, ResultField, SheetDetail } from "../services/types";
import type { Workspace } from "./useWorkspace";

/** Inspector values: curve and table data (graph, data fields) show a summary; their editors arrive with M11. */
export function displayValues(
  fields: { code: string; type: string }[],
  values: Record<string, unknown>,
): Record<string, EuiFieldValue> {
  const out: Record<string, EuiFieldValue> = {};
  for (const field of fields) {
    const value = values[field.code];
    if (value === null || value === undefined || ["string", "number", "boolean"].includes(typeof value))
      out[field.code] = (value ?? null) as EuiFieldValue;
    else out[field.code] = field.type === "graph" ? "Curve" : Array.isArray(value) ? `${value.length} rows` : "Data";
  }
  return out;
}

export function useSelectionDetail(workspace: Workspace) {
  const element = shallowRef<ElementDetail | null>(null);
  const sheet = shallowRef<SheetDetail | null>(null);
  const loading = shallowRef(false);
  let token = 0;
  let sheetToken = 0;

  const selection = computed(() => workspace.active.value?.selection ?? []);
  const single = computed(() => (selection.value.length === 1 ? selection.value[0]! : null));
  const node = computed<NodeResult | null>(() => {
    const id = single.value;
    if (!id?.startsWith("N[")) return null;
    return workspace.active.value?.results?.nodes?.find((item) => item.key === id) ?? null;
  });

  watch(
    () => [workspace.activeId.value, single.value, workspace.active.value?.state.revision] as const,
    async ([session, id]) => {
      const current = ++token;
      if (!session || !id || id.startsWith("N[")) {
        element.value = null;
        return;
      }
      loading.value = true;
      try {
        const detail = await workspace.client.element(session, id);
        if (current === token) element.value = detail;
      } catch {
        if (current === token) element.value = null;
      } finally {
        if (current === token) loading.value = false;
      }
    },
    { immediate: true },
  );

  watch(
    () =>
      [
        workspace.activeId.value,
        workspace.active.value?.activeSheet,
        workspace.active.value?.state.revision,
        selection.value.length === 0,
      ] as const,
    async ([session, uid, , empty]) => {
      const current = ++sheetToken;
      if (!session || !uid || !empty) return;
      try {
        const detail = await workspace.client.sheet(session, uid);
        if (current === sheetToken) sheet.value = detail;
      } catch {
        if (current === sheetToken) sheet.value = null;
      }
    },
    { immediate: true },
  );

  const values = computed<Record<string, EuiFieldValue>>(() =>
    element.value ? displayValues(element.value.field_schema, element.value.fields) : {},
  );

  const sheetValues = computed<Record<string, EuiFieldValue>>(() =>
    sheet.value ? displayValues(sheet.value.field_schema, sheet.value.fields) : {},
  );

  const results = computed<ResultField[]>(() => {
    if (node.value) return node.value.results;
    const id = single.value;
    if (!id) return [];
    return workspace.active.value?.results?.elements[id] ?? [];
  });

  const title = computed(() => {
    if (node.value) return `Node ${node.value.gnode}`;
    if (element.value) {
      const ref = element.value.fields.ref;
      return ref ? `${element.value.name} ${String(ref)}` : element.value.name;
    }
    if (selection.value.length > 1) return `${selection.value.length} items selected`;
    return "";
  });

  return { selection, element, values, sheet, sheetValues, node, results, title, loading };
}

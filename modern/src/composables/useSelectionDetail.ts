// SPDX-License-Identifier: GPL-3.0-or-later
// Details of the active document's selection for the inspector: element
// fields (drawing.element) and result fields (element or node results from
// the cached analysis results). Read-only in M9 (C05).
import { computed, shallowRef, watch } from "vue";
import type { EuiFieldValue } from "@kavilgroup/engineering-ui";
import type { ElementDetail, NodeResult, ResultField } from "../services/types";
import type { Workspace } from "./useWorkspace";

export function useSelectionDetail(workspace: Workspace) {
  const element = shallowRef<ElementDetail | null>(null);
  const loading = shallowRef(false);
  let token = 0;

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

  /** Inspector values: curve and table data (graph, data fields) show a summary; editors arrive with M11. */
  const values = computed<Record<string, EuiFieldValue>>(() => {
    const detail = element.value;
    if (!detail) return {};
    const out: Record<string, EuiFieldValue> = {};
    for (const field of detail.field_schema) {
      const value = detail.fields[field.code] as unknown;
      if (value === null || ["string", "number", "boolean"].includes(typeof value))
        out[field.code] = value as EuiFieldValue;
      else out[field.code] = field.type === "graph" ? "Curve" : Array.isArray(value) ? `${value.length} rows` : "Data";
    }
    return out;
  });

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

  return { selection, element, values, node, results, title, loading };
}

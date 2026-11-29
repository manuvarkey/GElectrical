// SPDX-License-Identifier: GPL-3.0-or-later
// Display formatting of backend values. Values are rounded to the field's
// `decimal` places as the legacy result pane does; no engineering logic.
import type { ResultField } from "./services/types";

export function formatValue(value: unknown, decimal: number | null | undefined): string {
  if (value === null || value === undefined) return "–";
  if (typeof value === "number") {
    if (!Number.isFinite(value)) return "–";
    const places = decimal ?? 3;
    return Number(value.toFixed(Math.min(Math.max(places, 0), 12))).toString();
  }
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value)) return value.map((item) => formatValue(item, decimal)).join(", ");
  return String(value);
}

/** Text of a result field; time-series (graph) results show their summary text (graphs arrive with M12). */
export function formatResult(field: ResultField): string {
  const value = field.value;
  const text =
    field.type === "graph" && Array.isArray(value) && typeof value[0] === "string"
      ? value[0]
      : formatValue(value, field.decimal);
  return field.unit && text !== "–" ? `${text} ${field.unit}` : text;
}

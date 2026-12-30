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

/** Text of a result field; time-series (graph) results show their summary text above the graph (C05). */
export function formatResult(field: ResultField): string {
  const value = field.value;
  const text =
    field.type === "graph" && Array.isArray(value) && typeof value[0] === "string"
      ? value[0]
      : formatValue(value, field.decimal);
  return field.unit && text !== "–" ? `${text} ${field.unit}` : text;
}

export interface ResultSummary {
  /** Series name (several series in one result), or empty. */
  label: string;
  min: string;
  mean: string;
  max: string;
}

const SUMMARY = /^(?:(.+?): )?\[(.+?) \| μ: (.+?) \| (.+?)\]$/;

/**
 * Minimum, mean and maximum of a time-series result, read from the summary
 * text Python writes (`[min | μ: mean | max]`, one line per series); null
 * for other results.
 */
export function resultSummary(field: ResultField): ResultSummary[] | null {
  const value = field.value;
  if (field.type !== "graph" || !Array.isArray(value) || typeof value[0] !== "string") return null;
  const rows: ResultSummary[] = [];
  for (const line of value[0].split("\n")) {
    const match = SUMMARY.exec(line.trim());
    if (!match) return null;
    rows.push({ label: match[1] ?? "", min: match[2]!, mean: match[3]!, max: match[4]! });
  }
  return rows.length ? rows : null;
}

const ENTITIES: Record<string, string> = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'" };

/**
 * Palette tooltip detail from the legacy Pango markup of an element type: the
 * leading `<b>Name</b>` heading is dropped (the tooltip heading already names
 * the element) and the remaining markup becomes plain text.
 */
export function tooltipText(markup: string): string {
  return markup
    .replace(/^\s*<b>[^<]*<\/b>\s*/, "")
    .replace(/<[^>]*>/g, "")
    .replace(/&(amp|lt|gt|quot|apos);/g, (_, name: string) => ENTITIES[name]!)
    .trim();
}

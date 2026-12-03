// SPDX-License-Identifier: GPL-3.0-or-later
// PDF export of graph views (graph dialog, curve and coordination views): the
// chart components hand over an SVG document; the app asks for a file and
// the backend renders the PDF (export.chart_pdf).
import { inject, type InjectionKey } from "vue";

/** Exports `svg` to a PDF file named after `name` (the app provides it). */
export type ChartExport = (svg: string, name: string) => void;

export const CHART_EXPORT: InjectionKey<ChartExport> = Symbol("chart-export");

/** The PDF export of the app, or null outside it (no export button). */
export function useChartExport(): ChartExport | null {
  return inject(CHART_EXPORT, null);
}

/** File name part of a graph title. */
export function chartFileName(name: string): string {
  return (
    name
      .replace(/[\/:*?"<>|]+/g, "_")
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, 80) || "graph"
  );
}

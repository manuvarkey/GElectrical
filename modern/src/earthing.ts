// SPDX-License-Identifier: GPL-3.0-or-later
// Display of the earthing systems (ADR 0037 §6): colour token and hatch of
// each system for the schematic overlay and its legend. The systems come
// from the backend (`drawing.earthing`); nothing is resolved here.
import { ref } from "vue";
import type { EarthingData, EarthingSystem, EarthingZone } from "./services/types";

/** Overlay display: transparent colour fill (default) or hatch; switched in the legend. */
export type EarthingDisplay = "fill" | "hatch";
export const earthingDisplay = ref<EarthingDisplay>("fill");

/** What the earthing overlay shows alone: one zone (its index in `EarthingData.zones`) or one earth network. */
export type EarthingFocus = { kind: "zone"; index: number } | { kind: "network"; uid: string };

/** Elements of a zone: an override region its elements (the busbar included), a zone also its sources. */
export function zoneElements(zone: EarthingZone): string[] {
  return zone.override ? zone.elements : [...new Set([...zone.sources, ...zone.elements])];
}

/** Elements of the zone shown alone, or null when no zone is shown alone. */
export function focusZoneElements(data: EarthingData | null, focus: EarthingFocus | null): Set<string> | null {
  if (!data || focus?.kind !== "zone") return null;
  const zone = data.zones.find((item) => item.index === focus.index);
  return zone ? new Set(zoneElements(zone)) : null;
}

export interface EarthingStyle {
  system: EarthingSystem;
  /** CSS class suffix and pattern id part. */
  slug: string;
  /** Theme token of the colour (light and dark values in EngineeringUI). */
  color: string;
  /** Hatch of the overlay, so the systems differ without colour too. */
  hatch: "diagonal" | "horizontal" | "cross" | "dots" | "vertical";
  hatchLabel: string;
}

export const EARTHING_STYLES: EarthingStyle[] = [
  { system: "TN-S", slug: "tn-s", color: "var(--eui-chart-1)", hatch: "diagonal", hatchLabel: "diagonal lines" },
  { system: "TN-C", slug: "tn-c", color: "var(--eui-chart-2)", hatch: "horizontal", hatchLabel: "horizontal lines" },
  { system: "TN-C-S", slug: "tn-c-s", color: "var(--eui-chart-3)", hatch: "cross", hatchLabel: "cross hatch" },
  { system: "TT", slug: "tt", color: "var(--eui-chart-4)", hatch: "dots", hatchLabel: "dots" },
  { system: "IT", slug: "it", color: "var(--eui-chart-5)", hatch: "vertical", hatchLabel: "vertical lines" },
];

export function earthingStyle(system: EarthingSystem | null | undefined): EarthingStyle | null {
  return EARTHING_STYLES.find((style) => style.system === system) ?? null;
}

/** Number of elements (wires excluded by the caller if needed) per system. */
export function earthingCounts(data: EarthingData, ids?: Set<string>): Map<EarthingSystem, number> {
  const counts = new Map<EarthingSystem, number>();
  for (const [uid, entry] of Object.entries(data.elements)) {
    if (!entry.system || (ids && !ids.has(uid))) continue;
    counts.set(entry.system, (counts.get(entry.system) ?? 0) + 1);
  }
  return counts;
}
